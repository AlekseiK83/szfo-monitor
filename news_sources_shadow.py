"""Read-only v2.3 source pilot. No production config/data changes or notifications."""
import argparse
from collections import Counter
from contextlib import ExitStack
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

import requests
import news_monitor as monitor
from news_diagnostics import canonical_url
from news_date_audit import parse_stamp, decode_html

VERSION = "2027-01-02-source-resilience-v2.3-shadow"
ROOT = Path(__file__).resolve().parent
MAX_BYTES = 2_000_000
MAX_ITEMS = 200
MAX_WORKERS = 4
MAX_HISTORY = 84
MAX_HISTORY_BYTES = 4_000_000
ARTIFACT = "szfo-source-shadow-v23"
SAFE_OUTPUTS = {"report.json", "history.json", "summary.md", "replay_trace.json"}
MSK = timezone(timedelta(hours=3))


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def checked_url(url):
    p = urlsplit(url)
    if (p.scheme not in ("http", "https") or not p.hostname or p.username or p.password
            or p.port not in (None, 80, 443)
            or "." not in p.hostname or re.fullmatch(r"[\d.]+", p.hostname)
            or p.hostname.endswith((".local", ".localhost", ".internal"))):
        raise ValueError("invalid_source_url")
    return url


def fingerprint(src):
    fields = {k: src.get(k) for k in ("id", "type", "url", "news_url", "region", "rank",
                                      "role", "primary", "article_hosts", "link_alias_pending", "region_from_text")}
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


def build_plan(base, registry, previous=None):
    if registry.get("version") != VERSION:
        raise ValueError("unexpected_registry_version")
    if registry.get("required_editorial_policy") != monitor.QUALITY_POLICY_VERSION:
        raise ValueError("editorial_policy_changed_review_required")
    by_id = {s["id"]: s for s in base["sources"]}
    if len(by_id) != len(base["sources"]):
        raise ValueError("duplicate_production_source_id")
    candidates = [dict(s) for s in registry["candidate_sources"]]
    ids = {s["id"] for s in candidates}
    if len(ids) != len(candidates) or any(not re.fullmatch(r"[a-zA-Z0-9_]+", s["id"]) for s in candidates):
        raise ValueError("duplicate_or_invalid_candidate_id")
    if len(candidates) > 32:
        raise ValueError("candidate_budget_exceeded")
    parents = set()
    for s in candidates:
        if s["role"] not in ("fallback", "existing_control", "expansion") or s["type"] not in ("rss", "telegram", "site"):
            raise ValueError("invalid_candidate_role_or_type")
        if s["id"] in by_id:
            if s["role"] != "existing_control" or any(s.get(k) != by_id[s["id"]].get(k) for k in
                                                      ("type", "url", "region", "rank")):
                raise ValueError("production_id_collision")
        if "primary" in s:
            if s["primary"] not in by_id or s["primary"] in ids:
                raise ValueError("unknown_or_colliding_primary")
            parents.add(s["primary"])
        if s["type"] == "telegram":
            if not re.fullmatch(r"[A-Za-z0-9_]{4,64}", s["url"]):
                raise ValueError("invalid_channel")
        else:
            checked_url(s["url"])
        if s["region"] is not None and s["region"] not in base["organizations"]:
            raise ValueError("unknown_region")
    primaries = [dict(by_id[i], role="primary_probe") for i in sorted(parents)]
    disabled = sorted((s for s in by_id.values() if not s.get("enabled", True)
                       and s.get("type") in ("rss", "site", "telegram") and s["id"] not in ids | parents),
                      key=lambda s: s["id"])
    limit = min(12, max(0, int(registry.get("rotation_limit", 8))))
    cursor = int((previous or {}).get("rotation_cursor", 0)) % max(1, len(disabled))
    selected = (disabled[cursor:] + disabled[:cursor])[:limit]
    rotation = [dict(s, role="disabled_probe") for s in selected]
    return candidates, primaries, rotation, (cursor + len(rotation)) % max(1, len(disabled)), len(disabled)


def bounded_get(url):
    """Only same-host redirects. No login, TLS bypass, or unbounded response."""
    first = checked_url(url)
    current = first
    deadline = time.monotonic() + 18
    for _ in range(4):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("source_deadline")
        with requests.get(current, headers=monitor.HEADERS, timeout=(min(5, remaining), min(8, remaining)),
                          stream=True, allow_redirects=False) as r:
            if r.is_redirect:
                target = checked_url(urljoin(current, r.headers.get("Location", "")))
                if host(target) != host(first) or (urlsplit(current).scheme == "https" and urlsplit(target).scheme != "https"):
                    raise ValueError("redirect_outside_source")
                current = target
                continue
            r.raise_for_status()
            data = bytearray()
            for block in r.iter_content(32768):
                if time.monotonic() >= deadline:
                    raise TimeoutError("source_deadline")
                data.extend(block)
                if len(data) > MAX_BYTES:
                    raise ValueError("source_body_too_large")
            enc = r.encoding
            xml_enc = re.search(rb"<\?xml[^>]{0,150}encoding=[\"\']([a-zA-Z0-9_-]+)", data[:300], re.I)
            if xml_enc:
                enc = xml_enc.group(1).decode("ascii")
            return decode_html(data, enc), current
    raise ValueError("redirect_limit")


def parse_rss(text):
    tag = ET.fromstring(text).tag.rsplit("}", 1)[-1].lower()
    if tag not in ("rss", "feed", "rdf"):
        raise ValueError("response_not_feed")
    return monitor.parse_feed(text)[:MAX_ITEMS]


def classify_payload(items, src, today, transport):
    """The transport can work even if the content does not warrant activation."""
    valid = []
    seen = set()
    dates = []
    malformed = 0
    for raw in items[:MAX_ITEMS]:
        x = dict(raw)
        link = x.get("link", "")
        key = canonical_url(link)
        try:
            if not monitor.safe_news_url(link) or not key or not str(x.get("title", "")).strip():
                raise ValueError("invalid_item")
            if src["type"] == "telegram":
                bits = urlsplit(link).path.strip("/").split("/")
                if host(link) != "t.me" or len(bits) != 2 or bits[0].lower() != src["url"].lower() or not bits[1].isdigit():
                    raise ValueError("wrong_channel")
            elif host(link) not in (src.get("article_hosts") or [host(src["url"]), host(src.get("news_url") or src["url"])]):
                raise ValueError("article_outside_source")
        except (ValueError, TypeError):
            malformed += 1
            continue
        if key in seen:
            continue
        seen.add(key)
        valid.append(x)
        d, grade = parse_stamp(x.get("date"), today)
        dates.append(d if grade == "explicit" else None)
    fresh = sum(d is not None and today - timedelta(days=monitor.FRESH_DAYS) <= d <= today for d in dates)
    future = sum(d is not None and d > today for d in dates)
    dated = sum(d is not None for d in dates)
    actual_dates = [d for d in dates if d is not None and d <= today]
    if not items:
        state = "empty_or_unparseable"
    elif not valid:
        state = "invalid_items"
    elif not dated:
        state = "undated"
    elif not fresh:
        state = "future_only" if future == dated else "stale"
    elif dated < len(valid) * .9 or malformed or future:
        state = "partial"
    else:
        state = "healthy"
    return valid, {"status": state, "transport": transport, "received": len(items),
                   "valid_unique": len(valid), "invalid_items": malformed, "dated": dated,
                   "fresh": fresh, "future": future, "newest_date": max(actual_dates).isoformat() if actual_dates else None,
                   "link_alias_pending": bool(src.get("link_alias_pending"))}


def error_name(exc):
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP_{exc.response.status_code}"
    if isinstance(exc, ValueError) and str(exc) in {"invalid_source_url", "redirect_outside_source", "source_body_too_large",
                                                  "redirect_limit", "response_not_feed", "challenge_page"}:
        return str(exc)
    return type(exc).__name__


def probe(src, today, feeds, getter=bounded_get):
    started = time.monotonic()
    attempts = []
    def get(url):
        try:
            text, final = getter(url)
            if re.search(r"<title[^>]*>\s*(?:DDoS-Guard|Just a moment|Attention Required|Site Unavailable)", text, re.I):
                raise ValueError("challenge_page")
            attempts.append({"url": url, "outcome": "response"})
            return text, final
        except Exception as exc:
            attempts.append({"url": url, "outcome": error_name(exc)})
            raise
    items = []
    transport = src["type"]
    try:
        if transport == "telegram":
            if not re.fullmatch(r"[A-Za-z0-9_]{4,64}", src["url"]):
                raise ValueError("invalid_source_url")
            page, _ = get("https://t.me/s/" + src["url"])
            items = monitor.parse_telegram(page)[:MAX_ITEMS]
        elif transport == "rss":
            page, _ = get(src["url"])
            items = parse_rss(page)
        else:
            # Site probe: try the known feed, then the listing. At most one
            # discovered RSS on the site (same host), no cross-site discovery.
            listing = src.get("news_url") or src["url"]
            cached = feeds.get(src["id"])
            if cached and host(cached) == host(listing):
                try:
                    page, _ = get(cached)
                    items = parse_rss(page)
                    if items:
                        transport = "rss"
                except Exception as exc:
                    attempts.append({"url": cached, "outcome": "parse_or_fetch:" + error_name(exc)})
            if not items:
                page, final = get(listing)
                try:
                    if page.lstrip().startswith(("<?xml", "<rss", "<feed", "<rdf:RDF")):
                        items = parse_rss(page)
                        transport = "rss"
                    else:
                        found = monitor.discover_feed(page, final)
                        if found and found != cached and host(found) == host(listing):
                            try:
                                text, _ = get(found)
                                items = parse_rss(text)
                                if items:
                                    transport = "rss"
                            except Exception as exc:
                                attempts.append({"url": found, "outcome": "parse_or_fetch:" + error_name(exc)})
                        if not items:
                            transport = "html"
                            items = monitor.parse_html_news(page, final)[:MAX_ITEMS]
                except ET.ParseError:
                    raise ValueError("response_not_feed")
        valid, row = classify_payload(items, src, today, transport)
    except Exception as exc:
        valid, row = [], {"status": "error", "error": error_name(exc), "transport": transport,
                          "received": 0, "valid_unique": 0, "invalid_items": 0, "dated": 0, "fresh": 0,
                          "future": 0, "newest_date": None, "link_alias_pending": bool(src.get("link_alias_pending"))}
    row.update(id=src["id"], name=src["name"], role=src["role"], region=src.get("region"),
               fingerprint=fingerprint(src), primary=src.get("primary"), attempts=attempts,
               seconds=round(time.monotonic() - started, 2))
    return row, valid


def replay(base, candidates, received, root, today):
    """Run the ACTUAL v2.2 pipeline against private copies, never normal paths."""
    cfg = monitor.ensure_university_source(json.loads(json.dumps(base)))
    pilot_ids = {s["id"] for s in candidates}
    cfg["sources"] = [dict(s, enabled=False) for s in cfg["sources"] if s["id"] not in pilot_ids]
    cfg["sources"] += [dict(s, enabled=True) for s in candidates]
    original = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="szfo-shadow-replay-") as tmp:
        work = Path(tmp)
        (work / "data/news").mkdir(parents=True)
        for name in ("events.json", "seen.json", "feeds.json"):
            shutil.copyfile(root / "data/news" / name, work / "data/news" / name)
        write_json(work / "news_sources.json", cfg)
        def cached(src, _feeds):
            row, items = received[src["id"]]
            status = row["status"]
            return [dict(x) for x in items], (f"error: {row.get('error', status)}" if status == "error"
                                             else f"{row['transport']} {len(items)}")
        try:
            os.chdir(work)
            # No additional feed retrieval, no notify. Real date-audit detail
            # logic can perform its own bounded same-site requests in the pilot.
            with ExitStack() as stack:
                paths = {"SOURCES_FILE": "news_sources.json", "DATA_DIR": "data/news",
                         "EVENTS_FILE": "data/news/events.json", "SEEN_FILE": "data/news/seen.json",
                         "FEEDS_CACHE": "data/news/feeds.json", "RUN_SUMMARY": "run_summary_news.json",
                         "PAGE_FILE": "news.html", "TRACE_FILE": "data/news/last_run_trace.json"}
                for attr, relative in paths.items():
                    stack.enter_context(patch.object(monitor, attr, work / relative))
                stack.enter_context(patch("news_diagnostics.TRACE_FILE", work / paths["TRACE_FILE"]))
                stack.enter_context(patch.object(monitor, "fetch_source", cached))
                fresh, _ = monitor.run(today=today, verbose=False)
            trace = read_json(work / "data/news/last_run_trace.json")
            summary = read_json(work / "run_summary_news.json")
        finally:
            os.chdir(original)
    counts = {}
    for item in trace["records"]:
        counts.setdefault(item["source"], Counter())[item["status"]] += 1
    new_counts = Counter(x["source_id"] for x in fresh)
    for s in candidates:
        sid = s["id"]
        received[sid][0]["editorial"] = dict(counts.get(sid, {}))
        received[sid][0]["would_be_new"] = new_counts[sid]
        received[sid][0]["would_be_new_url_hashes"] = sorted({
            hashlib.sha256(canonical_url(e["link"]).encode()).hexdigest()[:24]
            for e in fresh if e["source_id"] == sid and canonical_url(e["link"])
        })
    return {"would_be_new": fresh, "diagnostics": summary["diagnostics"], "trace": trace}


def load_history(path):
    if path is None or not path.exists():
        return {"version": VERSION, "rotation_cursor": 0, "runs": []}, "missing"
    try:
        if path.stat().st_size > MAX_HISTORY_BYTES:
            raise ValueError("history_too_large")
        h = read_json(path)
        if h["version"] != VERSION or not isinstance(h["runs"], list) or not isinstance(h["rotation_cursor"], int):
            raise ValueError("history_schema")
        for r in h["runs"]:
            if not isinstance(r["run_id"], str) or not isinstance(r["sources"], dict):
                raise ValueError("history_schema")
            if datetime.fromisoformat(r["at"]).tzinfo is None:
                raise ValueError("history_schema")
            for s in r["sources"].values():
                if not isinstance(s["fingerprint"], str) or not isinstance(s["status"], str):
                    raise ValueError("history_schema")
                hashes = s.get("would_be_new_url_hashes", [])
                if not isinstance(hashes, list) or any(not isinstance(x, str) or not re.fullmatch(r"[a-f0-9]{24}", x) for x in hashes):
                    raise ValueError("history_schema")
        return h, "restored"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"version": VERSION, "rotation_cursor": 0, "runs": []}, "invalid_reset"


def advance_history(history, rows, at, run_id, next_cursor):
    upcoming = {"run_id": run_id, "at": at, "sources": {
        row["id"]: {k: row[k] for k in ("status", "fingerprint", "fresh", "valid_unique")}
        | {"would_be_new": row.get("would_be_new", 0),
           "would_be_new_url_hashes": row.get("would_be_new_url_hashes", [])} for row in rows}}
    runs = [r for r in history["runs"] if r["run_id"] != run_id] + [upcoming]
    cutoff = datetime.fromisoformat(at) - timedelta(days=21)
    runs = sorted((r for r in runs if cutoff <= datetime.fromisoformat(r["at"]) <= datetime.fromisoformat(at)),
                  key=lambda r: datetime.fromisoformat(r["at"]))[-MAX_HISTORY:]
    historical_urls = {h for r in runs if r["run_id"] != run_id
                       for data in r["sources"].values() for h in data.get("would_be_new_url_hashes", [])}
    for row in rows:
        row["first_observed_candidate_urls"] = len(set(row.get("would_be_new_url_hashes", [])) - historical_urls)
        samples = [r["sources"].get(row["id"]) for r in runs]
        samples = [s for s in samples if s and s["fingerprint"] == row["fingerprint"]]
        streak = 0
        # A different configuration starts a new streak; absent runs are not
        # evidence of success (rotation probes are never activation candidates).
        for r in reversed(runs):
            s = r["sources"].get(row["id"])
            if not s or s["fingerprint"] != row["fingerprint"] or s["status"] != "healthy":
                break
            streak += 1
        row["history"] = {"checks": len(samples), "healthy": sum(s["status"] == "healthy" for s in samples),
                          "healthy_streak": streak}
        row["technical_gate"] = ("diagnostic_only" if row["role"] in ("primary_probe", "disabled_probe") else
                                 "already_active_control" if row["role"] == "existing_control" else
                                 "link_identity_review" if row["link_alias_pending"] else
                                 "five_healthy_observations" if streak >= 5 else "collect_more_evidence")
    return {"version": VERSION, "rotation_cursor": next_cursor, "runs": runs}


def fallback_scenarios(rows):
    by_id = {r["id"]: r for r in rows}
    groups = {}
    for row in rows:
        if row.get("primary"):
            groups.setdefault(row["primary"], []).append(row)
    return [{"primary": key, "primary_status": by_id[key]["status"],
             "healthy_alternatives": [r["id"] for r in values if r["status"] == "healthy"],
             "simulation": ("primary_healthy" if by_id[key]["status"] == "healthy" else
                            "alternative_healthy" if any(r["status"] == "healthy" for r in values) else "no_healthy_route")}
            for key, values in sorted(groups.items())]


def execute(root, output, prior=None, *, getter=bounded_get, today=None, run_id=None):
    root = Path(root).resolve()
    output = Path(output).resolve()
    # Reports must stay wholly outside the checkout, including via symlinks.
    if output == root or root in output.parents:
        raise ValueError("output_must_be_outside_checkout")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("output_must_be_new_or_empty_directory")
    output.mkdir(parents=True, exist_ok=True)
    now = datetime.now(MSK)
    today = today or now.date()
    run_id = run_id or os.environ.get("GITHUB_RUN_ID") or f"local-{now.isoformat()}"
    base = read_json(root / "news_sources.json")
    registry = read_json(root / "news_sources_shadow.json")
    feeds = read_json(root / "data/news/feeds.json")
    history, history_state = load_history(Path(prior) if prior else None)
    candidates, primaries, rotation, cursor, disabled_total = build_plan(base, registry, history)
    plan = candidates + primaries + rotation
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda s: probe(s, today, feeds, getter), plan))
    received = {s["id"]: result for s, result in zip(plan, results)}
    replay_result = replay(base, candidates, received, root, today)
    rows = [r for r, _ in results]
    history = advance_history(history, rows, now.isoformat(), str(run_id), cursor)
    groups = fallback_scenarios(rows)
    report = {"version": VERSION, "mode": "shadow_only", "editorial_policy": monitor.QUALITY_POLICY_VERSION,
              "run_id": str(run_id), "observed_at": now.isoformat(), "as_of": today.isoformat(),
              "history_load": history_state, "candidate_count": len(candidates), "primary_count": len(primaries),
              "rotation_count": len(rotation), "disabled_eligible": disabled_total,
              "statuses": dict(Counter(r["status"] for r in rows)), "sources": rows,
              "fallback_simulation": groups, "would_be_new": replay_result["would_be_new"],
              "editorial_diagnostics": replay_result["diagnostics"],
              "publication_performed": False, "activation_performed": False}
    write_json(output / "report.json", report)
    write_json(output / "history.json", history)
    write_json(output / "replay_trace.json", replay_result["trace"])
    # Only controlled text and counts in GitHub summary; arbitrary source
    # content remains in JSON, not workflow commands or shell.
    lines = ["# SZFO v2.3 — теневой аудит", "",
             f"Политика: {monitor.QUALITY_POLICY_VERSION}", f"История: {history_state}",
             f"Кандидаты: {len(candidates)}; диагностика основных: {len(primaries)}; ротация: {len(rotation)}",
             f"Потенциально новые события на копии архива: {len(report['would_be_new'])}",
             "**Публикации и отправки Telegram не выполнялись.**", "",
             "| ID | Роль | Статус | Свежих | Серия healthy | Новых на копии | URL впервые |",
             "|---|---|---|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['role']} | {r['status']} | {r['fresh']} | {r['history']['healthy_streak']} | {r.get('would_be_new', 0)} | {r['first_observed_candidate_urls']} |")
    lines += ["", "Проверка пяти наблюдений — только технический ориентир. Нужны ручная оценка редакционной ценности и решение о допуске."]
    (output / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"SOURCE_SHADOW: {VERSION}; checked={len(rows)}; healthy={report['statuses'].get('healthy',0)}; would_be_new={len(report['would_be_new'])}; no publication", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    execute(ROOT, args.output, args.history)


if __name__ == "__main__":
    main()
