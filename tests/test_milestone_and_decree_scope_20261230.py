"""v2.0.6: four out-of-scope event classes and decree attribution.

Exact archive records plus independent positive/negative cases. All feed
and Telegram effects go to temporary paths or mocks.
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

ROWS = [{'type': 'launch',
  'level': 'head',
  'org_class': 'company',
  'region': 'Мурманская область',
  'title': 'Эксперт Бизиков назвал стоимость запуска проекта беспилотной доставки',
  'summary': 'Цена может доходить до 12 млн рублей без учета издержек в дальнейшей эксплуатации, '
             'считает директор Молодежного научно-технического центра МГТУ им. Н.Э. Баумана',
  'link': 'https://tass.ru/ekonomika/28465721',
  'date': '2026-12-30',
  'source': 'ТАСС',
  'source_id': 'tass',
  'rank': 2,
  'person': 'Эксперт Бизиков',
  'orgs': ['МГТУ']},
 {'type': 'award',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Санкт-Петербург',
  'title': 'Александр Беглов вручил награды петербургским спортсменам и поблагодарил их за 6 тысяч '
           'медалей, добытых для города в 2026 году',
  'summary': 'Александр Беглов вручил награды петербургским спортсменам и поблагодарил их за 6 тысяч '
             'медалей, добытых для города в 2026 году Сегодня в Актовом зале Смольного губернатор '
             'Александр Беглов вручил награды в области физической культуры и спорта. «Уходящий год был '
             'непростым, но успешным для петербургской спортивной школы. Лучшим спортсменом года в '
             'России признан петербуржец, пловец Егор Корнев, завоевавший три золотые медали на '
             'чемпионате мира. Наши спортсмены завоевали более шести тысяч медалей, из них 535 - на '
             'международных соревнованиях», - подчеркнул губернатор. Почетное звание «Заслуженный '
             'работник физической культуры Санкт-Петербурга» присвоено 10 тренерам и педагогам. '
             'Нагрудного знака «За заслуги в развитии физической культуры и спорта Санкт-Петербурга» '
             'удостоены 44 человека. Почетного…',
  'link': 'https://t.me/smolnypress/6052',
  'date': '2026-12-29',
  'source': 'Смольный (Telegram)',
  'source_id': 'spb_smolny_tg',
  'rank': 1,
  'person': '',
  'orgs': ['Петербургский спорт']},
 {'type': 'launch',
  'level': 'head',
  'org_class': 'business',
  'region': 'Псковская область',
  'title': 'Новый дом на Рижском проспекте в Пскове досрочно ввели в эксплуатацию',
  'summary': 'Группа компаний «ЛУГ-Девелопмент» завершила строительство многоквартирного дома по '
             'адресу: Рижский проспект, 94г в Пскове. [...]',
  'link': 'http://pln-pskov.ru/npsk/609705.html',
  'date': '2026-12-29',
  'source': 'Псковская лента новостей',
  'source_id': 'pln',
  'rank': 3,
  'person': '',
  'orgs': []},
 {'type': 'status',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Ленинградская область',
  'title': 'Ленинградская АЭС получила разрешение на вывод из эксплуатации второго энергоблока',
  'summary': 'Ленинградская АЭС получила разрешение на вывод из эксплуатации второго энергоблока '
             'Ленинградская АЭС получила лицензию на вывод из эксплуатации второго энергоблока с '
             'реактором РБМК-1000. Разрешение Федеральной службы по экологическому, технологическому и '
             'атомному надзору выдано АО «Концерн Росэнергоатом» и действует до 23 декабря 2056 года. '
             'Таким образом, оба энергоблока первой очереди станции получили правовой статус, '
             'необходимый для начала работ по выводу из эксплуатации. Лицензию на аналогичные работы с '
             'первым энергоблоком Ростехнадзор выдал в декабре 2025 года. По словам директора '
             'Ленинградской АЭС Владимира Перегуды, следующим этапом станет практическая реализация '
             'проекта. При этом главным приоритетом останется безопасность людей и окружающей среды. '
             'Все работы будут проводиться в…',
  'link': 'https://t.me/online47news/100390',
  'date': '2026-12-29',
  'source': 'Online47 (Telegram)',
  'source_id': 'online47_tg',
  'rank': 3,
  'person': '',
  'orgs': ['Ленинградская АЭС', 'Ленинградской АЭС']},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Указом Президента Семён Машкауцан назначен временно исполняющим обязанности губернатора '
           'Мурманской области',
  'summary': '',
  'link': 'https://gov-murman.ru/info/news/580391/',
  'date': '2026-12-30',
  'source': 'Правительство Мурманской области',
  'source_id': 'mur_gov',
  'rank': 1,
  'person': 'Семён Машкауцан',
  'orgs': []},
 {'type': 'appointment',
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
 {'type': 'launch',
  'level': 'head',
  'org_class': 'business',
  'region': 'Ленинградская область',
  'title': 'Госстройнадзор Ленинградской области выдал разрешение на ввод в эксплуатацию жилого '
           'комплекса «Левитан» в Мурино.',
  'summary': 'Госстройнадзор Ленинградской области выдал разрешение на ввод в эксплуатацию жилого '
             'комплекса «Левитан» в Мурино. Строительство завершили АО «ЛенОблАИЖК» и Дирекция '
             'комплексного развития территорий Ленинградской области. Это позволит восстановить права '
             '334 дольщиков, которые ждут квартир с 2013 года. Жилой комплекс «Левитан» на Оборонной '
             'улице состоит из 12 секций высотой до 22 этажей и…',
  'link': 'https://t.me/lenobladminka/31423',
  'date': '2026-12-14',
  'source': 'Ленобласть (Telegram)',
  'source_id': 'lo_tg',
  'rank': 1,
  'person': '',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Новгородская область',
  'title': 'Общественную палату Новгородской области вновь возглавила Ольга Виниченко',
  'summary': '',
  'link': 'https://news.google.com/rss/articles/CBMiVkFVX3lxTE40aGFNRFl2MGZMYmo2RjhXTUo1bmprSjFva0dIVVp6NDZKZVF2bi1pNVdhU0UycnVoRzRWd1Q1S0xxUlM3T2xDX09oZnotQTF1dmRHb193?oc=5',
  'date': '2026-12-29',
  'source': 'Google Новости · Новгородская область',
  'source_id': 'gnews_nov',
  'rank': 4,
  'person': 'Ольга Виниченко',
  'orgs': []}]
SOURCES = [{'id': 'kremlin', 'name': 'Президент России', 'type': 'rss', 'region': None, 'rank': 1},
 {'id': 'tass', 'name': 'ТАСС', 'type': 'rss', 'region': None, 'rank': 2},
 {'id': 'spb_smolny_tg',
  'name': 'Смольный (Telegram)',
  'type': 'telegram',
  'region': 'Санкт-Петербург',
  'rank': 1},
 {'id': 'lo_tg',
  'name': 'Ленобласть (Telegram)',
  'type': 'telegram',
  'region': 'Ленинградская область',
  'rank': 1},
 {'id': 'mur_gov',
  'name': 'Правительство Мурманской области',
  'type': 'site',
  'region': 'Мурманская область',
  'rank': 1},
 {'id': 'pln',
  'name': 'Псковская лента новостей',
  'type': 'site',
  'region': 'Псковская область',
  'rank': 3},
 {'id': 'online47_tg',
  'name': 'Online47 (Telegram)',
  'type': 'telegram',
  'region': 'Ленинградская область',
  'rank': 3},
 {'id': 'gnews_nov',
  'name': 'Google Новости · Новгородская область',
  'type': 'rss',
  'region': 'Новгородская область',
  'rank': 4,
  'region_from_text': True}]

COST, SPORTS, HOUSE, PERMIT, REPRINT, DECREE, SOCIAL_HOUSING, NEW_APPOINTMENT = ROWS
ORGS = {r["region"]: [] for r in ROWS}
for r in ROWS:
    ORGS[r["region"]].extend(r.get("orgs", []))
CFG = {"sources": SOURCES, "organizations": ORGS}
SOURCE_BY_ID = {s["id"]: s for s in SOURCES}
REASONS = (
    "launch_cost_estimate_not_completed_event",
    "routine_collective_sports_ceremony_not_scope",
    "routine_residential_commissioning_not_scope",
    "technical_decommission_permission_not_realized_milestone",
)


class MilestoneAndDecreeScope20261230(unittest.TestCase):
    def test_actual_rows_shared_gate(self):
        for row, reason in zip(ROWS[:4], REASONS):
            with self.subTest(title=row["title"]):
                self.assertEqual(n.editorial_decision(row, SOURCE_BY_ID[row["source_id"]], ORGS)[-2:],
                                 ("relevance_rejected", reason))
        for row in ROWS[4:]:
            with self.subTest(title=row["title"]):
                self.assertEqual(n.editorial_decision(row, SOURCE_BY_ID[row["source_id"]], ORGS)[-2],
                                 "candidate")

    def test_actual_decree_reprint_named_identity_and_windows(self):
        self.assertEqual(n.actor(DECREE), "семен:машкауцан")
        self.assertEqual(n.actor(REPRINT), n.actor(DECREE))
        self.assertEqual(n.governor_key(REPRINT), n.governor_key(DECREE))
        self.assertTrue(n.publication_match(DECREE, REPRINT, legacy_keys=False))
        self.assertTrue(n.publication_match(REPRINT, DECREE, legacy_keys=False))
        self.assertTrue(n.publication_match(DECREE, dict(REPRINT,date="2027-01-09")))
        self.assertFalse(n.publication_match(DECREE, dict(REPRINT,date="2027-01-10")))
        for items in (ROWS, list(reversed(ROWS))):
            kept, index = n.reconcile(deepcopy(items), CFG)
            self.assertEqual({r["link"] for r in kept}, {r["link"] for r in ROWS[5:]})
            self.assertEqual(n.reconcile(deepcopy(kept), CFG), (kept, index))

    def test_authority_prefix_matrix_all_territories(self):
        for region, gen in (
            ("Мурманская область","Мурманской области"), ("Санкт-Петербург","Санкт-Петербурга"),
            ("Ленинградская область","Ленинградской области"),
            ("Архангельская область","Архангельской области"),
            ("Вологодская область","Вологодской области"),
            ("Калининградская область","Калининградской области"),
            ("Псковская область","Псковской области"), ("Новгородская область","Новгородской области"),
            ("Республика Карелия","Республики Карелии"), ("Республика Коми","Республики Коми"),
            ("Ненецкий автономный округ","Ненецкого автономного округа"),
        ):
            anchor = dict(DECREE, region=region, title=f"Иван Петров назначен врио губернатора {gen}")
            for prefix in ("Указом Президента", "Указом Президента РФ", "Указом Президента России",
                           "Указом Президента Российской Федерации",
                           "По указу президента России", "Согласно указу Президента",
                           "Указом Президента России Владимира Путина"):
                with self.subTest(region=region,prefix=prefix):
                    row = dict(REPRINT, region=region,title=f"{prefix} Иван Петров назначен врио губернатора {gen}")
                    self.assertEqual(n.actor(row), n.actor(anchor))
                    self.assertTrue(n.publication_match(anchor,row))
                    self.assertFalse(n.publication_match(anchor,dict(row,title=row["title"].replace("Иван Петров","Алексей Петров"))))
            for t in (f"Указом Президента Иван Петров назначен заместителем губернатора {gen}",
                      f"Указом Президента Иван Петров назначен министром {gen}"):
                self.assertFalse(n.governor_stage(dict(REPRINT,region=region,title=t)))
            for t in (f"Иван Петров избран губернатором {gen}", f"Иван Петров вступил в должность губернатора {gen}"):
                self.assertFalse(n.publication_match(anchor,dict(REPRINT,region=region,title=t)))

    def test_technical_authorization_not_completed_work(self):
        for t in (
            "АЭС получила лицензию на вывод из эксплуатации энергоблока",
            "Ростехнадзор выдал разрешение на вывод из эксплуатации реактора",
            "На вывод из эксплуатации энергоблока выдана лицензия",
            "АЭС получила согласование на демонтаж энергоблока",
            "Ростехнадзор согласовал вывод из эксплуатации энергоблока",
        ):
            with self.subTest(title=t):
                self.assertTrue(n.technical_decommission_permission(t))
        for t in (
            "Второй энергоблок АЭС выведен из эксплуатации",
            "АЭС получила лицензию на эксплуатацию нового энергоблока",
            "На АЭС запущен новый энергоблок",
            "АЭС получила разрешение на вывод из эксплуатации, но первый блок уже вывели из эксплуатации",
        ):
            with self.subTest(title=t):
                self.assertFalse(n.technical_decommission_permission(t))

    def test_ordinary_housing_vs_social_and_institutional_facilities(self):
        for t, summary in (
            ("В Карелии ввели в эксплуатацию многоквартирный дом",""),
            ("В Мурманске сдали жилой комплекс",""),
            ("Новый дом в Вологде ввели в эксплуатацию","Завершилось строительство многоквартирного дома."),
            ("В Коми ввели в эксплуатацию новый жилой корпус",""),
            ("Новостройку в Пскове досрочно ввели в эксплуатацию",""),
        ):
            with self.subTest(title=t):
                self.assertTrue(n.routine_residential_launch(t,summary))
        for t, summary in (
            ("В жилом комплексе в Пскове открыли детский сад",""),
            ("В новом доме открыли поликлинику","Это многоквартирный дом."),
            ("В Ленобласти открыли новый Дом культуры",""),
            ("В Пскове ввели в эксплуатацию многоквартирный дом","Это позволит восстановить права 334 дольщиков."),
            ("В Карелии открыли новый жилой дом","Проект предназначен для переселения жителей из аварийного жилья."),
            ("В Коми сдали жилой комплекс","Социальное жильё для детей-сирот."),
            (SOCIAL_HOUSING["title"],SOCIAL_HOUSING["summary"]),
        ):
            with self.subTest(title=t):
                self.assertFalse(n.routine_residential_launch(t,summary))

    def test_sports_award_scope(self):
        for t in ("В Мурманской области наградили спортсменов",
                  "Губернатор вручил региональные награды тренерам и спортсменам",
                  "Псковские спортсмены получили городские награды",
                  "Спортсмены удостоены наград на ежегодной церемонии"):
            self.assertTrue(n.routine_sports_award_ceremony(t),t)
        for t in ("Путин вручил государственные награды спортсменам",
                  "Президент наградил спортсменов орденом Почёта",
                  "Тренерам вручили награды: Заслуженный тренер России",
                  "Спортсмены выиграли золотые медали чемпионата",
                  "Алексей Петров возглавил комитет по спорту",
                  "Спортивная школа удостоена государственной награды"):
            self.assertFalse(n.routine_sports_award_ceremony(t),t)
        self.assertFalse(n.routine_sports_award_ceremony("Губернатор наградил спортсменов",
                                                        "Вручены государственные награды."))

    def test_estimates_not_actual_launches(self):
        for t in ("Эксперт назвал стоимость запуска проекта",
                  "Специалист оценил затраты запуска новой линии",
                  "Сколько стоит запуск беспилотной доставки",
                  "Стоимость запуска проекта оценили в 12 млн рублей",
                  "Запуск беспилотной доставки оценили в 12 млн рублей"):
            self.assertTrue(n.launch_cost_estimate_only(t),t)
        for t in ("Запущена новая линия стоимостью 12 млн рублей",
                  "В Пскове запустили новую линию и назвали стоимость запуска",
                  "Назвали стоимость запуска, новый завод введён в эксплуатацию",
                  "В Мурманске подписан контракт на запуск производства стоимостью 12 млн рублей"):
            self.assertFalse(n.launch_cost_estimate_only(t),t)

    def test_live_run_rebuild_and_digest(self):
        with TemporaryDirectory() as td, ExitStack() as st:
            root = Path(td)
            for attr, name in {"SOURCES_FILE":"sources.json", "EVENTS_FILE":"events.json",
                               "SEEN_FILE":"seen.json", "FEEDS_CACHE":"feeds.json",
                               "RUN_SUMMARY":"summary.json", "PAGE_FILE":"news.html",
                               "TRACE_FILE":"trace.json"}.items():
                st.enter_context(patch.object(n,attr,root/name))
            st.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,CFG)
            n.save_json(n.EVENTS_FILE,deepcopy(ROWS[:-1]))
            n.save_json(n.SEEN_FILE,{k:e["date"] for e in ROWS[:-1] for k in n.event_keys(e)})
            feeds={}
            for row in ROWS[:5]+[NEW_APPOINTMENT]:
                feeds.setdefault(row["source_id"],[]).append({k:row[k] for k in ("title","summary","date","link")})
            st.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            st.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"42"}))
            send=st.enter_context(patch("notify_telegram.send",return_value=True))
            fresh,_=n.run(date(2026,12,30),verbose=False)
            self.assertEqual([r["link"] for r in fresh],[NEW_APPOINTMENT["link"]])
            self.assertEqual({r["link"] for r in n.load_json(n.EVENTS_FILE,[])},{r["link"] for r in ROWS[5:]})
            reasons=n.load_json(n.RUN_SUMMARY,{})["diagnostics"]["rejection_reasons"]
            for reason in REASONS:
                self.assertEqual(reasons.get(reason),1)
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            for entries in feeds.values():
                for e in entries:
                    e["date"]="2026-12-31"
            fresh,_=n.run(date(2026,12,31),verbose=False)
            self.assertEqual(fresh,[])
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            # Defense in depth: a damaged current-policy digest must never send
            # irrelevant events or a duplicate decision even if archive agrees.
            for ev in ROWS[:5]:
                n.save_json(n.EVENTS_FILE,ROWS)
                n.save_json(n.RUN_SUMMARY,{"new":[ev],"diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
                self.assertEqual(n.notify(),1)
            self.assertEqual(send.call_count,1)
