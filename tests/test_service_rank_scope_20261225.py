"""Regression for 24 Dec 2026: central MChS promotion republished by two regions.
All tests are isolated; no production writes, HTTP requests or real Telegram sends.
"""
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from unittest.mock import patch
import json
import unittest
import news_monitor as n

MUR = "Мурманская область"
LO = "Ленинградская область"
PSK = "Псковская область"
FIRST = "Путин присвоил Куренкову звание генерала армии"
LEAD = ("Главе МЧС России Александру Куренкову было присвоено воинское звание генерала армии."
        "Соответствующий указ подписал Президент Российской Федерации Владимир Путин 24 декабря. "
        "«Присвоить воинское...")
SECOND = "Путин присвоил главе МЧС воинское звание генерала армии"
SOURCES = [
    {"id":"severpost", "name":"СеверПост", "type":"rss", "region":MUR, "rank":3},
    {"id":"47news", "name":"47news", "type":"rss", "region":LO, "rank":3},
]
CFG = {"sources":SOURCES, "organizations":{}}
def row(title, summary, link, src, day="2026-12-24"):
    return {"type":"title","level":"head","org_class":"force","region":src["region"],
            "title":title,"summary":summary,"link":link,"date":day,"source":src["name"],
            "source_id":src["id"],"rank":3,"person":"","orgs":[]}
A = row(FIRST, LEAD, "https://severpost.ru/read/217796", SOURCES[0])
B = row(SECOND, "", "https://47news.ru/articles/297608/", SOURCES[1])
LOCAL = row("Начальнику ГУ МЧС России по Ленинградской области присвоено звание генерал-майора",
            "", "https://example.test/local-rank", SOURCES[0])

class ServiceRankScope(unittest.TestCase):
    def assess(self, title, summary="", source=None, orgs=None):
        src = source or SOURCES[0]
        orgs = orgs or {}
        d = n.detect_all(title, summary, orgs)
        self.assertIsNotNone(d, title)
        return (n.event_relevance(title, summary, d, src, orgs),
                n.event_region(src, title, summary, d))

    def test_actual_two_reprints_rejected_independently_of_source(self):
        for item in (A, B):
            for src in (*SOURCES, {"region":"Санкт-Петербург"}, {"region":None}):
                with self.subTest(title=item["title"], source=src):
                    self.assertEqual(self.assess(item["title"],item["summary"],src),
                                     ((False,"central_federal_service_rank_not_szfo"),None))

    def test_unnamed_or_named_rank_without_regional_evidence(self):
        for title in ("Путин присвоил Куренкову звание генерала армии",
                      "Путин присвоил Ивану Иванову воинское звание генерал-майора",
                      "Начальнику ведомства присвоено специальное звание генерал-майора"):
            with self.subTest(title=title):
                self.assertEqual(self.assess(title),
                                 ((False,"service_rank_without_regional_recipient"),None))

    def test_central_recipient_not_made_local_by_ceremony_or_other_region(self):
        for title, lead in (
            ("В Петербурге Путин присвоил главе МЧС России звание генерала армии",""),
            ("Путин присвоил главе МЧС новое звание",LEAD),
            ("Путин присвоил Куренкову звание генерала армии в Санкт-Петербурге",LEAD),
            ("Глава МЧС России получил воинское звание генерала армии в Мурманске",""),
            ("Звание генерала армии получил глава МЧС России в Петербурге",""),
            ("Путин присвоил директору ФСБ воинское звание генерала армии",""),
        ):
            with self.subTest(title=title):
                # Some nominal phrasings are already rejected by detection.
                # Verify the scope guard even if a future classifier recognizes them.
                d = n.detect_all(title,lead,{})
                if d is not None:
                    self.assertEqual(self.assess(title,lead),
                                     ((False,"central_federal_service_rank_not_szfo"),None))
                else:
                    d = {"type":"title", "level":"head", "org_class":"force", "orgs":[]}
                    self.assertEqual(n.event_relevance(title,lead,d,SOURCES[0],{}),
                                     (False,"central_federal_service_rank_not_szfo"))
                    self.assertIsNone(n.event_region(SOURCES[0],title,lead,d))

    def test_real_regional_recipient_preserved_even_from_wrong_source(self):
        for title, lead, region in (
            (LOCAL["title"],"",LO),
            ("Путин присвоил начальнику УМВД по Коми звание генерал-майора полиции","", "Республика Коми"),
            ("Путин присвоил главе МЧС по Карелии звание генерал-майора","", "Республика Карелия"),
            ("Путин присвоил звание генерал-майора Ивану Иванову",
             "Начальнику ГУ МЧС России по Мурманской области присвоено звание генерал-майора.",MUR),
            # A nationwide minister is the grantor, not the recipient.
            ("Глава МЧС России присвоил звание генерал-майора начальнику УМВД по Коми","", "Республика Коми"),
        ):
            with self.subTest(title=title):
                (ok, reason), target = self.assess(title,lead,SOURCES[1])
                self.assertTrue(ok, reason)
                self.assertEqual(target,region)

    def test_other_award_not_confused_with_grade_in_recipient_description(self):
        title="Генералу армии присвоили звание Героя России в Пскове"
        (ok, reason), target = self.assess(title)
        self.assertTrue(ok,reason)
        self.assertEqual(target,PSK)
        d=n.detect_all(title,"",{})
        self.assertIsNone(n.service_rank_scope(title,"",d))

    def test_known_named_organization_without_explicit_geography(self):
        title="Командующему Балтийским флотом присвоено звание адмирала"
        (ok, reason), target=self.assess(title,orgs={"Калининградская область":["Балтийский флот"]})
        self.assertTrue(ok,reason)
        self.assertEqual(target,"Калининградская область")

    def test_archive_rebuild_removes_both_and_only_both(self):
        kept, seen = n.reconcile(deepcopy([A,B,LOCAL]),CFG)
        self.assertEqual([e["link"] for e in kept],[LOCAL["link"]])
        self.assertEqual(kept[0]["region"],LO)
        again, again_seen = n.reconcile(deepcopy(kept),CFG)
        self.assertEqual(again,kept)
        self.assertEqual(again_seen,seen)

    def test_fresh_run_and_next_day_reprints_do_not_return(self):
        with TemporaryDirectory() as td, ExitStack() as stack:
            root=Path(td)
            for attr,name in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                              "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json","RUN_SUMMARY":"run.json",
                              "PAGE_FILE":"news.html","TRACE_FILE":"trace.json"}.items():
                stack.enter_context(patch.object(n,attr,root/name))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,CFG)
            # Seed the actual archived bad cards and their previous keys.
            n.save_json(n.EVENTS_FILE,[A,B])
            n.save_json(n.SEEN_FILE,{k:A["date"] for e in (A,B) for k in n.event_keys(e)})
            feeds={"severpost":[A,LOCAL],"47news":[B]}
            stack.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            first,_=n.run(date(2026,12,24),verbose=False)
            self.assertEqual([e["link"] for e in first],[LOCAL["link"]])
            feeds={"severpost":[dict(A,date="2026-12-25")],"47news":[dict(B,date="2026-12-25")]}
            second,_=n.run(date(2026,12,25),verbose=False)
            self.assertEqual(second,[])
            events=n.load_json(n.EVENTS_FILE,[])
            self.assertEqual([e["link"] for e in events],[LOCAL["link"]])
            self.assertNotIn(FIRST,n.PAGE_FILE.read_text(encoding="utf-8"))
            self.assertNotIn(SECOND,n.PAGE_FILE.read_text(encoding="utf-8"))
            for ev in (A,B):
                self.assertFalse(set(n.event_keys(ev)) & set(n.load_json(n.SEEN_FILE,{})))
            summary=n.load_json(n.RUN_SUMMARY,{})
            self.assertEqual(summary["new"],[])

if __name__=="__main__":
    unittest.main()
