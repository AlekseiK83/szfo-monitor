"""Editorial scope regression: concrete 27 Dec archive examples and controls.
Network/Telegram are mocked; repository data are not modified.
"""
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

ROWS = [{'type': 'status',
  'level': 'head',
  'org_class': 'business',
  'region': 'Санкт-Петербург',
  'title': 'Петербург и Ленобласть заняли второе место в России по числу магазинных краж',
  'summary': 'Петербург и Ленобласть заняли второе место среди регионов России по числу магазинных краж за '
             'девять месяцев 2026 года. На два региона пришлось 14% случаев из общей статистики, следует из '
             'данных компании BIT. Наибольший процент краж зафиксирован в Москве и Подмосковье — почти 29%, '
             'третье место у Свердловской области — 7,7%. В десятку регионов вошли Иркутская, Тюменская, '
             'Челябинская и Новосибирская области, Башкортостан, Пермский край и Татарстан. Такие данные '
             'аналитики BIT предоставили РБК. Всего за январь–сентябрь 2026 года в стране зафиксировано 250 '
             '337 случаев — на 7,6% больше, чем за аналогичный период 2025-го. За шесть лет количество '
             'магазинных краж выросло почти в шесть раз: с 58,1 тыс. в 2020 году до 328,4 тыс. в 2025-м. '
             'Меняется и характер краж: растёт число повторных инцидентов…',
  'link': 'https://www.dp.ru/a/2026/12/26/peterburg-i-lenoblast-zanjali',
  'date': '2026-12-26',
  'source': 'Деловой Петербург',
  'source_id': 'dp',
  'rank': 3,
  'person': '',
  'orgs': []},
 {'type': 'launch',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Новгородская область',
  'title': 'На обновлённом мосту через реку Перехода в Старорусском округе открылось движение',
  'summary': 'На обновлённом мосту через реку Перехода в Старорусском округе открылось движение Как сообщил '
             'губернатор Александр Дронов, по этому маршруту ходят рейсовые автобусы и школьный транспорт, '
             'поэтому переправа нужна жителям сразу нескольких населённых пунктов. «Старый мост был '
             'аварийным. На его месте построили новую трёхпролётную арочную переправу длиной почти 32 метра. '
             'Обустроили тротуары, установили ограждения, нанесли разметку. Движение уже запущено, '
             'подрядчику осталось разобрать временный мост. Работы начались в конце 2024 года по нацпроекту '
             '«Инфраструктура для жизни». На реконструкцию направили 161 млн рублей, из них 127 млн — '
             'федеральные средства», - отметил глава региона.',
  'link': 'https://t.me/novgorodinfo/11556',
  'date': '2026-12-26',
  'source': 'Официально 53. Новгородская область (Telegram)',
  'source_id': 'nov_official_tg',
  'rank': 1,
  'person': '',
  'orgs': []},
 {'type': 'launch',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Вологодская область',
  'title': 'В Вологде открыли Некрасовский мост',
  'summary': 'По словам губернатора региона Георгия Филимонова, благодаря ему будет снижена транспортная '
             'нагрузка на центр города, где находится в том числе ансамбль Вологодского кремля',
  'link': 'https://tass.ru/ekonomika/28387957',
  'date': '2026-12-05',
  'source': 'ТАСС',
  'source_id': 'tass',
  'rank': 2,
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
  'date': '2026-12-23',
  'source': 'Правительство Ленинградской области',
  'source_id': 'lo_gov',
  'rank': 1,
  'person': '',
  'orgs': []},
 {'type': 'status',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Ленинградская область',
  'title': 'По итогам 11 месяцев 2026 года Ленинградская область заняла первое место в стране по '
           'оперативности ликвидации коммунальных аварий, сообщил губернатор Александр Дрозденко на итоговой '
           'пресс-конференции.',
  'summary': 'По итогам 11 месяцев 2026 года Ленинградская область заняла первое место в стране по '
             'оперативности ликвидации коммунальных аварий, сообщил губернатор Александр Дрозденко на '
             'итоговой пресс-конференции. Ежегодно регион выделяет около 10 млрд рублей на компенсацию '
             'разницы между тарифами для населения и экономически обоснованной стоимостью коммунальных '
             'услуг. Область контролирует, чтобы предприятия направляли эти средства на поддержание сетей и '
             'оборудования в исправном состоянии. За устранением аварий следит единая диспетчерская служба. '
             '«Никто не застрахован от аварий. Вопрос в том, насколько мы готовы комплексно эти аварии '
             'ликвидировать. Есть понятие нормативного срока устранения аварии. Вот под этот нормативный '
             'срок и сами предприятия, и власти — местные и региональные — должны иметь…',
  'link': 'https://t.me/lenobladminka/32035',
  'date': '2026-12-25',
  'source': 'Ленобласть (Telegram)',
  'source_id': 'lo_tg',
  'rank': 1,
  'person': '',
  'orgs': []},
 {'type': 'status',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Вологодская область',
  'title': 'Вологодская область заняла второе место в России по эффективности реализации национальных '
           'проектов',
  'summary': 'Вологодская область заняла второе место в России по эффективности реализации национальных '
             'проектов По итогам третьего квартала регион занял второе место в стране по уровню достижения '
             'показателей нацпроектов с результатом 99,99%. Об этом сообщил губернатор Георгий Филимонов. В '
             'оперативном рейтинге на 4 декабря Вологодчина занимает третье место с аналогичным показателем. '
             'Регион также входит в…',
  'link': 'https://t.me/vologdaoblast/26878',
  'date': '2026-12-07',
  'source': 'Вологодская область (Telegram)',
  'source_id': 'vol_gov2_tg',
  'rank': 1,
  'person': '',
  'orgs': []}]
SOURCES = [{'id': 'tass', 'name': 'ТАСС', 'region': None, 'type': 'rss', 'rank': 2},
 {'id': 'dp', 'name': 'Деловой Петербург', 'region': 'Санкт-Петербург', 'type': 'site', 'rank': 3},
 {'id': 'lo_gov',
  'name': 'Правительство Ленинградской области',
  'region': 'Ленинградская область',
  'type': 'site',
  'rank': 1},
 {'id': 'lo_tg',
  'name': 'Ленобласть (Telegram)',
  'region': 'Ленинградская область',
  'type': 'telegram',
  'rank': 1},
 {'id': 'nov_official_tg',
  'name': 'Официально 53. Новгородская область (Telegram)',
  'region': 'Новгородская область',
  'type': 'telegram',
  'rank': 1},
 {'id': 'vol_gov2_tg',
  'name': 'Вологодская область (Telegram)',
  'region': 'Вологодская область',
  'type': 'telegram',
  'rank': 1}]

CFG = {"sources": SOURCES, "organizations": {}}
REJECTED = ROWS[:2]
KEPT = ROWS[2:]
SOURCE_BY_ID = {s["id"]: s for s in SOURCES}

class EditorialScope20261227(unittest.TestCase):
    def test_actual_examples_at_shared_gate(self):
        for e,reason in zip(REJECTED,("incident_statistics_not_institutional_status",
                                      "road_crossing_without_regional_scale")):
            with self.subTest(title=e["title"]):
                result=n.editorial_decision(e,SOURCE_BY_ID[e["source_id"]],{})
                self.assertEqual(result[-2:],("relevance_rejected",reason))
        for e in KEPT:
            with self.subTest(title=e["title"]):
                result=n.editorial_decision(e,SOURCE_BY_ID[e["source_id"]],{})
                self.assertEqual(result[-2],"candidate")

    def test_incidence_ranking_not_status(self):
        variants=(
            "Петербург вошёл в тройку регионов по количеству краж в магазинах",
            "Калининградская область заняла первое место по уровню преступности",
            "Карелия в числе лидеров по числу зарегистрированных мошенничеств",
            "Псковская область заняла третье место по частоте ДТП",
            "Коми вошла в рейтинг по числу пожаров",
            "В Вологодской области больше всего магазинных краж",
            "Новгородская область стала второй по кражам",
            "Ленинградская область вошла в число самых криминальных регионов",
        )
        for title in variants:
            with self.subTest(title=title):
                self.assertTrue(n.observational_incident_status(title))
        self.assertTrue(n.observational_incident_status(
            "Псковская область заняла второе место в федеральном рейтинге",
            "Регионы сравнивали по числу зарегистрированных краж."))
        controls=(
            "Вологодская область стала первой в России по эффективности реализации нацпроектов",
            "Ленинградская область заняла первое место по оперативности ликвидации коммунальных аварий",
            "Псковская область заняла первое место по числу раскрытых краж",
            "Полиция Карелии заняла первое место по снижению числа мошенничеств",
            "Псковские полицейские победили во всероссийском конкурсе по раскрытию преступлений",
            "Кольская АЭС признана лучшей атомной станцией России по культуре безопасности",
        )
        for title in controls:
            with self.subTest(title=title):
                self.assertFalse(n.observational_incident_status(title))
        self.assertFalse(n.observational_incident_status(
            "Регион признан победителем всероссийского конкурса",
            "В ходе подготовки исследовали число краж."))

    def test_local_crossing_scope_and_materiality(self):
        for title in (
            "В Псковской области открыли новый мост",
            "В Карелии запустили движение по обновлённой переправе",
            "На новом мосту в Новгородской области открыли движение",
            "В Архангельской области ввели в эксплуатацию новый путепровод",
            "Мост через реку в Коми открыли",
            "В округе Вологодской области построена новая переправа",
            "В Калининградской области открыли новую развязку",
        ):
            with self.subTest(title=title):
                self.assertTrue(n.minor_road_crossing_launch(
                    title,"Работы по нацпроекту. Взамен аварийной переправы. Стоимость проекта — 161 млн рублей."))
        title="В Псковской области открыли новый мост"
        for summary in (
            "",
            "Стоимость проекта — 0,9 млрд рублей.",
            "Стоимость проекта — 999 млн рублей.",
            "На строительство моста выделили 161 млн рублей. На дорожную программу региона выделили 12 млрд рублей.",
            "На федеральной трассе восстановили движение. Работы выполнили по национальному проекту.",
            "Губернатор сообщил, что переправа необходима нескольким деревням и школьным автобусам.",
        ):
            with self.subTest(summary=summary):
                self.assertTrue(n.minor_road_crossing_launch(title,summary))
        for summary in (
            "Стоимость проекта — 1 млрд рублей.",
            "Стоимость строительства моста составила 1 200 млн рублей.",
            "Стоимость проекта — 1,5 млрд рублей.",
            "Новая переправа создаёт межрегиональный транспортный коридор.",
            "Объект обеспечит транспортную связь ТПУ с федеральной трассой.",
            "Будет снижена транспортная нагрузка на центр города.",
        ):
            with self.subTest(summary=summary):
                self.assertFalse(n.minor_road_crossing_launch(title,summary))
        self.assertFalse(n.minor_road_crossing_launch(
            "В Мурманской области запустили новый мостовой кран", "Завод ввёл новую промышленную линию."))
        self.assertFalse(n.minor_road_crossing_launch(
            "В Петербурге открыли завод рядом с мостом", "Новое промышленное производство."))
        self.assertFalse(n.minor_road_crossing_launch(
            "На мосту открыли пункт пропуска через границу", "Новый пункт пропуска."))

    def test_archive_and_live_same_decision(self):
        rebuilt,_=n.reconcile(deepcopy(ROWS),CFG)
        self.assertEqual({e["link"] for e in rebuilt},{e["link"] for e in KEPT})
        with TemporaryDirectory() as td, ExitStack() as st:
            root=Path(td)
            for attr,filename in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                                   "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json",
                                   "RUN_SUMMARY":"summary.json","PAGE_FILE":"news.html",
                                   "TRACE_FILE":"trace.json"}.items():
                st.enter_context(patch.object(n,attr,root/filename))
            st.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,CFG)
            n.save_json(n.EVENTS_FILE,[])
            n.save_json(n.SEEN_FILE,{})
            items={}
            for e in ROWS:
                raw={k:e[k] for k in ("title","summary","date","link")}
                raw["date"]="2026-12-26"
                items.setdefault(e["source_id"],[]).append(raw)
            st.enter_context(patch.object(n,"fetch_source",
                side_effect=lambda src,cache:(items.get(src["id"],[]),"ok")))
            fresh,_=n.run(date(2026,12,27),verbose=False)
            self.assertEqual({e["link"] for e in fresh},{e["link"] for e in KEPT})
            self.assertEqual({e["link"] for e in n.load_json(n.EVENTS_FILE,[])},{e["link"] for e in KEPT})
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],fresh)
            for e in REJECTED:
                self.assertNotIn(e["title"],n.PAGE_FILE.read_text())
            for e in KEPT:
                self.assertIn(e["title"],n.PAGE_FILE.read_text())
            fresh,_=n.run(date(2026,12,28),verbose=False)
            self.assertEqual(fresh,[])
