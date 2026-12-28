"""Regression cases from the 26–27 December production archive and run #194.
Feed fetch and Telegram network calls are mocked; no live project files are written.
"""
import io
import os
import unittest
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from datetime import date
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

GOV = [{'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области',
  'summary': 'Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».',
  'link': 'http://kremlin.ru/events/president/news/81680',
  'date': '2026-12-26',
  'source': 'Президент России',
  'source_id': 'kremlin',
  'rank': 1,
  'person': 'Семён Машкауцан',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Путин назначил нового главу Мурманской области',
  'summary': '',
  'link': 'https://news.google.com/rss/articles/CBMiiwFBVV95cUxONzBJQzNnM3haZ0ZPbGZBcTZqeU1rUVRxZ1pSbndETk5WQkV1bGtvOTVIZEVkeXNKZVZaWWZYQXFNOF9IcFJNT1JHS3hwZFVhYTlLb0V6cU15NERsanh1ajFzTkZlNExna3hQdGptSUI4MFRCbm5xRmxLVFpBZENvcGg2X2lielhDWmRZ?oc=5',
  'date': '2026-12-26',
  'source': 'Google Новости · Мурманская область',
  'source_id': 'gnews_mur',
  'rank': 4,
  'person': '',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'В Мурманскую область назначили самого молодого главу региона в России',
  'summary': '',
  'link': 'https://b-port.com/news/371409',
  'date': '2026-12-26',
  'source': 'Б-порт',
  'source_id': 'bport',
  'rank': 3,
  'person': '',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Бывший глава правительства Херсонщины назначен врио губернатора Мурманской области',
  'summary': '',
  'link': 'https://news.google.com/rss/articles/CBMihgFBVV95cUxNYVZnejktOFVIOVl0dkRPRkdTVlNtRzNmclJDckZoVlVyNU4xSXlzcmVLVzg2WU1ValN0SE43R2kyMWszajk1TWg1MGFnRzI4eTRGWkRBQUFCY3g5ZDF5dVBzQ0lkZzdTblVXVHNMZVFIVGljbE41QXdJWEV1a1ZzX1ZEWHE1dw?oc=5',
  'date': '2026-12-26',
  'source': 'Google Новости · Мурманская область',
  'source_id': 'gnews_mur',
  'rank': 4,
  'person': '',
  'orgs': []}]
BRIDGE = [{'type': 'launch',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Ленинградская область',
  'title': 'В Кудрово досрочно открыли движение по новой транспортной развязке',
  'summary': 'Губернатор Александр Дрозденко открыл рабочее движение на подъезде к транспортно-пересадочному '
             'узлу «Кудрово». Объект обеспечит транспортную связь будущего ТПУ с федеральной трассой Р-21 '
             '«Кола» и улучшит сообщение между Ленинградской областью и Санкт-Петербургом. Работы велись в '
             'рамках национального проекта «Инфраструктура для жизни». 23 декабря 2026',
  'link': 'https://lenobl.ru/ru/dlya-smi/news/101362/',
  'date': '2026-12-23',
  'source': 'Правительство Ленинградской области',
  'source_id': 'lo_gov',
  'rank': 1,
  'person': '',
  'orgs': []},
 {'type': 'launch',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Ленинградская область',
  'title': 'В Кудрово досрочно открыли движение по новой транспортной развязке',
  'summary': 'Губернатор Александр Дрозденко открыл рабочее движение на подъезде к транспортно-пересадочному '
             'узлу «Кудрово». Объект обеспечит транспортную связь будущего ТПУ с федеральной трассой Р-21 '
             '«Кола» и улучшит сообщение между Ленинградской областью и Санкт-Петербургом. Работы велись в '
             'рамках национального проекта «Инфраструктура для жизни». 23 декабря 2026',
  'link': 'https://lenobl.ru/ru/dlya-smi/news/101362/',
  'date': '2026-12-27',
  'source': 'Правительство Ленинградской области',
  'source_id': 'lo_gov',
  'rank': 1,
  'person': '',
  'orgs': []}]
OTHER = {'type': 'status',
 'level': 'head',
 'org_class': 'business',
 'region': 'Санкт-Петербург',
 'title': 'Петербург и Ленобласть заняли второе место в России по числу магазинных краж',
 'summary': 'Петербург и Ленобласть заняли второе место среди регионов России по числу магазинных краж за '
            'девять месяцев 2026 года. На два региона пришлось 14% случаев из общей статистики, следует из '
            'данных компании BIT. Наибольший процент краж зафиксирован в Москве и Подмосковье — почти 29%, '
            'третье место у Свердловской области — 7,7%. В десятку регионов вошли Иркутская, Тюменская, '
            'Челябинская и Новосибирская области, Башкортостан, Пермский край и Татарстан. Такие данные '
            'аналитики BIT предоставили РБК. Всего за январь–сентябрь 2026 года в стране зафиксировано 250 337 '
            'случаев — на 7,6% больше, чем за аналогичный период 2025-го. За шесть лет количество магазинных '
            'краж выросло почти в шесть раз: с 58,1 тыс. в 2020 году до 328,4 тыс. в 2025-м. Меняется и '
            'характер краж: растёт число повторных инцидентов…',
 'link': 'https://www.dp.ru/a/2026/12/26/peterburg-i-lenoblast-zanjali',
 'date': '2026-12-26',
 'source': 'Деловой Петербург',
 'source_id': 'dp',
 'rank': 3,
 'person': '',
 'orgs': []}
SOURCES = [{'id': 'kremlin', 'name': 'Президент России', 'type': 'rss', 'rank': 1, 'region': None},
 {'id': 'dp', 'name': 'Деловой Петербург', 'type': 'site', 'rank': 3, 'region': 'Санкт-Петербург'},
 {'id': 'lo_gov',
  'name': 'Правительство Ленинградской области',
  'type': 'site',
  'rank': 1,
  'region': 'Ленинградская область'},
 {'id': 'bport', 'name': 'Б-порт', 'type': 'site', 'rank': 3, 'region': 'Мурманская область'},
 {'id': 'gnews_mur',
  'name': 'Google Новости · Мурманская область',
  'type': 'rss',
  'rank': 4,
  'region': 'Мурманская область'}]
CFG = {"sources": SOURCES, "organizations": {}}
MUR = "Мурманская область"
DAY = date(2026, 12, 27)


def rec(title, region=MUR, typ="appointment", when="2026-12-26", **kw):
    return dict(GOV[0], title=title, region=region, type=typ, date=when,
                summary="", link="https://example.test/"+str(abs(hash(title))), **kw)


def setup(st, root):
    for attr,filename in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                           "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json",
                           "RUN_SUMMARY":"summary.json","PAGE_FILE":"news.html",
                           "TRACE_FILE":"trace.json"}.items():
        st.enter_context(patch.object(n,attr,root/filename))
    st.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
    n.save_json(n.SOURCES_FILE,CFG)
    n.save_json(n.EVENTS_FILE,[])
    n.save_json(n.SEEN_FILE,{})


def feed(rows):
    result={}
    for e in rows:
        result.setdefault(e["source_id"],[]).append({k:e[k] for k in ("title","summary","link","date")})
    return result


class EditorialV202(unittest.TestCase):
    def test_real_four_governor_cards_and_name_role(self):
        for e in GOV:
            self.assertEqual(n.governor_stage(e),"acting_governor",e["title"])
        self.assertEqual(n.actor(GOV[0]),"семен:машкауцан")
        for e in GOV[1:]:
            self.assertEqual(n.actor(e),"",e["title"])
        for a,b in combinations(GOV,2):
            self.assertTrue(n.publication_match(a,b,legacy_keys=False))
            self.assertTrue(n.publication_match(b,a,legacy_keys=False))
        out,_=n.reconcile(deepcopy(GOV),CFG)
        self.assertEqual([e["link"] for e in out],[GOV[0]["link"]])

    def test_case_frame_matrix_all_regions(self):
        regions=[
            ("Мурманская область","Мурманской области"),
            ("Ленинградская область","Ленинградской области"),
            ("Псковская область","Псковской области"),
            ("Новгородская область","Новгородской области"),
            ("Вологодская область","Вологодской области"),
            ("Архангельская область","Архангельской области"),
            ("Калининградская область","Калининградской области"),
            ("Республика Коми","Коми"),
            ("Республика Карелия","Республики Карелии"),
            ("Санкт-Петербург","Санкт-Петербурга"),
        ]
        for region,gen in regions:
            anchor=rec(f"Иван Петров назначен врио главы {gen}",region)
            positives=(
                f"Президент назначил нового главу {gen}",
                f"Назначили самого молодого главу {gen}",
                f"Назначен новый глава {gen}",
                f"Новому региону назначили главу {gen}",
                f"Нового главу {gen} назначил президент",
                f"Президент подписал указ о назначении нового главы {gen}",
                f"Президент назначил нового главу {gen} — Ивана Петрова",
            )
            for title in positives:
                with self.subTest(region=region,title=title):
                    e=rec(title,region)
                    self.assertEqual(n.governor_stage(e),"acting_governor")
                    self.assertTrue(n.publication_match(anchor,e))
            negatives=(
                f"Президент назначил нового заместителя главы {gen}",
                f"Врио главы {gen} назначил нового главу комитета",
                f"Президент назначил главу {gen} своим советником",
                f"Президент назначил главу администрации {gen}",
                f"Президент назначил помощника главы {gen}",
                f"Глава {gen} назначил директора предприятия",
                f"Президент назначил главу департамента {gen}",
                f"Президент может назначить нового главу {gen}",
            )
            for title in negatives:
                with self.subTest(region=region,title=title):
                    other=rec(title,region)
                    self.assertEqual(n.governor_stage(other),"")
                    self.assertFalse(n.publication_match(anchor,other))
            self.assertFalse(n.publication_match(anchor,rec(f"Избрали нового главу {gen}",region)))
            self.assertFalse(n.publication_match(anchor,rec(f"Президент назначил нового главу {gen} — Алексея Сидорова",region)))

    def test_new_phrase_stage_and_actor_guards(self):
        self.assertEqual(n.governor_stage(rec("Путин назначил нового губернатора Мурманской области")),"acting_governor")
        self.assertEqual(n.governor_stage(rec("Губернатора Мурманской области назначил Путин")),"acting_governor")
        self.assertEqual(n.actor(rec("Губернатора Мурманской области назначил Путин")),"")
        self.assertEqual(n.governor_stage(rec("В Мурманской области избрали нового губернатора")),"governor_elected")
        for x in ("Бывший глава правительства Херсонщины","Бывший глава правительства Карелии",
                  "Бывший руководитель администрации Заполярья"):
            self.assertEqual(n.actor(rec(x+" назначен врио губернатора Мурманской области")),"")
        self.assertEqual(n.actor(rec("Петров назначен врио губернатора Мурманской области")),":петров")
        self.assertFalse(n.publication_match(GOV[0], rec("Путин назначил нового главу Мурманской области — Ивана Петрова")))
        self.assertFalse(n.publication_match(GOV[0], rec("Путин назначил нового главу Мурманской области",when="2027-01-10")))

    def test_actual_article_date_drift_and_preview(self):
        self.assertTrue(n.same_article_identity(*BRIDGE))
        self.assertTrue(n.publication_match(*BRIDGE,legacy_keys=False))
        self.assertFalse(n.same_article_identity(BRIDGE[0],dict(BRIDGE[1],title="Другой заголовок")))
        out,_=n.reconcile(deepcopy(GOV+BRIDGE),CFG)
        self.assertEqual(len(out),2)
        self.assertEqual([e["date"] for e in out if e["link"]==BRIDGE[0]["link"]],["2026-12-23"])
        with TemporaryDirectory() as td, ExitStack() as st:
            setup(st,Path(td))
            n.save_json(n.EVENTS_FILE,GOV+BRIDGE)
            before=n.EVENTS_FILE.read_bytes()
            st.enter_context(patch("sys.argv",["news_monitor.py","--preview-rebuild"]))
            buf=io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(n.main(),0)
            self.assertEqual(n.EVENTS_FILE.read_bytes(),before)
            self.assertEqual(buf.getvalue().count("REMOVE/MERGE:"),4)
            self.assertIn("2026-12-27; URL уже сохранён",buf.getvalue())

    def test_actual_night_replay_no_repeat_or_lost_other_news(self):
        with TemporaryDirectory() as td, ExitStack() as st:
            setup(st,Path(td))
            n.save_json(n.EVENTS_FILE,[GOV[0],BRIDGE[0]])
            n.save_json(n.SEEN_FILE,{k:e["date"] for e in (GOV[0],BRIDGE[0]) for k in n.event_keys(e)})
            # v2.0.3: the actual theft ranking must now be rejected.
            # Keep an independent genuinely significant event to verify the
            # original delivery/no-repeat contract instead of weakening it.
            control=dict(OTHER,type="launch",
                         title="В Санкт-Петербурге открыли завод микроэлектроники за 3 млрд рублей",
                         summary="Введён в эксплуатацию новый промышленный завод.",
                         link="https://example.test/new-industrial-project")
            feeds=feed(GOV[1:]+[BRIDGE[1],OTHER,control])
            st.enter_context(patch.object(n,"fetch_source",
                side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            fresh,_=n.run(DAY,verbose=False)
            self.assertEqual([e["link"] for e in fresh],[control["link"]])
            current=n.load_json(n.EVENTS_FILE,[])
            self.assertEqual(len(current),3)
            self.assertNotIn(OTHER["link"],[e["link"] for e in current])
            self.assertEqual(sum(e["link"]==BRIDGE[0]["link"] for e in current),1)
            self.assertEqual(sum(e["link"]==GOV[0]["link"] for e in current),1)
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],fresh)
            st.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"42"}))
            send=st.enter_context(patch("notify_telegram.send",return_value=True))
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            for rows in feeds.values():
                for row in rows:
                    row["date"]="2026-12-28"
            fresh,_=n.run(date(2026,12,28),verbose=False)
            self.assertEqual(fresh,[])
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)

    def test_notification_membership_and_duplicate_guard(self):
        # Same URL can carry a distinct event. A last-value dict loses this
        # exact membership even when no duplicates are present.
        distinct=dict(BRIDGE[0],title="Иное событие в обновлённом материале",type="status")
        with TemporaryDirectory() as td, ExitStack() as st:
            setup(st,Path(td))
            st.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"42"}))
            send=st.enter_context(patch("notify_telegram.send",return_value=True))
            n.save_json(n.EVENTS_FILE,[BRIDGE[0],distinct])
            n.save_json(n.RUN_SUMMARY,{"new":[BRIDGE[0]],"diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            n.save_json(n.EVENTS_FILE,BRIDGE)
            n.save_json(n.RUN_SUMMARY,{"new":[BRIDGE[1]],"diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(),1)
            self.assertEqual(send.call_count,1)
            n.save_json(n.EVENTS_FILE,[GOV[0],GOV[1]])
            n.save_json(n.RUN_SUMMARY,{"new":[GOV[1]],"diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(),1)
            self.assertEqual(send.call_count,1)
