"""Regression: a listing timestamp must not turn an old article into today's news."""
import os
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

DAY = date(2026, 12, 30)
MUR = "Мурманская область"
BPORT = {"id": "bport", "name": "Б-порт", "type": "site", "region": MUR,
         "rank": 3, "url": "https://b-port.com/news"}
KREMLIN = {"id": "kremlin", "name": "Президент России", "type": "rss",
           "region": None, "rank": 1}
CFG = {"sources": [BPORT, KREMLIN], "organizations": {}}
OFFICIAL = {
    "type": "appointment", "level": "head", "org_class": "gov", "region": MUR,
    "title": "Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области",
    "summary": "Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».",
    "link": "http://kremlin.ru/events/president/news/81680", "date": "2026-12-26",
    "source": "Президент России", "source_id": "kremlin", "rank": 1,
    "person": "Семён Машкауцан", "orgs": [],
}
DUP = dict(OFFICIAL, title="В Мурманскую область назначили самого молодого главу региона в России",
           summary="14:08 – 26 декабря", link="https://b-port.com/news/371409",
           date="2026-12-30", source="Б-порт", source_id="bport", rank=3, person="")
LISTING = """<a href="/news/371409"><div>
<h3>В Мурманскую область назначили самого молодого главу региона в России</h3>
<p class="mt-2 text-sm text-gray-500">14:08 &ndash; 26 декабря</p>
</div></a>"""


class HtmlPublicationDate20261230(unittest.TestCase):
    def test_real_listing_and_archive(self):
        raw, = n.parse_html_news(LISTING, BPORT["url"])
        self.assertEqual(raw["summary"], DUP["summary"])
        self.assertEqual(raw["date"], "")
        self.assertEqual(n.recover_html_publication_date(raw, BPORT, DAY), date(2026, 12, 26))
        self.assertEqual(raw["date"], OFFICIAL["date"])
        self.assertEqual(raw["summary"], "")
        self.assertFalse(n.publication_match(DUP, OFFICIAL))
        kept, seen = n.reconcile(deepcopy([OFFICIAL, DUP]), CFG)
        self.assertEqual(kept, [OFFICIAL])
        self.assertEqual(n.reconcile(deepcopy(kept), CFG), (kept, seen))

    def test_year_boundaries_and_date_formats(self):
        for text, ref, expected in (
            ("14:08 – 26 декабря", DAY, date(2026, 12, 26)),
            ("09:05 — 31 декабря", date(2027, 1, 1), date(2026, 12, 31)),
            ("08:40-1 января", date(2027, 1, 2), date(2027, 1, 1)),
            ("14:08 – 26 декабря", date(2027, 3, 15), date(2026, 12, 26)),
            ("14:08 – 31 декабря", DAY, date(2025, 12, 31)),
            ("26 декабря 2026, 14:08", DAY, date(2026, 12, 26)),
            ("7:05 – 29 февраля 2024", date(2024, 3, 1), date(2024, 2, 29)),
            ("12:30 – 26\u00a0декабря", DAY, date(2026, 12, 26)),
        ):
            with self.subTest(text=text):
                self.assertEqual(n.listing_dateline_date(text, ref), expected)

    def test_prose_or_invalid_date_never_overrides(self):
        for text in (
            "В 14:08 – 26 декабря произошло назначение",
            "14:08 – 26 декабря состоялась встреча",
            "14:08 – 32 декабря", "24:08 – 26 декабря", "14:60 – 26 декабря",
            "14:08 – 29 февраля 2026", "26 декабря",
            "14:08 – 26 декабря 2027", "", "14:08", "14:08 – 26 декабря; 15:08 – 27 декабря",
        ):
            with self.subTest(text=text):
                raw = {"title": DUP["title"], "summary": text, "date": ""}
                old = deepcopy(raw)
                self.assertIsNone(n.recover_html_publication_date(raw, BPORT, DAY))
                self.assertEqual(raw, old)

    def test_structured_date_and_non_html_unchanged(self):
        for src in (KREMLIN, {"type": "telegram"}, {"type": "curated"}):
            ev = deepcopy(DUP)
            self.assertIsNone(n.recover_html_publication_date(ev, src, DAY, archived=True))
            self.assertEqual(ev, DUP)
        raw = dict(DUP, date="2026-12-29T14:08:00+03:00")
        old = deepcopy(raw)
        self.assertIsNone(n.recover_html_publication_date(raw, BPORT, DAY))
        self.assertEqual(raw, old)

    def test_actual_new_decision_not_suppressed(self):
        # Date is beyond the old anonymous window but really belongs to today.
        new = dict(DUP, summary="11:00 – 30 декабря",
                   title="Иван Петров назначен врио губернатора Мурманской области",
                   person="Иван Петров", link="https://b-port.com/news/999999")
        kept, _ = n.reconcile(deepcopy([OFFICIAL, new]), CFG)
        self.assertEqual({e["link"] for e in kept}, {OFFICIAL["link"], new["link"]})
        self.assertEqual(next(e for e in kept if e["link"] == new["link"])["date"], DAY.isoformat())
        # A separate stage, even for the same individual, remains eligible.
        elected = dict(new, title="Семён Машкауцан избран губернатором Мурманской области")
        self.assertFalse(n.publication_match(OFFICIAL, elected))

    def test_normal_repeated_runs_and_telegram(self):
        listing_item, = n.parse_html_news(LISTING, BPORT["url"])
        # Date-less HTML source actually repeats the article every run.
        feeds = {"bport": [listing_item], "kremlin": []}
        with TemporaryDirectory() as td, ExitStack() as st:
            root = Path(td)
            for attr, filename in {
                "SOURCES_FILE": "sources.json", "EVENTS_FILE": "events.json",
                "SEEN_FILE": "seen.json", "FEEDS_CACHE": "feeds.json",
                "RUN_SUMMARY": "summary.json", "PAGE_FILE": "news.html",
                "TRACE_FILE": "trace.json",
            }.items():
                st.enter_context(patch.object(n, attr, root / filename))
            st.enter_context(patch("news_diagnostics.TRACE_FILE", root / "trace.json"))
            st.enter_context(patch.object(n, "fetch_source", side_effect=lambda src, cache:
                                         (deepcopy(feeds[src["id"]]), "ok")))
            st.enter_context(patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "test", "TELEGRAM_CHAT_ID": "42"}))
            send = st.enter_context(patch("notify_telegram.send", return_value=True))
            n.save_json(n.SOURCES_FILE, CFG)
            n.save_json(n.EVENTS_FILE, [OFFICIAL, DUP])
            for ref, reason in ((DAY, "duplicate"), (date(2026, 12, 31), "old"),
                                (date(2027, 1, 1), "old"), (date(2027, 1, 15), "old")):
                with self.subTest(ref=ref):
                    new, _ = n.run(ref, verbose=False)
                    self.assertEqual(new, [])
                    self.assertEqual(n.load_json(n.EVENTS_FILE, []), [OFFICIAL])
                    rec, = n.load_json(n.TRACE_FILE, {})["records"]
                    self.assertEqual(rec["status"], reason)
                    self.assertEqual(rec["publication_date"], "2026-12-26")
                    self.assertEqual(rec["date_origin"], "html_listing_dateline")
                    self.assertNotIn(DUP["link"], n.PAGE_FILE.read_text())
                    self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 0)
            # A genuinely new item passes, retains its date and is notified.
            fresh_title = "Иван Петров назначен врио губернатора Мурманской области"
            feeds["bport"] = [{"title": fresh_title, "summary": "10:30 – 15 января",
                               "link": "https://b-port.com/news/999999", "date": ""}]
            new, _ = n.run(date(2027, 1, 15), verbose=False)
            self.assertEqual([e["title"] for e in new], [fresh_title])
            self.assertEqual(new[0]["date"], "2027-01-15")
            self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 1)
            new, _ = n.run(date(2027, 1, 16), verbose=False)
            self.assertEqual(new, [])
            self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 1)


if __name__ == "__main__":
    unittest.main()
