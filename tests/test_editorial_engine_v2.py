"""Engine v2.0 acceptance: bounded evidence, actual archive regressions,
metamorphic cases, archive/live/digest parity. No network or real Telegram."""
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os
import unittest

import news_monitor as n

KOMI = "Республика Коми"
PSK = "Псковская область"
MUR = "Мурманская область"
SPB = "Санкт-Петербург"
LO = "Ленинградская область"
REGIONS = [KOMI, PSK, MUR, SPB, LO]
SOURCES = [{"id": f"src{i}", "name": f"Источник {i}", "type": "rss",
            "region": r, "rank": 3} for i, r in enumerate(REGIONS)]
ORGS = {PSK: ["Вектор", "Орбита"], MUR: ["Кольская ГМК"]}
CFG = {"sources": SOURCES, "organizations": ORGS}
DAY = date(2026, 12, 25)

def item(title, summary="", index=0, day="2026-12-25"):
    return dict(title=title, summary=summary, link=f"https://example.test/item/{index}", date=day)

def assess(t, s="", source=None):
    raw = item(t, s)
    raw["title"], raw["summary"] = n.normalized_card_text(t, s)
    return n.editorial_decision(raw, source or SOURCES[0], ORGS)

def record(t, index=0, day="2026-12-25", source=None, summary=""):
    src = source or SOURCES[1]
    data = item(t, summary, index, day)
    d, region, status, reason = n.editorial_decision(data, src, ORGS)
    assert status == "candidate", (t, status, reason)
    return dict(data, type=d["type"], region=region, level=d["level"],
                org_class=d["org_class"], source=src["name"], source_id=src["id"],
                rank=3, person=n.detected_person(d,t,summary),
                orgs=sorted({o[1] for o in d["orgs"]}))

def isolated(stack, root):
    for attr, filename in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                           "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json",
                           "RUN_SUMMARY":"summary.json","PAGE_FILE":"news.html",
                           "TRACE_FILE":"trace.json"}.items():
        stack.enter_context(patch.object(n, attr, root/filename))
    stack.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
    n.save_json(n.SOURCES_FILE, CFG)

class EditorialEngineV2(unittest.TestCase):
    def test_rank_venue_and_origin_not_recipient(self):
        for title in (
            "Путин присвоил уроженцу Мурманской области звание генерала армии",
            "В Мурманске Путин присвоил Куренкову звание генерала армии",
            "В Санкт-Петербурге Путин присвоил главе МЧС воинское звание генерала армии",
            "Путин присвоил начальнику УМВД по Омской области звание генерал-майора в Петербурге",
            "Начальник УМВД по Коми присвоил Ивану Иванову звание генерал-майора",
        ):
            for src in SOURCES:
                with self.subTest(title=title, src=src["id"]):
                    d,r,status,reason=assess(title,source=src)
                    self.assertIsNone(r)
                    self.assertNotEqual(status,"candidate")

    def test_rank_positive_all_publishers_and_venues(self):
        for venue in ("", "В Москве ", "В Санкт-Петербурге ", "В Мурманске "):
            title=venue+"Путин присвоил начальнику УМВД по Коми звание генерал-майора полиции"
            for src in SOURCES:
                with self.subTest(venue=venue,src=src["id"]):
                    _,r,status,reason=assess(title,source=src)
                    self.assertEqual((r,status),(KOMI,"candidate"),reason)
        for bio in ("Ранее он возглавлял управление МВД по Омской области.",
                    "Ранее он служил в Мурманской области.",
                    "Он родился в Санкт-Петербурге."):
            _,r,status,reason=assess("Путин присвоил звание генерал-майора начальнику УМВД по Коми",bio)
            self.assertEqual((r,status),(KOMI,"candidate"),reason)

    def test_lead_with_recipient_and_award_grantor(self):
        _,r,status,reason=assess("Путин присвоил Ивану Иванову звание генерал-майора",
                                 "Начальнику ГУ МЧС России по Мурманской области присвоено звание генерал-майора.")
        self.assertEqual((r,status),(MUR,"candidate"),reason)
        _,r,status,reason=assess("Глава МЧС России присвоил звание генерал-майора начальнику УМВД по Коми")
        self.assertEqual((r,status),(KOMI,"candidate"),reason)
        _,r,status,reason=assess("Генералу армии присвоили звание Героя России в Пскове")
        self.assertEqual((r,status),(PSK,"candidate"),reason)

    def test_appointment_target_precedes_venue(self):
        for venue in ("В Москве","В Санкт-Петербурге","В Мурманске"):
            _,r,status,reason=assess(venue+" Путин назначил начальника УМВД по Коми")
            self.assertEqual((r,status),(KOMI,"candidate"),reason)
        _,r,status,reason=assess("Глава Коми назначил начальника УМВД по Омской области")
        self.assertNotEqual(status,"candidate")
        self.assertIsNone(r)

    def test_observed_archive_noise_and_positive_controls(self):
        for t,why in (
            ("Прощание с погибшим руководителем Кольской ГМК назначено на воскресенье","funeral_schedule_not_personnel_event"),
            ('Заслуженный спасатель Коми Александр Князев: "Один день соревнований равен двум годам обучения"',"honorific_interview_not_new_award"),
            ("Великий Новгород ограничил запуск новогодней пиротехники пятью площадками","seasonal_fireworks_not_significant_project"),
        ):
            with self.subTest(title=t):
                _,r,status,reason=assess(t)
                self.assertEqual((r,status,reason),(None,"relevance_rejected",why))
        for t in ("Гендиректор Кольской ГМК погиб в ДТП",
                  "Иван Петров назначен директором завода «Вектор» в Пскове",
                  "Путин присвоил почётное звание председателю горсовета Апатитов Светлане Кательниковой"):
            with self.subTest(title=t):
                self.assertEqual(assess(t)[2],"candidate")

    def test_kinship_not_target_and_unknown_relative_not_appointee(self):
        for title in (
            "Сын прокурора Петербурга возглавил прокуратуру Кировска",
            "Сын прокурора Санкт-Петербурга Игоря Гуришева назначили Кировским городским прокурором Ленинградской области",
        ):
            for src in SOURCES:
                with self.subTest(title=title,source=src["id"]):
                    _,r,status,reason=assess(title,source=src)
                    self.assertEqual((r,status,reason),(None,"relevance_rejected","relative_appointee_not_identified"))

    def test_title_normalization_parity(self):
        title="Мурманск вошел в десятку призеров премии за качество жизни Заполярную столицу отметили эксперты Финансового университета при Правительстве России."
        for telegram in (False, True):
            x=n.normalized_card_text(title,title+" При оценке учитывали показатели.",is_telegram=telegram)
            self.assertEqual(x[0],"Мурманск вошел в десятку призеров премии за качество жизни")
            self.assertEqual(x,n.normalized_card_text(*x,is_telegram=telegram,archived=True))
        self.assertEqual(n.normalized_card_text("21 Декабря Промышленность Продукция новгородского предприятия «Трансвит» признана лучшей в России","")[0],
                         "Продукция новгородского предприятия «Трансвит» признана лучшей в России")

    def test_named_personnel_identity_and_window(self):
        a=record("Иван Петров назначен директором завода «Вектор» в Пскове",1,day="2026-12-17")
        b=record("Директором завода «Вектор» стал Иван Петров в Пскове",2)
        self.assertTrue(n.personnel_identity(a))
        self.assertEqual(n.event_keys(a),n.event_keys(b))
        self.assertTrue(n.publication_match(a,b))
        self.assertTrue(n.publication_match(b,a,legacy_keys=False))
        self.assertTrue(n.blocked_by_seen(n.event_keys(b),{n.event_keys(a)[0]:a["date"]},DAY))
        c=dict(b,date="2027-01-09")
        self.assertFalse(n.publication_match(a,c))
        distinct=[
            record("Иван Петров назначен директором завода «Орбита» в Пскове",3),
            record("Алексей Сидоров назначен директором завода «Вектор» в Пскове",4),
            record("Иван Петров назначен заместителем директора завода «Вектор» в Пскове",5),
        ]
        for c in distinct:
            with self.subTest(c=c["title"]):
                self.assertFalse(n.publication_match(b,c))
                self.assertFalse(n.publication_match(c,b,legacy_keys=False))
                self.assertFalse(set(n.event_keys(b)) & set(n.event_keys(c)))
                self.assertFalse(n.blocked_by_seen(n.event_keys(c),{n.event_keys(b)[0]:b["date"]},DAY))

    def test_live_rebuild_repeat_and_notification_gate(self):
        title="Иван Петров назначен директором завода «Вектор» в Пскове"
        repeat="Директором завода «Вектор» стал Иван Петров в Пскове"
        other="Алексей Сидоров назначен директором завода «Вектор» в Пскове"
        old=record(title,1,day="2026-12-17")
        bogus=dict(old,link="https://example.test/item/99",title="Прощание с погибшим руководителем Кольской ГМК назначено на воскресенье")
        with TemporaryDirectory() as td, ExitStack() as stack:
            isolated(stack,Path(td))
            n.save_json(n.EVENTS_FILE,[old,bogus])
            n.save_json(n.SEEN_FILE,{k:old["date"] for e in (old,bogus) for k in n.event_keys(e)})
            feeds={SOURCES[0]["id"]:[item(repeat,index=2),item(other,index=3),
                      item("В Мурманске Путин присвоил Куренкову звание генерала армии",index=4)]}
            stack.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            fresh,_=n.run(DAY,verbose=False)
            self.assertEqual([x["title"] for x in fresh],[other])
            events=n.load_json(n.EVENTS_FILE,[])
            self.assertEqual({x["title"] for x in events},{title,other})
            stored=n.load_json(n.RUN_SUMMARY,{})
            self.assertEqual(stored["new"],fresh)
            self.assertEqual(stored["diagnostics"]["quality_policy"],n.QUALITY_POLICY_VERSION)
            self.assertIn(other,n.PAGE_FILE.read_text())
            self.assertNotIn("Куренкову",n.PAGE_FILE.read_text())
            rebuilt,seen=n.reconcile(deepcopy(events),CFG)
            self.assertEqual({e["link"]:e for e in rebuilt},{e["link"]:e for e in events})
            stack.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"42"}))
            send=stack.enter_context(patch("notify_telegram.send",return_value=True))
            self.assertEqual(n.notify(),0)
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            n.save_json(n.EVENTS_FILE,[old])
            self.assertEqual(n.notify(),1)  # stale/out-of-sync digest is not sent
            self.assertEqual(send.call_count,1)
            n.save_json(n.EVENTS_FILE,events)
            feeds={SOURCES[1]["id"]:[item(repeat,index=7,day="2026-12-26"),
                                    item(other,index=8,day="2026-12-26")]}
            fresh,_=n.run(date(2026,12,26),verbose=False)
            self.assertEqual(fresh,[])
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],[])
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)

    def test_malformed_url_roundup_are_vetoed_at_shared_gate(self):
        title="Псковская область: Иван Петров назначен директором завода «Вектор»"
        row=item(title)
        row["link"]="javascript:alert(1)"
        self.assertEqual(n.editorial_decision(row,SOURCES[1],ORGS)[-1],"invalid_article_url")
        row=item("Итоги недели: "+title)
        self.assertEqual(n.editorial_decision(row,SOURCES[1],ORGS)[-1],"multi_story_roundup")

if __name__ == "__main__":
    unittest.main()
