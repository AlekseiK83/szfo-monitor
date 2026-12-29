"""Editorial Engine v2.0.5: retrospective overviews vs atomic news.

Exact archive rows and real trace headings from 29 Dec; no external requests.
"""
import os
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

ROWS = [{'type': 'visit',
  'level': 'head',
  'org_class': 'company',
  'region': 'Санкт-Петербург',
  'title': 'На минувшей неделе в Санкт-Петербурге состоялись сразу два международных события.',
  'summary': 'На минувшей неделе в Санкт-Петербурге состоялись сразу два международных события. Коротко '
             'о них и о новостях федерального уровня. 1. По приглашению Президента России Владимира '
             'Путина на ежегодный неформальный саммит прибыли лидеры стран СНГ. В год 35-летия '
             'Содружества Независимых Государств президенты России, Беларуси, Казахстана, Киргизии, '
             'Таджикистана, Туркменистана, Узбекистана и премьер-министр Армении обсудили новые '
             'инициативы и расширение сотрудничества. 2. На саммите ЕАЭС в Санкт-Петербурге было '
             'принято 16 совместных документов и заявление по Армении. В числе наиболее актуальных '
             'решений Высшего совета – план развития общего рынка газа до 2030 года, распоряжение о '
             'функционировании единого рынка услуг, ряд мер по упрощению и развитию торговли с Сербией '
             'и Пакистаном. 3. Президент…',
  'link': 'https://t.me/a_beglov/16055',
  'date': '2026-12-28',
  'source': 'Александр Беглов (Telegram)',
  'source_id': 'spb_beglov_tg',
  'rank': 1,
  'person': '',
  'orgs': ['Содружество']},
 {'type': 'visit',
  'level': 'head',
  'org_class': 'podved',
  'region': 'Санкт-Петербург',
  'title': 'Путин дал старт новогодней неформальной встрече лидеров СНГ в Петербурге',
  'summary': 'В Петербурге вечером 21 декабря проходит неформальная встреча глав государств — '
             'участников СНГ. Гостей, прибывших на мероприятие в Президентскую библиотеку им. Ельцина, '
             'лично встретил и поприветствовал президент России Владимир Путин. На приглашение '
             'поучаствовать в неформальном саммите лидеров стран СНГ в Петербурге в преддверии Нового '
             'года, откликнулись президент Белоруссии Александр Лукашенко…',
  'link': 'https://www.dp.ru/a/2026/12/21/putin-dal-start-novogodnej',
  'date': '2026-12-21',
  'source': 'Деловой Петербург',
  'source_id': 'dp',
  'rank': 3,
  'person': '',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Псковская область',
  'title': 'Екатерина Астафьева возглавила Центр общественного здоровья и медпрофилактики Псковской '
           'области',
  'summary': 'Заместитель главного врача Псковской областной клинической больницы Екатерина Астафьева '
             'возглавила Центр общественного здоровья и медицинской профилактики Псковской области, '
             'сообщили ПАИ в министерстве здравоохранения региона. Сегодня, 28 декабря, заместитель '
             'министра здравоохранения Псковской области Ирина Жаворонкова представила коллективу '
             'Екатерину Астафьеву в качестве исполняющей обязанности главного врача до процедуры '
             'проведения кадрового конкурса. Екатерина Астафьева ранее работала в различных должностях '
             'в Псковской городской поликлинике. Прошла путь от врача-терапевта до исполняющей '
             'обязанности главного врача поликлиники. В последние годы работала заместителем главного '
             'врача Псковской областной клинической больницы, является главным внештатным терапевтом '
             'министерства…',
  'link': 'https://informpskov.ru/news/526354.html',
  'date': '2026-12-28',
  'source': 'ПАИ',
  'source_id': 'informpskov',
  'rank': 3,
  'person': 'Екатерина Астафьева',
  'orgs': ['Псковская областная клиническая']}]
SOURCES = [{'id': 'spb_beglov_tg',
  'name': 'Александр Беглов (Telegram)',
  'type': 'telegram',
  'region': 'Санкт-Петербург',
  'rank': 1},
 {'id': 'dp', 'name': 'Деловой Петербург', 'type': 'site', 'region': 'Санкт-Петербург', 'rank': 3},
 {'id': 'informpskov', 'name': 'ПАИ', 'type': 'site', 'region': 'Псковская область', 'rank': 3}]

ROUNDUP, SUMMIT, APPOINTMENT = ROWS
CFG = {"sources": SOURCES, "organizations": {}}
BY_ID = {s["id"]: s for s in SOURCES}
REASON = "multi_story_roundup"


class RetrospectiveRoundup20261229(unittest.TestCase):
    def test_exact_archive_and_shared_gate(self):
        self.assertTrue(n.multi_story_roundup(ROUNDUP["title"], ROUNDUP["summary"]))
        self.assertTrue(n.multi_story_roundup(ROUNDUP["title"]))
        self.assertEqual(n.editorial_decision(ROUNDUP, BY_ID[ROUNDUP["source_id"]], {})[-2:],
                         ("relevance_rejected", REASON))
        for row in ROWS[1:]:
            with self.subTest(title=row["title"]):
                self.assertFalse(n.multi_story_roundup(row["title"], row["summary"]))
                self.assertEqual(n.editorial_decision(row, BY_ID[row["source_id"]], {})[-2], "candidate")
        for arr in (ROWS, list(reversed(ROWS))):
            rebuilt, keys = n.reconcile(deepcopy(arr), CFG)
            self.assertEqual({e["link"] for e in rebuilt}, {e["link"] for e in ROWS[1:]})
            self.assertEqual(n.reconcile(deepcopy(rebuilt), CFG), (rebuilt, keys))

    def test_real_trace_headings_and_reprints(self):
        for t in (
            "Коротко о значимых городских событиях минувшей недели.",
            "ГЛАВНЫЕ СОБЫТИЯ МИНУВШЕЙ НЕДЕЛИ",
            "Зарплаты отстали от роста цен, а за браки начнут платить: экономические новости недели",
            "Картина недели Добролюбовка изменит график работы в новогодние праздники",
            "О чем писал «Новый Калининград» на прошедшей неделе",
            "Итоги недели в Мурманской области",
            "Топ-5 громких дел недели: приговор и другие события",
            "Александр Дронов подвёл итоги недели с 21 по",
            "#Что_происходит Главное к вечеру понедельника, 28 декабря.",
            "Дайджест актуальных новостей",
            "Расселение и авиарейсы: главное за день",
            "Александр Беглов: Главные международные события прошедшей недели",
            "Чем запомнилась минувшая неделя",
            "Ежемесячный обзор: открытия и назначения",
            "Новости прошедшего месяца",
            "Новостной дайджест: открытия, новые назначения",
            "Краткий обзор ключевых событий уходящего года",
            "Подвели итоги минувшей недели",
        ):
            with self.subTest(title=t):
                self.assertTrue(n.multi_story_roundup(t))

    def test_implicit_retrospective_all_regions(self):
        for region in ("Санкт-Петербурге", "Ленинградской области", "Архангельской области",
                       "Вологодской области", "Калининградской области", "Мурманской области",
                       "Карелии", "Псковской области", "Коми", "Новгородской области",
                       "Ненецком автономном округе"):
            for t in (
                f"На минувшей неделе в {region} состоялись сразу два международных события.",
                f"За прошедшую неделю в {region} произошло несколько важных событий:",
                f"На прошлой неделе в {region} прошло три значимых события.",
                f"За минувший месяц в {region} состоялось пять знаковых событий.",
            ):
                with self.subTest(title=t):
                    self.assertTrue(n.multi_story_roundup(t))

    def test_specific_events_and_lists_not_roundups(self):
        cases = (
            ("На минувшей неделе глава Коми назначил нового министра", ""),
            ("На минувшей неделе в Петербурге открыли два новых завода", ""),
            ("На прошлой неделе в Мурманске состоялись два заседания совета директоров", ""),
            ("За неделю новый участок трамвая перевёз 200 тысяч пассажиров", ""),
            ("Одной из главных новостей на минувшей неделе стал запуск нового завода", ""),
            ("События форума обсудили на заседании правительства Карелии", ""),
            ("На прошлой неделе состоялись два события фестиваля «Зима»", ""),
            ("В Пскове открылся новый корпус больницы", "1. Открыли операционные. 2. Создали рабочие места."),
            ("В Карелии назначили нового министра", "На минувшей неделе губернатор подвёл итоги работы."),
            ("Завод в Коми стал лауреатом федеральной премии", "В конце статьи читайте также: главное за день"),
            ("Александр Дронов подвёл итоги недели и назначил нового министра", ""),
            ("В Петербурге открылась выставка «Картина недели»", ""),
            ("Итоги работы завода за неделю обсудили на совещании", ""),
            ("Губернатор провёл совещание: итоги недели в сфере промышленности", ""),
            ("Губернатор представил новый состав правительства", ""),
            ("Вступил в должность губернатор Псковской области", ""),
        )
        for t, summary in cases:
            with self.subTest(title=t, summary=summary):
                self.assertFalse(n.multi_story_roundup(t, summary))

    def test_raw_telegram_and_flattened_archive_have_same_decision(self):
        # Actual lead plus two numbered items. No bold digest heading/emoji
        # list needed; Telegram flattens or truncates these during ingestion.
        text = (ROUNDUP["title"] + "\nКоротко о них и о новостях федерального уровня.\n"
                "1. В Санкт-Петербурге прошёл саммит СНГ.\n"
                "2. На саммите ЕАЭС приняты совместные документы.")
        raw_html = ('<div class="tgme_widget_message_wrap js-widget_message_wrap">'
                    '<div class="tgme_widget_message" data-post="a_beglov/16055">'
                    '<div class="tgme_widget_message_text js-message_text">'
                    + text.replace("\n", "<br>") +
                    '</div><time datetime="2026-12-28T12:00:00+03:00"></time></div></div>')
        parsed = n.parse_telegram(raw_html)
        self.assertEqual(len(parsed), 1)
        item = parsed[0]
        self.assertTrue(n.multi_story_roundup(item["title"], item["summary"]))
        title, summary = n.normalized_card_text(item["title"], item["summary"], "spb_beglov_tg", True)
        self.assertTrue(n.multi_story_roundup(title, summary))
        # A legacy flattened title extracted from the first numbered story
        # remains a roundup when its saved body starts with the real intro.
        self.assertTrue(n.multi_story_roundup(SUMMIT["title"], ROUNDUP["summary"]))

    def test_live_run_cleans_archive_and_sends_only_atomic_news(self):
        with TemporaryDirectory() as td, ExitStack() as st:
            root = Path(td)
            for attr, filename in {
                "SOURCES_FILE": "sources.json", "EVENTS_FILE": "events.json",
                "SEEN_FILE": "seen.json", "FEEDS_CACHE": "feeds.json",
                "RUN_SUMMARY": "summary.json", "PAGE_FILE": "news.html", "TRACE_FILE": "trace.json",
            }.items():
                st.enter_context(patch.object(n, attr, root/filename))
            st.enter_context(patch("news_diagnostics.TRACE_FILE", root/"trace.json"))
            n.save_json(n.SOURCES_FILE, CFG)
            n.save_json(n.EVENTS_FILE, deepcopy([ROUNDUP, SUMMIT]))
            n.save_json(n.SEEN_FILE, {k:e["date"] for e in [ROUNDUP,SUMMIT] for k in n.event_keys(e)})
            feeds = {}
            for row in (ROUNDUP, APPOINTMENT):
                feeds.setdefault(row["source_id"], []).append({k:row[k] for k in ("title","summary","link","date")})
            st.enter_context(patch.object(n, "fetch_source",
                    side_effect=lambda src, cache: (feeds.get(src["id"], []), "ok")))
            st.enter_context(patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN":"test", "TELEGRAM_CHAT_ID":"42"}))
            send = st.enter_context(patch("notify_telegram.send", return_value=True))
            fresh, _ = n.run(date(2026,12,29), verbose=False)
            self.assertEqual([e["link"] for e in fresh], [APPOINTMENT["link"]])
            kept = n.load_json(n.EVENTS_FILE, [])
            self.assertEqual({e["link"] for e in kept}, {SUMMIT["link"], APPOINTMENT["link"]})
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"], fresh)
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["diagnostics"]["rejection_reasons"][REASON],1)
            self.assertIn(SUMMIT["title"], n.PAGE_FILE.read_text())
            self.assertIn(APPOINTMENT["title"], n.PAGE_FILE.read_text())
            self.assertNotIn(ROUNDUP["title"], n.PAGE_FILE.read_text())
            stale = set(n.event_keys(ROUNDUP)) - {k for e in kept for k in n.event_keys(e)}
            self.assertFalse(stale.intersection(n.load_json(n.SEEN_FILE,{})))
            self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 1)
            # Another source can reissue the roundup with a fresh date.
            feeds[ROUNDUP["source_id"]][0]["date"] = "2026-12-30"
            feeds[ROUNDUP["source_id"]][0]["link"] += "/copy"
            fresh, _ = n.run(date(2026,12,30), verbose=False)
            self.assertEqual(fresh, [])
            self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 1)
            # Defense in depth: a current-policy but damaged digest is not sent.
            n.save_json(n.EVENTS_FILE, ROWS)
            n.save_json(n.RUN_SUMMARY, {"new":[ROUNDUP], "diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(), 1)
            self.assertEqual(send.call_count, 1)
