"""Replay regression: real classification + persisted archive + Telegram queue.

Input titles are from the reported incident. Missing article leads are labelled
synthetic in the fixture; no network I/O and no production files are modified.
"""
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import os
import unittest

import news_monitor as n

LO = "Ленинградская область"
PS = "Псковская область"
KA = "Республика Карелия"
MU = "Мурманская область"
NO = "Новгородская область"
AR = "Архангельская область"
V = "Вологодская область"
VISIT = "Путин в Гатчине: он посетил институт ядерной физики"
KREMLIN = "Посещение Петербургского института ядерной физики"
KREMLIN_LEAD = "Владимир Путин посетил расположенный в Гатчине Петербургский институт ядерной физики имени Б. П. Константинова."
BRANCH = "Путин посетил филиал Курчатовского института в Ленинградской области"
ZY = "Артём Зайцев стал новым зампрокурора Псковской области"
OFFICIAL = "Назначен заместитель прокурора Псковской области"
# Synthetic lead, representative of an official release, not a quoted article.
OFFICIAL_LEAD = "Приказом Генерального прокурора Российской Федерации Артём Зайцев назначен заместителем прокурора Псковской области."
CHAPAEV = "Новый председатель Арбитражного суда Карелии Чапаев приступил к работе"
COURT_OLD = "В Арбитражном суде Карелии впервые за два года назначили нового председателя"
COURT_LEAD = "18 декабря к исполнению обязанностей приступил Игорь Чапаев, бывший глава Арбитражного суда Вологодской области."
SMIRNIKOV = "Алексей Смирников возглавил Арбитражный суд Мурманской области"
PYRO = "Великий Новгород ограничил запуск новогодней пиротехники пятью площадками"
# Synthetic misleading annotation: even a facility reference cannot turn a ban into a launch.
PYRO_LEAD = "Администрация определила площадки возле промышленного комплекса и завода."
SOURCES = [
    {"id":"kremlin","name":"Президент России","region":None,"rank":1,"type":"rss"},
    {"id":"47","name":"47news","region":LO,"rank":3,"type":"rss"},
    {"id":"google_arch","name":"Google Новости · Архангельская область","region":AR,"rank":3,"type":"rss"},
    {"id":"pai","name":"ПАИ","region":LO,"rank":2,"type":"rss"},
    {"id":"prosecutor","name":"Прокуратура Псковской области","region":PS,"rank":1,"type":"rss"},
    {"id":"google_v","name":"Google Новости · Вологодская область","region":V,"rank":3,"type":"rss"},
    {"id":"google_m","name":"Google Новости · Мурманская область","region":MU,"rank":3,"type":"rss"},
    {"id":"kommersant","name":"Коммерсантъ Санкт-Петербург","region":"Санкт-Петербург","rank":2,"type":"rss"},
]
CFG = {"sources":SOURCES, "organizations":{}}


def item(title, day="2026-12-22", summary="", slug="fixture"):
    return {"title":title,"summary":summary,"date":day,"link":"https://example.test/" + slug}


def event(title, day="2026-12-22", summary="", source="pai", region=PS, kind="appointment"):
    src = next(s for s in SOURCES if s["id"] == source)
    return {**item(title,day,summary,source+str(len(title))),
            "source":src["name"],"source_id":source,"rank":src["rank"],
            "region":region,"type":kind,"level":"head","org_class":"force",
            "person":"","orgs":[]}


class PublicationIntegrity(unittest.TestCase):
    def test_real_reverse_visit_title(self):
        a=event(KREMLIN,"2026-12-21",KREMLIN_LEAD,"kremlin",LO,"visit")
        for title in (VISIT, BRANCH, "Путин посетил Институт ядерной физики в Гатчине"):
            b=event(title,source="47",region=LO,kind="visit")
            self.assertTrue(n.publication_match(a,b),title)
            self.assertEqual(n.event_keys(a),n.event_keys(b),title)

    def test_other_visitor_or_institute_or_later_visit_not_merged(self):
        a=event(VISIT,region=LO,kind="visit")
        for title in ("Мишустин в Гатчине: он посетил институт ядерной физики",
                      "Путин в Гатчине: он посетил институт физики атмосферы"):
            self.assertFalse(n.publication_match(a,event(title,region=LO,kind="visit")))
        self.assertFalse(n.publication_match(a,event(VISIT,"2026-12-27",region=LO,kind="visit")))
        self.assertFalse(n.blocked_by_seen(n.event_keys(a),{n.event_keys(a)[0]:"2026-12-22"},date(2026,12,27)))

    def test_actual_region_not_summary_or_source(self):
        det=n.detect_all(ZY,"В Ленинградской области он ранее работал в прокуратуре.",{})
        self.assertEqual(det["type"],"appointment")
        self.assertEqual(det["level"],"deputy")
        self.assertEqual(n.event_region(SOURCES[3],ZY,"В Ленинградской области ранее работал.",det),PS)
        self.assertEqual(n.event_region(SOURCES[2],BRANCH,"",{"type":"visit","orgs":[]}),LO)

    def test_official_and_media_same_identity(self):
        a=event(ZY,region=LO)
        for lead in (OFFICIAL_LEAD,
                     "Артём Александрович Зайцев назначен заместителем прокурора Псковской области.",
                     "Назначен заместитель прокурора Псковской области Зайцев Артём Александрович.",
                     "Генпрокурор Александр Гуцан назначил Артёма Зайцева заместителем прокурора Псковской области."):
            b=event(OFFICIAL,summary=lead,source="prosecutor")
            self.assertTrue(n.publication_match(a,b),lead)
            self.assertEqual(n.event_keys(a),n.event_keys(b),lead)

    def test_official_lead_can_supply_name_without_repeating_region(self):
        b=event(OFFICIAL,summary="Артём Зайцев назначен заместителем прокурора.",source="prosecutor")
        self.assertTrue(n.publication_match(event(ZY),b))
        conflict=event(OFFICIAL,summary="Артём Зайцев назначен заместителем прокурора Мурманской области.")
        self.assertFalse(n.publication_match(event(ZY),conflict))

    def test_former_employer_outside_district_is_not_target(self):
        lead="Ранее работал в Москве."
        det=n.detect_all(ZY,lead,{})
        self.assertTrue(n.event_relevance(ZY,lead,det,{"region":None},{})[0])
        self.assertEqual(n.event_region({"region":None},ZY,lead,det),PS)

    def test_visit_mentions_institute_but_visits_other_object(self):
        a=event(VISIT,region=LO,kind="visit")
        b=event("Путин посетил завод в Гатчине в сопровождении директора ПИЯФ",region=LO,kind="visit")
        self.assertFalse(n.visit_canonical_site(b))
        self.assertFalse(n.publication_match(a,b))

    def test_anonymous_deputies_not_publishable(self):
        d=n.detect_all(OFFICIAL,"",{})
        self.assertEqual(n.event_relevance(OFFICIAL,"",d,SOURCES[4],{}),
                         (False,"regional_prosecutor_deputy_appointee_not_identified"))

    def test_two_deputies_and_two_roles_never_merged(self):
        a=event(ZY)
        for title in ("Артём Петров стал новым зампрокурора Псковской области",
                      "Артур Зайцев стал новым зампрокурора Псковской области",
                      "Артём Зайцев назначен первым заместителем прокурора Псковской области",
                      "Артём Зайцев назначен прокурором Псковской области",
                      "Артём Зайцев назначен заместителем прокурора Мурманской области"):
            with self.subTest(title=title):
                b=event(title)
                self.assertFalse(n.publication_match(a,b))
                self.assertNotEqual(n.event_keys(a),n.event_keys(b))
        self.assertFalse(n.publication_match(a,event(ZY,"2027-01-20")))

    def test_current_official_appointing_other_person_not_target(self):
        self.assertIsNone(n.prosecutor_deputy_target(
            "Заместитель прокурора Псковской области Артём Зайцев назначил начальника управления"))
        self.assertIsNone(n.prosecutor_deputy_target(
            "Бывший заместитель прокурора Псковской области Артём Зайцев назначен директором завода"))

    def test_chapaev_headline_surname_even_with_bad_metadata(self):
        a=event(COURT_OLD,"2026-12-18",COURT_LEAD,"google_v",KA)
        b=event(CHAPAEV,source="google_v",region=KA,summary="Алексей Смирников ранее возглавлял другой суд.")
        b["person"]="Алексей Смирников"
        self.assertEqual(n.event_keys(a),n.event_keys(b))
        self.assertTrue(n.publication_match(a,b))
        self.assertFalse(n.publication_match(a,event(SMIRNIKOV,region=MU)))
        self.assertFalse(n.publication_match(a,event(CHAPAEV,"2027-02-15",region=KA)))

    def test_scope_rejects_regulation_not_just_keyword(self):
        for title in (PYRO,"В Пскове запретили запуск фейерверков",
                      "В Новгородской области определили места для запуска салютов",
                      "В Пскове ограничили запуск беспилотников"):
            self.assertTrue(n.headline_scope_rejection(title,PYRO_LEAD),title)
            self.assertIsNone(n.detect_all(title,PYRO_LEAD,{}))
            self.assertFalse(n.event_relevance(title,PYRO_LEAD,{"type":"launch"},SOURCES[-1],{})[0])
        self.assertFalse(n.headline_scope_rejection("В Псковской области открыли завод по производству пиротехники"))
        self.assertFalse(n.headline_scope_rejection("В Петербурге запустили движение трамваев на втором этапе линии «Славянка»"))

    def test_rebuild_repairs_bad_archive_with_no_network(self):
        records=[
            event(KREMLIN,"2026-12-21",KREMLIN_LEAD,"kremlin","Санкт-Петербург","visit"),
            event(VISIT,source="47",region=LO,kind="visit"),
            event(BRANCH,source="google_arch",region=AR,kind="visit"),
            event(ZY,source="pai",region=LO),
            event(OFFICIAL,summary=OFFICIAL_LEAD,source="prosecutor"),
            event(COURT_OLD,"2026-12-18",COURT_LEAD,"google_v",V),
            event(CHAPAEV,source="google_v",region=V),
            event(PYRO,summary=PYRO_LEAD,source="kommersant",region=NO,kind="launch"),
            event(SMIRNIKOV,source="google_m",region=MU)]
        kept,seen=n.reconcile(deepcopy(records),CFG)
        self.assertEqual(len(kept),4,[e["title"] for e in kept])
        self.assertEqual({e["region"] for e in kept},{LO,PS,KA,MU})
        self.assertIn(KREMLIN,[e["title"] for e in kept])
        self.assertNotIn(PYRO,[e["title"] for e in kept])
        kept2,_=n.reconcile(deepcopy(kept),CFG)
        self.assertEqual(kept,kept2)
        self.assertTrue(any(k.startswith("visit_site:") for k in seen))

    def test_upgrade_of_previously_published_identity_is_not_new(self):
        with TemporaryDirectory() as td, ExitStack() as stack:
            root=Path(td)
            for attr,name in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                              "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json",
                              "RUN_SUMMARY":"run_summary.json","PAGE_FILE":"news.html",
                              "TRACE_FILE":"trace.json"}.items():
                stack.enter_context(patch.object(n,attr,root/name))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,CFG)
            feeds={"47":[item(VISIT,"2026-12-21",slug="first-visit")],
                   "pai":[item(ZY,"2026-12-21",slug="first-deputy")]}
            stack.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            fresh,_=n.run(date(2026,12,21),verbose=False)
            self.assertEqual(len(fresh),2)
            feeds.clear()
            feeds.update({"kremlin":[item(KREMLIN,"2026-12-22",KREMLIN_LEAD,"upgrade-visit")],
                          "prosecutor":[item(OFFICIAL,"2026-12-22",OFFICIAL_LEAD,"upgrade-deputy")]})
            fresh,_=n.run(date(2026,12,22),verbose=False)
            self.assertEqual(fresh,[])
            archive=n.load_json(n.EVENTS_FILE,[])
            self.assertEqual(len(archive),2)
            self.assertTrue(all(a["rank"]==1 and a["date"]=="2026-12-21" for a in archive))
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],[])

    def test_real_three_runs_and_notification_queue(self):
        with TemporaryDirectory() as td, ExitStack() as stack:
            root=Path(td)
            paths={"SOURCES_FILE":root/"sources.json","EVENTS_FILE":root/"events.json",
                   "SEEN_FILE":root/"seen.json","FEEDS_CACHE":root/"feeds.json",
                   "RUN_SUMMARY":root/"run_summary_news.json","PAGE_FILE":root/"news.html",
                   "TRACE_FILE":root/"trace.json"}
            for attr,path in paths.items():
                stack.enter_context(patch.object(n,attr,path))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,CFG)
            feeds={}
            stack.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            # Day 1: archive two independent decisions with official and media sources.
            feeds.update({
              "kremlin":[item(KREMLIN,"2026-12-21",KREMLIN_LEAD,"kremlin")],
              "google_v":[item(COURT_OLD,"2026-12-18",COURT_LEAD,"court")]})
            first,_=n.run(date(2026,12,21),verbose=False)
            self.assertEqual(len(first),2,[e["title"] for e in first])
            self.assertEqual(len(n.load_json(n.EVENTS_FILE,[])),2)
            # Day 2: exact titles of the user report, multiple channels, wrong source region.
            feeds.clear()
            feeds.update({
                "47":[item(VISIT,slug="47")],
                "google_arch":[item(BRANCH,slug="google")],
                "pai":[item(ZY,summary="В Ленинградской области ранее работал в прокуратуре.",slug="pai")],
                "prosecutor":[item(OFFICIAL,summary=OFFICIAL_LEAD,slug="prosecutor")],
                "google_v":[item(CHAPAEV,slug="chapaev")],
                "google_m":[item(SMIRNIKOV,slug="smirnikov")],
                "kommersant":[item(PYRO,summary=PYRO_LEAD,slug="pyro")]})
            fresh,_=n.run(date(2026,12,22),verbose=False)
            self.assertEqual({e["region"] for e in fresh},{PS,MU})
            self.assertEqual(len(fresh),2,[e["title"] for e in fresh])
            summary=n.load_json(n.RUN_SUMMARY,{})
            self.assertEqual(summary["new"],fresh)
            self.assertGreaterEqual(summary["diagnostics"]["duplicates"],4)
            self.assertEqual(summary["diagnostics"]["rejection_reasons"]["seasonal_fireworks_not_significant_project"],1)
            self.assertEqual(summary["diagnostics"]["quality_policy"],n.QUALITY_POLICY_VERSION)
            self.assertEqual(len(n.load_json(n.EVENTS_FILE,[])),4)
            html=n.PAGE_FILE.read_text(encoding="utf-8")
            self.assertNotIn(PYRO,html)
            self.assertNotIn(VISIT,html)
            self.assertIn(KREMLIN,html)
            # Actual notification formatter, no Telegram requests. Only 2 new.
            stack.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"123"}))
            sender=stack.enter_context(patch("notify_telegram.send",return_value=True))
            with redirect_stdout(StringIO()):
                self.assertEqual(n.notify(),0)
                self.assertEqual(n.notify(),0)
            self.assertEqual(sender.call_count,1)
            message=sender.call_args.args[2]
            self.assertIn("Псковская область",message)
            self.assertIn(SMIRNIKOV,message)
            self.assertNotIn(VISIT,message)
            self.assertNotIn(CHAPAEV,message)
            self.assertNotIn(PYRO,message)
            # Day 3: all same articles again, no new events or sends.
            fresh3,_=n.run(date(2026,12,23),verbose=False)
            self.assertEqual(fresh3,[])
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],[])
            with redirect_stdout(StringIO()):
                self.assertEqual(n.notify(),0)
            self.assertEqual(sender.call_count,1)
            self.assertEqual(len(n.load_json(n.EVENTS_FILE,[])),4)

if __name__ == "__main__":
    unittest.main()
