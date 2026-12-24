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
ZY_REVERSE = "Заместителем прокурора Псковской области назначили Артёма Зайцева"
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
    {"id":"google_psk","name":"Google Новости · Псковская область","region":PS,"rank":4,"type":"rss"},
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


# Actual archive headlines from 22-23 December; no new facts inferred.
LOSS = "Гендиректор Кольской ГМК погиб в ДТП"
LOSS_LEAD = "Роман Шаркий ехал из Мончегорска в Заполярный"
CASE_FOLLOWUP = "Уголовное дело возбудили после смертельного ДТП с гендиректором «Кольской ГМК»"
INCIDENT_CFG = {
    "sources": [
        {"id":"tass","name":"ТАСС","region":None,"rank":2,"type":"rss"},
        {"id":"bport","name":"Б-порт","region":MU,"rank":3,"type":"rss"},
    ],
    "organizations": {MU:["Кольская ГМК","Кольской ГМК","Северный завод"]},
}


class IncidentInvestigationScope(unittest.TestCase):
    def test_accident_investigation_is_not_a_new_management_event(self):
        orgs = INCIDENT_CFG["organizations"]
        # Alternative phrasings with a fictional company, not factual claims.
        for title, lead in (
            (CASE_FOLLOWUP, ""),
            ("После ДТП с директором Северного завода возбуждено уголовное дело", ""),
            ("Уголовное дело о смертельном ДТП с директором Северного завода возбудили", ""),
            ("После того как директор Северного завода погиб в ДТП, возбудили уголовное дело", ""),
            ("СК возбудил уголовное дело по факту гибели директора Северного завода", ""),
            ("По факту смерти руководителя Северного завода возбудили дело", ""),
            ("Следственный комитет возбудил уголовное дело по факту гибели губернатора Мурманской области", ""),
            ("Возбуждено уголовное дело в связи с гибелью руководителя Северного завода",
             "Дело возбудили в отношении водителя, в ДТП пострадал директор предприятия."),
            ("Уголовное дело возбудили после ДТП с директором Северного завода",
             "Дело возбуждено в отношении водителя, сбившего директора."),
            ("После несчастного случая на Северном заводе возбуждено уголовное дело",
             "Директор предприятия рассказал о происшествии."),
            ("Следственный комитет возбудил уголовное дело о пожаре на Северном заводе",
             "Директор предприятия сообщил о ходе расследования."),
        ):
            with self.subTest(title=title):
                self.assertEqual(n.headline_scope_rejection(title, lead),
                                 "incident_investigation_without_leader_target")
                self.assertIsNone(n.detect_all(title, lead, orgs))
                self.assertIsNone(n.detect_extra(title, lead, orgs))
                for kind in ("ownership", "proceeding", "obituary"):
                    accepted, reason = n.event_relevance(title, lead, {"type":kind},
                                                        INCIDENT_CFG["sources"][1], orgs)
                    self.assertFalse(accepted)
                    self.assertEqual(reason, "incident_investigation_without_leader_target")

    def test_actual_new_decisions_are_not_suppressed(self):
        orgs = INCIDENT_CFG["organizations"]
        # All hypothetical examples below use a fictional organization or no named person.
        for title, lead, expected in (
            (LOSS, LOSS_LEAD, "obituary"),
            ("Гендиректор Северного завода погиб в ДТП, возбуждено уголовное дело", "", "obituary"),
            ("После гибели директора Северного завода назначен новый гендиректор предприятия", "", "appointment"),
            ("Следственный комитет возбудил уголовное дело в отношении губернатора Мурманской области после ДТП",
             "", "proceeding"),
            ("В отношении гендиректора Северного завода возбудили уголовное дело после несчастного случая",
             "", "ownership"),
            ("После аварии на Северном заводе возбудили уголовное дело",
             "Уголовное дело возбуждено в отношении директора Северного завода.", "ownership"),
            ("Задержан гендиректор Северного завода по делу о пожаре", "", "ownership"),
            ("Северный завод сменил собственника после гибели директора", "", "ownership"),
            ("Суд признал банкротом Северный завод", "", "ownership"),
        ):
            with self.subTest(title=title):
                self.assertFalse(n.headline_scope_rejection(title, lead))
                detected = n.detect_all(title, lead, orgs)
                self.assertIsNotNone(detected)
                self.assertEqual(detected["type"], expected)

    def test_actual_accident_pair_rebuild_keeps_only_loss(self):
        records = [
            {**item(LOSS,"2026-12-22",LOSS_LEAD,"loss"),"type":"obituary",
             "source_id":"tass","source":"ТАСС","rank":2,"region":MU,"orgs":[],"person":""},
            {**item(CASE_FOLLOWUP,"2026-12-23",slug="case"),"type":"ownership",
             "source_id":"bport","source":"Б-порт","rank":3,"region":MU,"orgs":[],"person":""},
        ]
        kept, _ = n.reconcile(deepcopy(records), INCIDENT_CFG)
        self.assertEqual([(e["type"],e["date"],e["title"]) for e in kept],
                         [("obituary","2026-12-22",LOSS)])
        self.assertEqual(n.reconcile(deepcopy(kept),INCIDENT_CFG)[0], kept)

    def test_accident_followup_does_not_enter_next_day_notification(self):
        with TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            for attr, name in {"SOURCES_FILE":"sources.json", "EVENTS_FILE":"events.json",
                               "SEEN_FILE":"seen.json", "FEEDS_CACHE":"feeds.json",
                               "RUN_SUMMARY":"run_summary.json", "PAGE_FILE":"news.html",
                               "TRACE_FILE":"trace.json"}.items():
                stack.enter_context(patch.object(n, attr, root/name))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE", root/"trace.json"))
            stack.enter_context(patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN":"test",
                                                        "TELEGRAM_CHAT_ID":"123"}))
            sender = stack.enter_context(patch("notify_telegram.send", return_value=True))
            n.save_json(n.SOURCES_FILE, INCIDENT_CFG)
            feeds = {"tass":[item(LOSS,"2026-12-22",LOSS_LEAD,"loss")]}
            stack.enter_context(patch.object(n, "fetch_source",
                side_effect=lambda src,cache:(feeds.get(src["id"], []), "ok")))
            first, _ = n.run(date(2026,12,22), verbose=False)
            self.assertEqual([e["type"] for e in first], ["obituary"])
            with redirect_stdout(StringIO()):
                self.assertEqual(n.notify(), 0)
            self.assertEqual(sender.call_count, 1)
            feeds.clear()
            feeds["bport"] = [item(CASE_FOLLOWUP,"2026-12-23",slug="case")]
            for day in (date(2026,12,23), date(2026,12,24)):
                fresh, _ = n.run(day, verbose=False)
                self.assertEqual(fresh, [])
                result = n.load_json(n.RUN_SUMMARY,{})
                self.assertEqual(result["new"], [])
                self.assertEqual(result["diagnostics"]["rejection_reasons"]
                    ["incident_investigation_without_leader_target"], 1)
                self.assertEqual(len(n.load_json(n.EVENTS_FILE,[])), 1)
                self.assertNotIn(CASE_FOLLOWUP,n.PAGE_FILE.read_text(encoding="utf-8"))
                with redirect_stdout(StringIO()):
                    self.assertEqual(n.notify(), 0)
                self.assertEqual(sender.call_count, 1)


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

    def test_fronted_deputy_role_active_and_passive_variants(self):
        original = event(ZY, "2026-12-22")
        for title in (
            ZY_REVERSE,
            "Зампрокурором Псковской области назначили Артема Зайцева",
            "Заместителем прокурора Псковской области назначен Артём Зайцев",
            "Заместителем прокурора Псковской области стал Артём Зайцев",
            "На должность заместителя прокурора Псковской области назначили Артёма Зайцева",
            "Заместителем прокурора Псковской области Артёма Зайцева назначили",
            "Заместителем прокурора Псковской области назначили Артёма Александровича Зайцева",
        ):
            with self.subTest(title=title):
                incoming = event(title, "2026-12-23", source="google_psk")
                self.assertEqual(n.prosecutor_deputy_target(title), (PS, "deputy"))
                self.assertEqual(n.event_keys(original), n.event_keys(incoming))
                self.assertTrue(n.publication_match(original, incoming))
                det = n.detect_all(title, "", {})
                self.assertEqual(det["type"], "appointment")
                self.assertEqual(det["level"], "deputy")

    def test_fronted_deputy_role_keeps_distinct_appointments_separate(self):
        original = event(ZY)
        for title in (
            "Заместителем прокурора Псковской области назначили Артёма Петрова",
            "Заместителем прокурора Псковской области назначили Артура Зайцева",
            "Первым заместителем прокурора Псковской области назначили Артёма Зайцева",
            "Заместителем прокурора Мурманской области назначили Артёма Зайцева",
        ):
            with self.subTest(title=title):
                self.assertTrue(n.prosecutor_deputy_identity(event(title)))
                self.assertFalse(n.publication_match(original, event(title)))
        for title in (
            "Заместитель прокурора Псковской области назначил Артёма Зайцева начальником управления",
            "Первый заместитель прокурора Псковской области утвердил назначение начальника управления",
            "Бывший заместитель прокурора Псковской области Артём Зайцев назначен директором завода",
        ):
            with self.subTest(title=title):
                self.assertIsNone(n.prosecutor_deputy_target(title))
                self.assertFalse(n.publication_match(original, event(title)))
        self.assertFalse(n.publication_match(original, event(ZY_REVERSE, "2027-01-20")))
        for title in (
            "Заместителем прокурора Псковской области могут назначить Артёма Зайцева",
            "Заместителем прокурора Псковской области назначили штраф",
            "На должность заместителя прокурора Псковской области утвердили кандидатуру Артёма Зайцева",
        ):
            with self.subTest(title=title):
                det = n.detect_all(title, "", {})
                self.assertFalse(det and n.event_relevance(title, "", det, SOURCES[-2], {})[0])

    def test_fronted_deputy_role_rebuild_preserves_earliest_date(self):
        old = event(ZY, "2026-12-22", source="pai")
        new = event(ZY_REVERSE, "2026-12-23", source="google_psk")
        kept, seen = n.reconcile(deepcopy([new, old]), CFG)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["title"], ZY)
        self.assertEqual(kept[0]["date"], "2026-12-22")
        self.assertTrue(n.blocked_by_seen(n.event_keys(new), seen, date(2026,12,23)))
        self.assertEqual(n.reconcile(deepcopy(kept), CFG)[0], kept)

    def test_fronted_deputy_role_replayed_next_day_no_notification(self):
        with TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            for attr, name in {"SOURCES_FILE":"sources.json", "EVENTS_FILE":"events.json",
                               "SEEN_FILE":"seen.json", "FEEDS_CACHE":"feeds.json",
                               "RUN_SUMMARY":"run_summary.json", "PAGE_FILE":"news.html",
                               "TRACE_FILE":"trace.json"}.items():
                stack.enter_context(patch.object(n, attr, root/name))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE", root/"trace.json"))
            stack.enter_context(patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN":"test",
                                                        "TELEGRAM_CHAT_ID":"123"}))
            sender = stack.enter_context(patch("notify_telegram.send", return_value=True))
            n.save_json(n.SOURCES_FILE, CFG)
            feeds = {"pai":[item(ZY,"2026-12-22",slug="original")]}
            stack.enter_context(patch.object(n, "fetch_source",
                side_effect=lambda src,cache:(feeds.get(src["id"], []), "ok")))
            first, _ = n.run(date(2026,12,22), verbose=False)
            self.assertEqual(len(first), 1)
            with redirect_stdout(StringIO()):
                self.assertEqual(n.notify(), 0)
            self.assertEqual(sender.call_count, 1)
            feeds.clear()
            feeds.update({"google_psk":[item(ZY_REVERSE,"2026-12-23",slug="reverse")]})
            for day in (date(2026,12,23), date(2026,12,24)):
                fresh, _ = n.run(day, verbose=False)
                self.assertEqual(fresh, [])
                self.assertEqual(n.load_json(n.RUN_SUMMARY, {})["new"], [])
                self.assertEqual(len(n.load_json(n.EVENTS_FILE, [])), 1)
                self.assertNotIn(ZY_REVERSE, n.PAGE_FILE.read_text(encoding="utf-8"))
                with redirect_stdout(StringIO()):
                    self.assertEqual(n.notify(), 0)
                self.assertEqual(sender.call_count, 1)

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


# Recorded from the 24 December repository snapshot.
EDITORIAL_CASES = [{'title': 'Соболезнование губернатора Александра Беглова в связи с кончиной заместителя председателя Совета '
           'Санкт-Петербургской общественной организации ветеранов (пенсионеров, инвалидов) войны, труда, '
           'Вооружённых Сил и правоохранительных органов Исая Моисеевича Кузинца…',
  'summary': 'Соболезнование губернатора Александра Беглова в связи с кончиной заместителя председателя '
             'Совета Санкт-Петербургской общественной организации ветеранов (пенсионеров, инвалидов) войны, '
             'труда, Вооружённых Сил и правоохранительных органов Исая Моисеевича Кузинца Наш город понёс '
             'большую утрату. Ушёл из жизни житель блокадного Ленинграда, заместитель председателя Совета '
             'Санкт-Петербургской общественной',
  'region': 'Санкт-Петербург',
  'type': 'obituary',
  'source_id': 'spb_smolny_tg',
  'source': 'Смольный (Telegram)',
  'rank': 1,
  'date': '2026-12-23',
  'link': 'https://t.me/smolnypress/5974',
  'level': 'head',
  'person': 'Вооружённых Сил',
  'orgs': [],
  'org_class': 'gov'},
 {'title': 'Соболезнование губернатора Александра Беглова в связи с кончиной председателя правления '
           'Санкт-Петербургского городского регионального отделения Общероссийской общественной организации '
           '«Дети войны» Виктора Валентиновича Белякова Наш город понес большую утрату.',
  'summary': 'Соболезнование губернатора Александра Беглова в связи с кончиной председателя правления '
             'Санкт-Петербургского городского регионального отделения Общероссийской общественной '
             'организации «Дети войны» Виктора Валентиновича Белякова Наш город понес большую утрату. Ушел '
             'из жизни Виктор Валентинович Беляков – человек, посвятивший себя сохранению памяти о Великой '
             'Отечественной войне, заботе о людях, чье д',
  'region': 'Санкт-Петербург',
  'type': 'obituary',
  'source_id': 'spb_smolny_tg',
  'source': 'Смольный (Telegram)',
  'rank': 1,
  'date': '2026-12-15',
  'link': 'https://t.me/smolnypress/5873',
  'level': 'head',
  'person': 'Виктора Валентиновича',
  'orgs': [],
  'org_class': 'gov'},
 {'title': 'Дрозденко рассказал о планах запуска скоростного трамвая до Кудрово',
  'summary': 'Линию скоростного трамвая из Петербурга в Кудрово могут реализовать за 3 года, сообщил '
             'губернатор Ленобласти Александр Дрозденко. Для строительства линии потребуется согласование с '
             'властями Петербурга. "Губернатору представили проект наземных станций скоростного трамвая. '
             'Идею Александр Дрозденко поддержал, назвав её важным шагом для дальнейшего развития Кудрово. '
             'Предполагается, что реализовать про',
  'region': 'Санкт-Петербург',
  'type': 'launch',
  'source_id': 'dp',
  'source': 'Деловой Петербург',
  'rank': 3,
  'date': '2026-12-23',
  'link': 'https://www.dp.ru/a/2026/12/23/drozdenko-rasskazal-o-planah',
  'level': 'head',
  'person': 'Ленобласти Александр',
  'orgs': [],
  'org_class': 'gov'},
 {'title': 'Суд заключил под стражу москвича, обвиняемого в мошенничестве при строительстве школ в Псковской '
           'области',
  'summary': 'Псковский городской суд заключил под стражу жителя Московской области, генерального директора '
             'ООО «Строй Содружество» и ООО «Авто Содружество», обвиняемого в четырёх преступлениях по части '
             '4 статьи 159 УК РФ (мошенничество). Об этом ПАИ сообщили в объединённой пресс-службе судов '
             'Псковской области. Занимая должность гендиректора в других компаниях, обвиняемый фактически '
             'определял деятельность ООО «',
  'region': 'Калининградская область',
  'type': 'ownership',
  'source_id': 'informpskov',
  'source': 'ПАИ',
  'rank': 3,
  'date': '2026-12-23',
  'link': 'https://informpskov.ru/news/526043.html',
  'level': 'head',
  'person': 'Строй Содружество',
  'orgs': ['Содружество'],
  'org_class': 'gov'},
 {'title': 'Ethiopian Airlines изучит рынок перед запуском рейсов из Петербурга в Эфиопию',
  'summary': 'Из Санкт-Петербурга могут запустить прямые рейсы в Эфиопию в 2027 году. Заинтересованность в '
             'этом проявила авиакомпания Ethiopian Airlines, участник Star Alliance, сообщил ТАСС со ссылкой '
             'на управляющую аэропортом Пулково Оксану Алатаеву.',
  'region': 'Санкт-Петербург',
  'type': 'launch',
  'source_id': 'kommersant_spb',
  'source': 'Коммерсантъ Санкт-Петербург',
  'rank': 2,
  'date': '2026-12-11',
  'link': 'https://www.kommersant.ru/doc/9168648',
  'level': 'head',
  'person': '',
  'orgs': ['Пулково'],
  'org_class': 'podved'},
 {'title': 'Беглов: Петербург ускорил подготовку к запуску ВСМ',
  'summary': 'Сейчас идет строительство одного из самых сложных участков Высокоскоростной магистрали, '
             'сообщил губернатор региона',
  'region': 'Санкт-Петербург',
  'type': 'launch',
  'source_id': 'tass',
  'source': 'ТАСС',
  'rank': 2,
  'date': '2026-12-10',
  'link': 'https://tass.ru/ekonomika/28405853',
  'level': 'head',
  'person': '',
  'orgs': [],
  'org_class': 'gov'}]

class EditorialScope20261224(unittest.TestCase):
    def setUp(self):
        self.orgs = {"Калининградская область": ["Содружество", "Куршская коса"],
                     KA: ["Северный завод"], "Санкт-Петербург": ["Газпром"]}
        self.cfg = {"organizations": self.orgs, "sources": [
            {"id": e["source_id"], "name": e["source"], "region": e["region"],
             "rank": e["rank"], "type": "telegram" if "t.me/" in e["link"] else "rss"}
            for e in EDITORIAL_CASES]}

    def test_condolence_full_name_and_summary_on_telegram(self):
        e = EDITORIAL_CASES[0]
        original = e["summary"].replace(" Наш город", "\nНаш город", 1)
        from html import escape
        markup = ('<div class="tgme_widget_message_wrap"><div data-post="smolnypress/5974">'
                  '<div class="tgme_widget_message_text">' +
                  escape(original).replace("\n", "<br>") + '</div></div></div>')
        got = n.parse_telegram(markup)[0]
        self.assertIn("Исая Моисеевича Кузинца", got["title"])
        self.assertIn("заместителя председателя Совета", got["title"])
        self.assertNotIn("Наш город", got["title"])
        self.assertNotIn("пенсионеров, инвалидов", got["title"])
        self.assertLess(len(got["title"]), 165)
        self.assertTrue(got["summary"].startswith("Наш город"))
        self.assertEqual(n.telegram_post_title(original), got["title"])
        det = n.detect_all(got["title"], got["summary"], self.orgs)
        self.assertEqual(det["type"], "obituary")
        self.assertEqual(det["org_class"], "person")
        self.assertEqual(n.detected_person(det,got["title"],got["summary"]), "Исая Кузинца")

    def test_condolence_old_header_and_incomplete_name(self):
        for e in EDITORIAL_CASES[:2]:
            title, summary = n.condolence_card(e["title"], e["summary"])
            self.assertTrue(title.startswith("Соболезнование губернатора в связи с кончиной"))
            self.assertNotIn("Наш город",title)
            self.assertIn(" — ",title)
            self.assertTrue(summary.startswith("Наш город"))
            self.assertEqual(n.condolence_card(title, summary), (title,summary))
        incomplete = EDITORIAL_CASES[0]["title"][:190] + "…"
        self.assertEqual(n.condolence_card(incomplete, "")[0], incomplete)
        self.assertIsNone(n.detect_all(incomplete,"",self.orgs))
        self.assertIsNone(n.detect_all("Соболезнование губернатора в связи с кончиной поэта", "", self.orgs))

    def test_plans_are_not_completed_launch(self):
        for e in (EDITORIAL_CASES[2], *EDITORIAL_CASES[4:]):
            self.assertEqual(n.headline_scope_rejection(e["title"],e["summary"]), "uncommitted_project_plan")
            self.assertIsNone(n.detect_all(e["title"],e["summary"],self.orgs))
        title = "В Петербурге открыли новую линию скоростного трамвая до Кудрово"
        # Synthetic positive control: a completed major launch, not a real report.
        lead = "Губернатор сообщил о запуске транспортного проекта стоимостью 10 млрд рублей."
        det = n.detect_all(title, lead, self.orgs)
        self.assertEqual(det["type"], "launch")
        self.assertEqual(n.event_region({"region":"Санкт-Петербург"},title,lead,det), LO)
        self.assertFalse(n.uncommitted_launch_plan("Начали строительство линии трамвая до Кудрово в рамках планов запуска"))
        self.assertFalse(n.uncommitted_launch_plan("Компания подписала контракт на строительство завода в рамках планов запуска"))
        self.assertFalse(n.uncommitted_launch_plan("В Петербурге открыли завод и рассказали о планах запуска второй линии"))
        self.assertFalse(n.uncommitted_launch_plan("Назначили нового директора Северного завода перед запуском линии"))

    def test_partial_company_alias_and_direct_target(self):
        e=EDITORIAL_CASES[3]
        self.assertEqual(n.find_org_names(e["summary"],self.orgs),[])
        self.assertIsNone(n.detect_all(e["title"],e["summary"],self.orgs))
        self.assertEqual(n.find_org_names('ООО "Строй Содружество" и ООО «Авто Содружество»',self.orgs),[])
        self.assertEqual(n.find_org_names('ООО «Строй Содружество',self.orgs),[])
        self.assertIn(("Калининградская область","Содружество"),n.find_org_names('ГК «Содружество»',self.orgs))
        self.assertIn(("Санкт-Петербург","Газпром"),n.find_org_names('ООО «Газпром межрегионгаз»',self.orgs))
        self.assertIsNone(n.detect_all("Суд заключил под стражу подрядчика Северного завода",
            "Задержан директор ООО «Другой подрядчик», выполнявшего работы на Северном заводе.",self.orgs))
        self.assertIsNone(n.detect_all("Задержан предприниматель в Карелии",
            "Руководитель Северного завода сообщил об аресте предпринимателя.",self.orgs))
        for title in ("В отношении директора национального парка «Куршская коса» возбуждено уголовное дело",
                      "Задержан бывший гендиректор Северного завода",
                      "Северный завод сменил собственника"):
            with self.subTest(title=title):
                self.assertEqual(n.detect_all(title,"",self.orgs)["type"],"ownership")

    def test_archive_and_fresh_run_share_policy(self):
        kept,_=n.reconcile(deepcopy(EDITORIAL_CASES),self.cfg)
        self.assertEqual(len(kept),2,[e["title"] for e in kept])
        self.assertTrue(all(e["type"]=="obituary" for e in kept))
        self.assertEqual(n.reconcile(deepcopy(kept),self.cfg)[0],kept)
        with TemporaryDirectory() as td, ExitStack() as stack:
            root=Path(td)
            for attr,name in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                              "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json",
                              "RUN_SUMMARY":"run_summary.json","PAGE_FILE":"news.html",
                              "TRACE_FILE":"trace.json"}.items():
                stack.enter_context(patch.object(n,attr,root/name))
            stack.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            # One source per ID; repeated feed sources checked on later runs.
            cfg=deepcopy(self.cfg)
            cfg["sources"]=list({s["id"]:s for s in cfg["sources"]}.values())
            n.save_json(n.SOURCES_FILE,cfg)
            feeds={}
            for e in EDITORIAL_CASES[:4]:
                feeds.setdefault(e["source_id"],[]).append({**e,"date":"2026-12-24"})
            stack.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            fresh,_=n.run(date(2026,12,24),verbose=False)
            self.assertEqual(len(fresh),2,[e["title"] for e in fresh])
            self.assertTrue(all(e["type"]=="obituary" for e in fresh))
            page=n.PAGE_FILE.read_text(encoding="utf-8")
            for e in EDITORIAL_CASES[2:4]:
                self.assertNotIn(e["title"],page)
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],fresh)
            stack.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"123"}))
            sender=stack.enter_context(patch("notify_telegram.send",return_value=True))
            with redirect_stdout(StringIO()):
                self.assertEqual(n.notify(),0)
            self.assertEqual(sender.call_count,1)
            message=sender.call_args.args[2]
            self.assertIn("Исая Моисеевича Кузинца",message)
            self.assertNotIn(EDITORIAL_CASES[2]["title"],message)
            self.assertNotIn(EDITORIAL_CASES[3]["title"],message)
            fresh2,_=n.run(date(2026,12,25),verbose=False)
            self.assertEqual(fresh2,[])
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],[])

if __name__ == "__main__":
    unittest.main()
