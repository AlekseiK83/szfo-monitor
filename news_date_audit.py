"""Publication-date evidence and conservative application for significant events.

Only explicit, non-conflicting publication metadata can modify a live
candidate's date. Weak hints stay diagnostic. No archived events are changed
here; publication date is evidence from a source, not the event occurrence.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import ipaddress
import json
import re
import time
from urllib.parse import urljoin, urlsplit

VERSION = "2027-01-01-date-integrity-v2.2"
MAX_DETAIL_REQUESTS = 8
MAX_PER_SOURCE = 2
DETAIL_BUDGET_SECONDS = 35
MAX_DETAIL_BYTES = 2_000_000
MONTHS = {s: i for i, s in enumerate(
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1)}
_MONTH = "|".join(MONTHS)
_CLOCK = r"(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?"
_CALENDAR = re.compile(
    rf"(?:(?P<lead>{_CLOCK})\s*[-–—, ]\s*)?"
    rf"(?P<day>\d{{1,2}})\s+(?P<month>{_MONTH})(?:\s+(?P<year>20\d{{2}})(?:\s+г(?:ода|\.)?)?)?"
    rf"(?:\s*[,–—-]?\s*(?:в\s+)?(?P<tail>{_CLOCK}))?", re.I)
_NUMERIC = re.compile(
    rf"(?:{_CLOCK}\s*[,–—-]?\s+)?(\d{{1,2}})\.(\d{{1,2}})\.(20\d{{2}}|\d{{2}})"
    rf"(?:\s*[,–—-]?\s*(?:в\s+)?{_CLOCK})?")
_ISO = re.compile(r"20\d{2}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?(?:Z|[+-]\d{2}:?\d{2})?)?", re.I)
_RELATIVE = re.compile(rf"(сегодня|вчера)(?:\s*[,–—-]?\s*(?:в\s+)?{_CLOCK})?", re.I)
_URL_DATE = re.compile(r"(?:^|/)(20\d{2})[-/](\d{2})[-/](\d{2})(?=/|$)")
_MARKER = re.compile(r"(?i)(?:^|[-_\s])(?:date|time|pubdate|cdate|datetime)(?:$|[-_\s])|StyledDate|datePublished")
_NONPUBLICATION = re.compile(r"(?i)comment|modified|updated|update|event-date|afisha|calendar|copyright|birthday|related|recommend")
_PUBLISHED = {"article:published_time", "og:article:published_time", "datepublished"}
_UPDATED = {"article:modified_time", "og:article:modified_time", "og:updated_time", "datemodified", "dateupdated"}
_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_HIDDEN = {"script", "style", "noscript", "template"}


def parse_stamp(value, as_of):
    """Return (source calendar date, explicit/inferred) or (None, '')."""
    if not isinstance(value, str):
        return None, ""
    value = " ".join(value.split())
    if not value or len(value) > 120:
        return None, ""
    try:
        if _ISO.fullmatch(value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date(), "explicit"
        if re.match(r"^(?:[A-Za-z]{3},\s*)?\d{1,2}\s+[A-Za-z]{3}\s+\d{4}\s+", value):
            return parsedate_to_datetime(value).date(), "explicit"
        m = _NUMERIC.fullmatch(value)
        if m:
            year = int(m[3]) if len(m[3]) == 4 else 2000 + int(m[3])
            return date(year, int(m[2]), int(m[1])), "explicit" if len(m[3]) == 4 else "inferred"
        m = _CALENDAR.fullmatch(value)
        if m:
            if m["lead"] and m["tail"]:
                return None, ""
            y = int(m["year"]) if m["year"] else as_of.year
            d = date(y, MONTHS[m["month"].lower()], int(m["day"]))
            if not m["year"] and d > as_of:
                d = d.replace(year=y - 1)
            return d, "explicit" if m["year"] else "inferred"
        m = _RELATIVE.fullmatch(value)
        if m:
            return as_of - timedelta(days=int(m[1].lower() == "вчера")), "inferred"
    except (ValueError, OverflowError, TypeError):
        pass
    return None, ""


def _url_identity(url, base=""):
    """Article identity: keep semantic query, ignore www, trailing slash and scheme."""
    try:
        p = urlsplit(urljoin(base, url))
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return ""
        return p.hostname.lower().removeprefix("www.") + (p.path.rstrip("/") or "/") + ("?" + p.query if p.query else "")
    except (TypeError, ValueError):
        return ""


def _hint(origin, raw, grade="inferred"):
    if isinstance(raw, str) and 0 < len(raw.strip()) <= 120:
        return (origin, raw.strip(), grade)
    return None


class _Node:
    __slots__ = ("tag", "attrs", "parent", "children", "links", "marks")
    def __init__(self, tag, attrs=None, parent=None):
        self.tag, self.attrs, self.parent = tag, attrs or {}, parent
        self.children, self.links, self.marks = [], set(), []

    def text(self, cap=400):
        out = []
        length = 0
        stack = list(reversed(self.children))
        while stack and length < cap:
            n = stack.pop()
            if isinstance(n, str):
                out.append(n)
                length += len(n)
            elif n.tag not in _HIDDEN:
                stack.extend(reversed(n.children))
        return " ".join(" ".join(out).split())[:cap]


class _Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("root")
        self.current = self.root
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        a = {key: value or "" for key, value in attrs}
        node = _Node(tag, a, self.current)
        self.nodes.append(node)
        self.current.children.append(node)
        if tag not in _VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        node = self.current
        while node.parent is not None:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


def _parse_doc(page):
    doc = _Document()
    doc.feed(page)
    doc.close()
    return doc


def _date_marks(node, prefix):
    a = node.attrs
    key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
    marker = a.get("class", "") + " " + a.get("id", "")
    if key in _UPDATED or _NONPUBLICATION.search(marker) or "post-inline-date__text" in marker:
        return []
    if key in _PUBLISHED or "pubdate" in a:
        h = _hint(prefix + "_published", a.get("datetime") or a.get("content") or node.text(121), "confirmed")
        return [h] if h else []
    # These exact markers were verified against the relevant live listings.
    if node.tag == "time" or _MARKER.search(marker):
        h = _hint(prefix + "_date_marker", a.get("datetime") or a.get("content") or node.text(121))
        return [h] if h else []
    return []


def attach_listing_hints(items, page, page_url):
    """Read dates only inside an anchor or its small, single-link card.

    Link uniqueness counts all real links, not only links accepted by the
    editorial parser. No date is borrowed from adjacent cards or group headers.
    Does not change title, summary, URL or date (the production fields).
    """
    if not items:
        return
    doc = _parse_doc(page)
    targets = {_url_identity(it.get("link", "")): it for it in items}
    anchors = defaultdict(list)
    host = urlsplit(page_url).hostname or ""
    # Bottom-up limited summaries avoid retaining quadratic link sets.
    for n in reversed(doc.nodes):
        if n.tag == "a":
            href = n.attrs.get("href", "")
            key = _url_identity(href, page_url) if href and not href.startswith("#") else ""
            if key:
                n.links.add(key)
                if key in targets:
                    anchors[key].append(n)
        n.marks.extend(_date_marks(n, "listing"))
        classes = set(n.attrs.get("class", "").split())
        if ((host == "lenobl.ru" and "meta" in classes and n.tag == "div")
                or (host == "53news.ru" and "post-inline__info" in classes and n.tag == "span")):
            h = _hint("listing_source_marker", n.text(121))
            if h:
                n.marks.append(h)
        for child in n.children:
            if isinstance(child, _Node):
                if len(n.links) < 2:
                    n.links.update(sorted(child.links)[:2])
                if len(n.marks) < 12:
                    n.marks.extend(child.marks[:12-len(n.marks)])
        if len(n.links) > 2:
            n.links = set(sorted(n.links)[:2])
    for key, matches in anchors.items():
        hints = []
        for anchor in matches:
            n = anchor
            for _ in range(4):
                if not n or n.links != {key} or n.tag in ("html", "body", "root"):
                    break
                if n.marks:
                    hints.extend(n.marks)
                    # Nearest date-bearing scope wins; don't pick dates of
                    # surrounding group headers or sidebar blocks.
                    break
                n = n.parent
        if hints:
            targets[key]["_date_hints"] = list(dict.fromkeys(hints))[:12]


def _title_key(text):
    return " ".join(re.findall(r"[\w]+", (text or "").casefold().replace("ё", "е")))


def article_hints(page, url, expected_title):
    """Extract only publication metadata belonging to the requested article."""
    doc = _parse_doc(page)
    identity = _url_identity(url)
    canonical = set()
    headings = []
    ld = []
    meta = []
    for n in doc.nodes:
        a = n.attrs
        if n.tag == "link" and "canonical" in a.get("rel", "").lower().split():
            if a.get("href"):
                canonical.add(_url_identity(a["href"], url))
        if n.tag == "meta" and (a.get("property") or a.get("name") or "").lower() == "og:url" and a.get("content"):
            canonical.add(_url_identity(a["content"], url))
        # The Petersburg Diary uses precisely this h2 for the article title.
        if n.tag == "h1" or (n.tag == "h2" and urlsplit(url).hostname == "spbdnevnik.ru"
                             and "news-full--element-title" in a.get("class", "").split()):
            headings.append(n)
        if n.tag == "script" and a.get("type", "").lower().split(";")[0] == "application/ld+json":
            try:
                ld.append(json.loads("".join(c for c in n.children if isinstance(c, str))))
            except (TypeError, ValueError, RecursionError):
                pass
        if n.tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key in _PUBLISHED:
                h = _hint("article_meta_published", a.get("content"), "confirmed")
                if h:
                    meta.append(h)
    matched_headings = [n for n in headings if _title_key(n.text()) == _title_key(expected_title)]
    # A canonical disagreement is a fail-closed indication that we are not on
    # the requested article (including a redirect to a home page).
    if canonical and canonical != {identity}:
        return [], "article_identity_mismatch"
    matching_ld = []
    queue = list(ld)
    visited = 0
    while queue and visited < 300:
        obj = queue.pop()
        visited += 1
        if isinstance(obj, list):
            queue.extend(obj[:300])
            continue
        if not isinstance(obj, dict):
            continue
        graph = obj.get("@graph")
        if isinstance(graph, (list, dict)):
            queue.append(graph)
        typ = obj.get("@type", "")
        types = typ if isinstance(typ, list) else [typ]
        if not any(str(t).lower().split("/")[-1] in ("article", "newsarticle", "reportagenewsarticle", "blogposting", "analysisnewsarticle", "report") for t in types):
            continue
        h = _hint("article_jsonld_published", obj.get("datePublished"), "confirmed")
        if not h:
            continue
        u = obj.get("url") or obj.get("mainEntityOfPage")
        if isinstance(u, dict):
            u = u.get("@id") or u.get("url")
        if isinstance(u, str) and u:
            if _url_identity(u, url) == identity:
                matching_ld.append(h)
        elif _title_key(obj.get("headline") if isinstance(obj.get("headline"), str) else "") == _title_key(expected_title) and expected_title:
            matching_ld.append(h)
    if not canonical and not matched_headings and not matching_ld:
        return [], "article_identity_unverified"
    hints = meta + matching_ld
    # Unbound JSON-LD may describe other articles. Do not use it.
    for h1 in matched_headings:
        n = h1.parent
        for _ in range(2):
            if not n or n.tag in ("html", "body", "root"):
                break
            # Exclude related-news lists: only the immediate title header
            # and one enclosing element; never a full page's date strings.
            todo = [(n, 0)]
            marks = []
            while todo:
                elem, depth = todo.pop()
                if elem.tag in _HIDDEN:
                    continue
                marks.extend(_date_marks(elem, "article_header"))
                # Source-specific verified article header, no body dates.
                host = urlsplit(url).hostname
                if host == "stolicaonego.ru" and elem.tag == "div" and "article__title-bottom" in elem.attrs.get("class", "").split():
                    for c in elem.children:
                        if isinstance(c, _Node) and c.tag == "span":
                            h = _hint("article_header_source_marker", c.text(121))
                            if h:
                                marks.append(h)
                if depth < 3:
                    for c in elem.children:
                        if not isinstance(c, _Node) or c.tag in ("aside", "nav", "footer"):
                            continue
                        if c.tag == "article":
                            # lenobl.ru has the date in the immediate article
                            # after its H1, with an explicit time__article class.
                            if host == "lenobl.ru" and depth == 0:
                                for dc in c.children:
                                    if isinstance(dc, _Node) and "time__article" in dc.attrs.get("class", "").split():
                                        marks.extend(_date_marks(dc, "article_header"))
                            continue
                        todo.append((c, depth + 1))
            if marks:
                hints.extend(marks[:8])
                break
            n = n.parent
    return list(dict.fromkeys(hints))[:16], "ok" if hints else "no_publication_metadata"


def _evidence(hints, as_of):
    rows = set()
    invalid = False
    for origin, raw, grade in hints:
        d, explicitness = parse_stamp(raw, as_of)
        if not d:
            # Ordinary time-only markers are simply missing a calendar day.
            if raw and not re.fullmatch(_CLOCK, raw.strip()) and (
                    origin in ("rss_pubdate", "rss_dc", "atom_published", "atom_updated", "telegram_timestamp", "article_meta_published", "article_jsonld_published")
                    or re.match(r"^(?:20\d{2}-|\d{1,2}\.\d{1,2}\.|\d{1,2}\s+(?:" + _MONTH + r")\b)", raw.strip(), re.I)):
                invalid = True
            continue
        if grade == "updated_only":
            rows.add((origin, d.isoformat(), grade))
        elif d > as_of:
            rows.add((origin, d.isoformat(), "future"))
        else:
            rows.add((origin, d.isoformat(), grade if explicitness == "explicit" else "inferred"))
    evidence = [{"origin": o, "date": d, "grade": g} for o,d,g in sorted(rows)]
    valid = [r for r in evidence if r["grade"] not in ("updated_only", "future")]
    # Strict: no automatic resolution of conflicting calendar days. Weak
    # date hints do not silently override a confirmed publication date.
    dates = {r["date"] for r in valid}
    future = any(r["grade"] == "future" for r in evidence)
    if len(dates) > 1 or (dates and future):
        status, pub = "conflict", None
    elif dates:
        status = "confirmed" if any(r["grade"] == "confirmed" for r in valid) else "inferred"
        pub = next(iter(dates))
    elif future:
        status, pub = "future", None
    elif evidence:
        status, pub = "updated_only", None
    else:
        status, pub = ("invalid" if invalid else "missing"), None
    return status, pub, evidence[:16]


def _allowed_detail(url, source_url):
    """Only public same-host HTTP(S) article URLs (no credentials or IP literals)."""
    try:
        p, s = urlsplit(url), urlsplit(source_url)
        if (p.scheme not in ("http", "https") or not p.hostname or not s.hostname
                or p.username or p.password or p.port not in (None, 80, 443)
                or p.hostname.lower().removeprefix("www.") != s.hostname.lower().removeprefix("www.")
                or "." not in p.hostname or p.hostname.endswith((".local", ".internal", ".localhost"))
                or p.path.rstrip("/") in ("", s.path.rstrip("/"))):
            return False
        try:
            ipaddress.ip_address(p.hostname)
            return False
        except ValueError:
            return True
    except (TypeError, ValueError):
        return False


def decode_html(data, encoding=None):
    """Respect an explicit HTML charset without an expensive guess on each page."""
    if not encoding or encoding.lower() in ("iso-8859-1", "ascii"):
        match = re.search(rb"charset\s*=\s*['\"]?([a-zA-Z0-9_-]+)", bytes(data[:4096]), re.I)
        encoding = match.group(1).decode("ascii") if match else "utf-8"
    try:
        return bytes(data).decode(encoding, errors="replace")
    except (LookupError, UnicodeError):
        return bytes(data).decode("utf-8", errors="replace")


def fetch_article_page(url, source_url, deadline):
    """Bounded same-site detail fetch; no cookies, secrets or arbitrary redirects."""
    import requests
    if not _allowed_detail(url, source_url):
        raise ValueError("detail_url_outside_source")
    current = url
    for _ in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("date_audit_budget")
        with requests.get(current, headers={"User-Agent": "Mozilla/5.0 (compatible; szfo-monitor date audit)",
                          "Accept": "text/html,application/xhtml+xml"},
                          timeout=(min(3, remaining), min(4, remaining)), stream=True,
                          allow_redirects=False) as response:
            if response.is_redirect:
                target = urljoin(current, response.headers.get("Location", ""))
                if not _allowed_detail(target, source_url) or urlsplit(current).scheme == "https" and urlsplit(target).scheme != "https":
                    raise ValueError("detail_redirect_outside_source")
                # Same article identity only; a redirect to another story is
                # not evidence for the requested one.
                if _url_identity(target) != _url_identity(current):
                    raise ValueError("detail_redirect_other_article")
                current = target
                continue
            response.raise_for_status()
            ct = response.headers.get("Content-Type", "").lower()
            if ct and "html" not in ct:
                raise ValueError("detail_not_html")
            data = bytearray()
            for chunk in response.iter_content(32768):
                if time.monotonic() >= deadline:
                    raise TimeoutError("date_audit_budget")
                data.extend(chunk)
                if len(data) > MAX_DETAIL_BYTES:
                    raise ValueError("detail_too_large")
            # requests may default to Latin-1 for a text response.
            return decode_html(data, response.encoding)
    raise ValueError("detail_redirect_limit")


class DateAudit:
    """Collect evidence, optionally apply verified dates, report all decisions."""
    def __init__(self, observed_on, fresh_days, fetch=None, *, enforce=False):
        self.today = observed_on
        self.cutoff = observed_on - timedelta(days=fresh_days)
        self.fetch = fetch
        self.inputs = {}
        self.sources = {}
        self.detail_stats = Counter()
        self.enforce = enforce
        self.detail_counts = Counter()
        self.detail_cache = {}
        self.resolved_details = {}
        self.deadline = None

    def source(self, src, status):
        self.sources[src["id"]] = (src, status)

    def observe(self, index, raw, it, source, source_status, active_date, recovered):
        hints = []
        kind = raw.get("_date_kind")
        if raw.get("date"):
            origin = kind or ("telegram_timestamp" if source.get("type") == "telegram" else
                              "feed_date_unspecified" if source_status.startswith("rss") else "source_date_unspecified")
            # An aggregator date is a date of the indexed item, not proof
            # of the date in the originating article.
            if ("news.google.com" in source.get("url", "") or
                    "google news" in source_status.casefold() or
                    "news.google.com" in (it.get("link") or "")) and origin != "atom_updated":
                origin = "aggregator_feed_date"
            grade = "updated_only" if origin == "atom_updated" else (
                "confirmed" if origin in ("rss_pubdate", "atom_published", "telegram_timestamp") else "inferred")
            h = _hint(origin, raw.get("date"), grade)
            if h:
                hints.append(h)
        if recovered:
            # v2.0.7's exact dateline may have no year: keep it inferred,
            # even though the current editorial path already uses the day.
            h = _hint("html_listing_dateline", recovered.isoformat())
            if h:
                hints.append(h)
        for h in raw.get("_date_hints", []):
            if isinstance(h, (list, tuple)) and len(h) == 3:
                hints.append(tuple(h))
        # Article URL date is a corroborating hint, never proof.
        if source_status.startswith("html "):
            try:
                m = _URL_DATE.search(urlsplit(it.get("link", "")).path)
                if m:
                    hints.append(("article_url_date", "-".join(m.groups()), "inferred"))
            except ValueError:
                pass
        self.inputs[index] = {"source": source["id"], "url": it.get("link", ""),
                              "title": it.get("title", ""), "hints": hints,
                              "listing_error": raw.get("_date_audit_listing_error", ""),
                              "production_date": (active_date or self.today).isoformat(),
                              "effective_date": (active_date or self.today).isoformat(),
                              "date_action": "legacy",
                              "production_origin": "listing_dateline" if recovered else "source_date" if active_date else "collection_day_fallback"}

    def resolve(self, index, *, allow_detail=False):
        """Resolve one input; detail requests/cache shared by preflight and report."""
        if index in self.resolved_details:
            return self.resolved_details[index]
        item = self.inputs[index]
        src, source_status = self.sources[item["source"]]
        hints = list(item["hints"])
        state, val, evidence = _evidence(hints, self.today)
        detail = "not_needed"
        if allow_detail and source_status.startswith("html ") and state != "confirmed":
            url, source_url = item["url"], src.get("news_url") or src.get("url", "")
            identity = _url_identity(url)
            if not self.fetch:
                detail = "disabled"
            elif identity in self.detail_cache:
                cached = self.detail_cache[identity]
                if cached[0] == _title_key(item["title"]):
                    hints.extend(cached[1])
                    detail = "cached_" + cached[2]
                else:
                    detail = "cached_title_mismatch"
            elif not _allowed_detail(url, source_url):
                detail = "outside_source"
            else:
                if self.deadline is None:
                    self.deadline = time.monotonic() + DETAIL_BUDGET_SECONDS
                if (sum(self.detail_counts.values()) >= MAX_DETAIL_REQUESTS
                        or self.detail_counts[item["source"]] >= MAX_PER_SOURCE
                        or time.monotonic() >= self.deadline):
                    detail = "budget_skipped"
                else:
                    self.detail_counts[item["source"]] += 1
                    try:
                        found, detail = article_hints(self.fetch(url, source_url, self.deadline), url, item["title"])
                        hints.extend(found)
                        self.detail_cache[identity] = (_title_key(item["title"]), found, detail)
                    except Exception as e:
                        detail = "fetch_failed_" + type(e).__name__
                        self.detail_cache[identity] = (_title_key(item["title"]), [], detail)
            state, val, evidence = _evidence(hints, self.today)
            self.detail_stats[detail] += 1
        result = (state, val, evidence, detail)
        if allow_detail:
            self.resolved_details[index] = result
        return result

    def choose(self, index, current, *, allow_detail=False):
        """Return (effective calendar date or legacy value, defer future).

        Do not reinterpret imprecise dates, unknown/updated-only metadata
        or conflicting sources. A future is deferred only when explicit
        publication metadata (not a generic future calendar marker) says so.
        """
        if not self.enforce:
            return current, False
        item = self.inputs[index]
        state, val, evidence, detail = self.resolve(index, allow_detail=allow_detail)
        if item["listing_error"]:
            return current, False
        if state == "confirmed":
            effective = date.fromisoformat(val)
            if effective.isoformat() != item["production_date"]:
                item["date_action"] = "confirmed_date_applied"
            elif item["production_origin"] == "collection_day_fallback" and item["date_action"] == "legacy":
                item["date_action"] = "confirmed_fallback"
            item["effective_date"] = effective.isoformat()
            return effective, False
        # Future rows lose their original trust grade in the evidence table;
        # restrict deferral to explicit publication origins, not URL/calendar.
        trusted = {"rss_pubdate", "atom_published", "telegram_timestamp",
                   "listing_published", "article_meta_published",
                   "article_jsonld_published", "article_header_published"}
        if state == "future" and any(r["origin"] in trusted and r["grade"] == "future"
                                      for r in evidence):
            item["date_action"] = "confirmed_future_deferred"
            return current, True
        return current, False

    def finalize(self, records, *, candidates=None, published=None, new_indices=None, duplicate_match=None):
        eligible = {"new", "upgraded", "duplicate"}
        if new_indices is None:
            new_indices = {i for i in self.inputs if records[i]["status"] == "new"}
        ordered = sorted(self.inputs, key=lambda i: (0 if i in new_indices else {"upgraded": 1, "duplicate": 2}.get(records[i]["status"], 3), i))
        results = {}
        for i in ordered:
            item = self.inputs[i]
            state, val, evidence, detail = self.resolve(i, allow_detail=records[i]["status"] in eligible)
            old = bool(val and val < self.cutoff.isoformat())
            rec = {"state": state, "publication_date": val,
                   "production_date": item["production_date"],
                   "production_origin": item["production_origin"],
                   "origins": evidence, "detail": detail,
                   "effective_date": item["effective_date"], "date_action": item["date_action"]}
            if val and val != item["production_date"]:
                rec["date_disagrees"] = True
            if old:
                rec["older_than_freshness_window"] = True
            # Advisory only, for a new candidate whose verified date differs.
            if (i in new_indices and val and val != item["production_date"]
                    and candidates and i in candidates and duplicate_match):
                probe = dict(candidates[i], date=val)
                if any(e is not candidates[i] and duplicate_match(probe, e)
                       for e in (published or [])):
                    rec["possible_repeat_with_corrected_date"] = True
            if item["listing_error"]:
                rec["listing_parse_error"] = item["listing_error"]
            results[i] = rec
        per_source = {}
        examples = []
        total = Counter()
        for sid, (_, status) in self.sources.items():
            per_source[sid] = {"status": status, "items": 0, "states": Counter(), "candidate_states": Counter(),
                               "date_disagreements": 0, "unknown_date_new": 0, "unconfirmed_new": 0, "old_new": 0, "possible_repeat_new": 0, "listing_parse_errors": 0}
        for i, rec in results.items():
            records[i]["date_audit"] = rec
            p = per_source[self.inputs[i]["source"]]
            p["items"] += 1
            p["states"][rec["state"]] += 1
            total[rec["state"]] += 1
            status = records[i]["status"]
            if status in eligible:
                p["candidate_states"][rec["state"]] += 1
            if rec.get("date_disagrees"):
                p["date_disagreements"] += 1
            if rec.get("listing_parse_error"):
                p["listing_parse_errors"] += 1
            if i in new_indices:
                if rec["state"] != "confirmed":
                    p["unconfirmed_new"] += 1
                if rec["state"] not in ("confirmed", "inferred"):
                    p["unknown_date_new"] += 1
                if rec.get("older_than_freshness_window"):
                    p["old_new"] += 1
                if rec.get("possible_repeat_with_corrected_date"):
                    p["possible_repeat_new"] += 1
            if status in eligible and (rec["state"] != "confirmed" or rec.get("date_disagrees")):
                examples.append({"source": records[i]["source"], "url": records[i]["url"],
                                 "title": records[i]["title"], "editorial_status": status, "new_for_notification": i in new_indices, **rec})
        examples.sort(key=lambda r: (0 if r["new_for_notification"] else 1,
                                     0 if r.get("older_than_freshness_window") or r.get("possible_repeat_with_corrected_date") else 1))
        return {"version": VERSION, "mode": "conservative" if self.enforce else "shadow", "observed_on": self.today.isoformat(),
                "items": len(results), "states": dict(total), "sources": per_source,
                "detail_attempts": sum(self.detail_counts.values()), "detail_limit": MAX_DETAIL_REQUESTS,
                "date_actions": dict(Counter(r["date_action"] for r in results.values())),
                "confirmed_stale_deferred": sum(r["date_action"] == "confirmed_date_applied"
                    and records[i]["status"] == "old" for i, r in results.items()),
                "detail_outcomes": dict(self.detail_stats), "examples": examples[:30],
                "date_disagreements": sum(p["date_disagreements"] for p in per_source.values()),
                "unknown_date_new": sum(p["unknown_date_new"] for p in per_source.values()),
                "unconfirmed_new": sum(p["unconfirmed_new"] for p in per_source.values()),
                "listing_parse_errors": sum(p["listing_parse_errors"] for p in per_source.values()),
                "old_new": sum(p["old_new"] for p in per_source.values()),
                "possible_repeat_new": sum(p["possible_repeat_new"] for p in per_source.values())}
