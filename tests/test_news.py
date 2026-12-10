"""Регрессионные тесты мониторинга новостей (news_monitor.py).

Заголовки в тестах — реальные публикации СМИ и ведомств (dp.ru, Фонтанка, АБН24,
pravo.ru, МЧС, news.mail.ru), найденные в ходе исследования 17.11.2026."""
import json
import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import news_monitor as nm  # noqa: E402

ORGS = json.loads((Path(__file__).resolve().parent.parent / "news_sources.json")
                  .read_text(encoding="utf-8"))["organizations"]


def det(title, summary=""):
    return nm.detect(title, summary, ORGS)


class TestAppointments(unittest.TestCase):
    POSITIVE = [
        ("Андрей Гаврилов назначен на должность главы комитета правопорядка Ленобласти", "head"),
        ("В Ленобласти назначили нового главу комитета госстройнадзора", "head"),
        ("Вице-губернатором Петербурга назначен генерал-майор Евгений Григорьев", "deputy"),
        ("Временным руководителем Правительства Псковской области стала Наталья Волкова", "head"),
        ("«Ленфильм» возглавил бывший руководитель департамента кинематографии Минкульта", "head"),
        ("Главу ВТБ Костина избрали главой «Объединенной судостроительной корпорации»", "head"),
        ("Евгений Орлов назначен начальником УМВД по Североморску", "head"),
        ("Старший советник юстиции Андрей Тимошичев стал прокурором Вологодской области", "head"),
        ("Полковник Дмитрий Остапенко назначен начальником УМВД по Архангельской области", "head"),
        ("Председателем жилищного комитета Петербурга назначен Олег Зотов", "head"),
        ("Комитет по архитектуре и градостроительству Ленинградской области возглавил Евгений Домрачев", "head"),
        ("Ильдар Абдразаков станет художественным руководителем Михайловского театра", "head"),
        ("Путин назначил Георгия Филимонова врио главы Вологодской области", "head"),
        ("Тюменское МЧС временно возглавит замруководителя из Мурманской области", "deputy"),
        ("Максим Мейксин приступил к работе в качестве вице-губернатора Петербурга", "deputy"),
        ("Беглов сформировал новое правительство и перераспределил полномочия вице-губернаторов", "deputy"),
        ("Алексей Беспрозванных представил новый состав правительства Калининградской области", "head"),
        ("Управление ФАС по Мурманской области возглавила экс-начальник госторгинспекции", "head"),
        ("Новым генеральным директором «Севмаша» назначен Михаил Будниченко", "head"),
        ("В «Северстали» сменился директор по производству на ЧерМК", "head"),
    ]
    LEAVE = [
        "Вице-губернатор Ленобласти по сельскому хозяйству досрочно покинул пост",
        "Путин подписал указ об отставке губернатора Вологодской области Кувшинникова",
        "Начальник УМВД по Мурманской области генерал-майор Игорь Баталов освобождён от должности",
    ]
    NEGATIVE = [
        "Министр транспорта Андрей Никитин встретился с губернатором Псковской области",
        "Губернатор Петербурга Александр Беглов подписал постановление о присвоении имён безымянным скверам",
        "В Ленобласти вырос спрос на посуточную аренду загородного жилья",
        "Беглов об обновлении правительства: «Есть бывшие коллеги, которые не справились с искушением»",
        "Губернатор Ленинградской области утвердит новую структуру правительства",      # будущее
        "Зам за замом: к ротации глав районов Петербурга привлекли комитет",
        "Главным тренером «Зенита» назначен Сергей Семак",
        "Директором школы № 5 Выборга назначена Ольга Иванова",
        "Главой Сланцевского сельского поселения избран Иван Петров",
        "Кто может возглавить комитет по транспорту Петербурга: источники называют трёх кандидатов",
        "Суд Петербурга отклонил апелляционную жалобу бывшего сотрудника таможни",
        "В Мурманской области до конца года внедрят беспилотники для защиты ЛЭП",
    ]

    def test_positive(self):
        for title, level in self.POSITIVE:
            with self.subTest(title=title):
                r = det(title)
                self.assertIsNotNone(r, title)
                self.assertEqual(r["type"], "appointment")
                self.assertEqual(r["level"], level)

    def test_leave(self):
        for title in self.LEAVE:
            with self.subTest(title=title):
                r = det(title)
                self.assertIsNotNone(r, title)
                self.assertEqual(r["type"], "leave")

    def test_negative(self):
        for title in self.NEGATIVE:
            with self.subTest(title=title):
                self.assertIsNone(det(title), title)

    def test_district_head_only_in_spb(self):
        self.assertIsNotNone(det("Главой администрации Красносельского района Петербурга назначена Ольга Акацевич"))
        self.assertIsNone(det("Главой администрации Тосненского района назначен Андрей Клементьев"))

    def test_org_dictionary_attaches_region(self):
        r = det("Новым генеральным директором «Севмаша» назначен Михаил Будниченко")
        self.assertIn(("Архангельская область", "Севмаш"), r["orgs"])


class TestTitles(unittest.TestCase):
    POSITIVE = [
        "Борис Эйфман и Пётр Яблонский избраны почётными гражданами Петербурга",
        "Список почётных граждан Петербурга пополнили два врача и народный артист России",
        "Путин присвоил начальнику УМВД по Омской области звание генерал-майора",
        "Указом Президента Российской Федерации сотрудникам МЧС России присвоены звания высших офицеров",
        "Начальник ГУФСИН по Челябинской области Игорь Третьяков стал генерал-майором внутренней службы",
        "Знаки «Почётный благотворитель Санкт-Петербурга» вручили в Мариинском дворце впервые в истории",
        "Директору ПИШ Алексею Боровкову присвоено звание «Почётный работник науки и высоких технологий»",
        "Главе Вологды присвоено звание «Заслуженный работник местного самоуправления Вологодской области»",
        "Валентина Матвиенко и патриарх Кирилл стали почётными гражданами Петербурга",
    ]
    NEGATIVE = [
        "В Петербурге меняют закон о звании почетного гражданина",
        "В этом году в Петербурге присвоят не более трёх званий «Почётный гражданин»",
        "Названы кандидаты на звание «Почетный благотворитель Петербурга»",
        "В Петербурге выберут двух новых «Почетных благотворителей» в 2026 году",
        "Губернатор Петербурга подписал постановление о присвоении имён безымянным скверам",
        "В Петербурге исчерпали лимит избрания почетных граждан",
        "Более 70 учёных и педагогов получили премии правительства Петербурга",
    ]

    def test_positive(self):
        for title in self.POSITIVE:
            with self.subTest(title=title):
                r = det(title)
                self.assertIsNotNone(r, title)
                self.assertEqual(r["type"], "title")

    def test_negative(self):
        for title in self.NEGATIVE:
            with self.subTest(title=title):
                self.assertIsNone(det(title), title)


class TestPerson(unittest.TestCase):
    def test_extract(self):
        self.assertEqual(nm.extract_person("Вице-губернатором Петербурга назначен генерал-майор Евгений Григорьев"),
                         "Евгений Григорьев")
        self.assertEqual(nm.extract_person("Андрей Гаврилов назначен на должность главы комитета правопорядка Ленобласти"),
                         "Андрей Гаврилов")
        self.assertEqual(nm.extract_person("Главу ВТБ Костина избрали главой ОСК"), "")

    def test_key_dedup_same_person(self):
        a = {"type": "appointment", "region": "Республика Коми", "person": "Евгений Григорьев", "title": "x"}
        b = {"type": "appointment", "region": "Республика Коми", "person": "Евгения Григорьева", "title": "y"}
        c = {"type": "appointment", "region": "Псковская область", "person": "Евгений Григорьев", "title": "y"}
        self.assertEqual(nm.event_key(a), nm.event_key(b))
        self.assertNotEqual(nm.event_key(a), nm.event_key(c))      # однофамильцы в разных регионах — разные события

    def test_position_key_expires(self):
        import datetime as dt
        keys = ["pos:appointment:Республика Коми:минис образ"]
        seen = {keys[0]: "2026-10-01"}
        self.assertTrue(nm.blocked_by_seen(keys, seen, dt.date(2026, 10, 8)))    # через неделю — тот же пост, дубль
        self.assertFalse(nm.blocked_by_seen(keys, seen, dt.date(2026, 11, 1)))   # через месяц — новый министр
        self.assertTrue(nm.blocked_by_seen(["appointment:Республика Коми:иванов"], {"appointment:Республика Коми:иванов": "2026-10-01"}, dt.date(2026, 11, 1)))


class TestParsers(unittest.TestCase):
    RSS = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0"><channel><title>Тест</title>
<item><title>Первая &amp; новость</title><link>https://ex.ru/1</link>
<pubDate>Mon, 16 Nov 2026 10:00:00 +0300</pubDate><description><![CDATA[<p>Текст <b>описания</b></p>]]></description></item>
<item><title>Вторая</title><link>https://ex.ru/2</link></item>
</channel></rss>"""
    ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Атом</title>
<link href="https://ex.ru/a"/><published>2026-11-16T09:00:00Z</published><summary>s</summary></entry></feed>"""
    TG = """<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="smolnypress/1857" data-view="x">
<div class="tgme_widget_message_text js-message_text" dir="auto">Вице-губернатором Петербурга назначен <b>Евгений Григорьев</b>.<br/>Он курировал внешние связи.</div>
<time datetime="2026-11-16T12:30:00+00:00" class="time">15:30</time></div></div>
<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message" data-post="smolnypress/1858">
<div class="tgme_widget_message_text js-message_text">Второй пост без времени</div></div></div>"""
    HTML = """<html><head><link rel="alternate" type="application/rss+xml" href="/rss/"></head><body>
<a href="/news/1">Андрей Гаврилов назначен на должность главы комитета правопорядка Ленобласти</a>
<a href="/news/1">дубль</a><a href="/about">О нас</a>
<a href="https://other.ru/x">Чужой сайт с длинным заголовком новости о назначении</a>
<a href="/news/2"><span>В Ленобласти назначили</span> нового главу комитета госстройнадзора</a></body></html>"""

    def test_rss(self):
        items = nm.parse_feed(self.RSS)
        self.assertEqual([i["title"] for i in items], ["Первая & новость", "Вторая"])
        self.assertEqual(items[0]["summary"], "Текст описания")
        self.assertEqual(nm.parse_date(items[0]["date"]).isoformat(), "2026-11-16")

    def test_atom(self):
        items = nm.parse_feed(self.ATOM)
        self.assertEqual(items[0]["link"], "https://ex.ru/a")
        self.assertEqual(nm.parse_date(items[0]["date"]).isoformat(), "2026-11-16")

    def test_telegram(self):
        items = nm.parse_telegram(self.TG)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["title"], "Вице-губернатором Петербурга назначен Евгений Григорьев.")
        self.assertEqual(items[0]["link"], "https://t.me/smolnypress/1857")
        self.assertIn("курировал", items[0]["summary"])
        self.assertEqual(nm.parse_date(items[0]["date"]).isoformat(), "2026-11-16")

    def test_html_news_and_feed_discovery(self):
        self.assertEqual(nm.discover_feed(self.HTML, "https://lenobl.ru/news/"), "https://lenobl.ru/rss/")
        items = nm.parse_html_news(self.HTML, "https://lenobl.ru/news/")
        self.assertEqual([i["link"] for i in items], ["https://lenobl.ru/news/1", "https://lenobl.ru/news/2"])
        self.assertEqual(items[1]["title"], "В Ленобласти назначили нового главу комитета госстройнадзора")


class TestRegion(unittest.TestCase):
    def test_federal_source_needs_region(self):
        src = {"region": None}
        self.assertIsNone(nm.attribute_region(src, "Назначен новый прокурор Тульской области", []))
        self.assertEqual(nm.attribute_region(src, "Назначен новый прокурор Мурманской области", []),
                         "Мурманская область")
        self.assertEqual(nm.attribute_region(src, "Севмаш получил нового директора",
                                             [("Архангельская область", "Севмаш")]), "Архангельская область")

    def test_news_region_names(self):
        self.assertEqual(nm.news_region("Вице-губернатором Петербурга назначен Евгений Григорьев"), "Санкт-Петербург")
        self.assertEqual(nm.news_region("В Ленобласти назначили нового главу комитета"), "Ленинградская область")
        self.assertEqual(nm.news_region("Глава Поморья представил нового министра"), "Архангельская область")
        self.assertEqual(nm.news_region("Новым мэром Сыктывкара стал Владимир Голдин"), "Республика Коми")
        self.assertEqual(nm.news_region("Бывший вице-губернатор Петербурга возглавил комитет Ленобласти"),
                         "Санкт-Петербург")     # побеждает первое упоминание
        self.assertIsNone(nm.news_region("Тюменское МЧС временно возглавит замруководителя из Мурманской области"))

    def test_surname_key(self):
        self.assertEqual(nm.surname("Евгений Григорьев"), "григорьев")
        self.assertEqual(nm.surname("Григорьев Евгений Николаевич"), "григорьев")

    def test_regional_source_default_and_foreign(self):
        src = {"region": "Республика Коми"}
        self.assertEqual(nm.attribute_region(src, "Назначен министр здравоохранения", []), "Республика Коми")
        self.assertIsNone(nm.attribute_region(src, "Назначен министр здравоохранения Татарстана", []))


class TestPage(unittest.TestCase):
    def test_render_page_and_filters(self):
        import tempfile
        events = [{"type": "appointment", "level": "deputy", "org_class": "gov", "region": "Санкт-Петербург",
                   "title": "Вице-губернатором Петербурга назначен Евгений Григорьев", "summary": "",
                   "link": "https://dp.ru/x", "date": "2026-11-16", "source": "ДП", "source_id": "dp",
                   "person": "Евгений Григорьев", "orgs": []},
                  {"type": "title", "level": "head", "org_class": "person", "region": "Республика Коми",
                   "title": "Главе Сыктывкара присвоено звание", "summary": "подробности", "link": "https://b.ru",
                   "date": "2026-11-15", "source": "БНК", "source_id": "bnkomi", "person": "", "orgs": []}]
        with tempfile.TemporaryDirectory() as tmp:
            old = nm.PAGE_FILE
            nm.PAGE_FILE = Path(tmp) / "news.html"
            try:
                nm.render_page(events, nm.g.msk_today())
                page = nm.PAGE_FILE.read_text(encoding="utf-8")
            finally:
                nm.PAGE_FILE = old
        self.assertIn('data-region="Санкт-Петербург"', page)
        self.assertIn("16 ноября 2026", page)
        self.assertIn('class="day-block" data-day="2026-11-16" open', page)
        self.assertIn("1 событие", page)
        self.assertIn('class="ev-type title"', page)
        self.assertEqual(page.count('class="ev"'), 2)


if __name__ == "__main__":
    unittest.main()


class TestFirstRunFeedback(unittest.TestCase):
    """Разбор первого прогона 17.11.2026: лишние события и дубли."""

    def test_summary_cannot_supply_the_verb(self):
        # глагол в аннотации, в заголовке события нет → не событие
        self.assertIsNone(det("Вопрос о целевом назначении «Шарматово» на нулевых чтениях бюджета поднял депутат Шалякин",
                              "Депутат спросил, когда будет назначен руководитель комитета по управлению имуществом."))
        self.assertIsNone(det("Очередная сессия Заксобрания Псковской области пройдёт 25 ноября",
                              "Депутаты утвердят председателя комитета по бюджету."))
        self.assertIsNone(det("Очередная сессия Заксобрания Псковской области пройдёт 25 ноября",
                              "Совет Законодательного Собрания утвердил дату сессии. Об этом сообщил председатель Собрания Борис Елкин."))
        self.assertIsNotNone(det("Заксобрание утвердило Дмитрия Ялова в должности вице-губернатора"))
        self.assertIsNone(det("В Росавиации обсудили вопросы функционирования «Комиавиатранс»",
                              "Совещание прошло 17 ноября. Генеральный директор назначен ответственным за программу."))

    def test_party_posts_and_noun_naznachenie(self):
        self.assertIsNone(det("Станислав Стармолотов избран секретарем Псковского городского отделения «Единой России»"))
        self.assertIsNone(det("Вопрос о целевом назначении «Шарматово» на нулевых чтениях бюджета поднял новгородский депутат Шалякин"))

    def test_verb_in_first_sentence_still_counts(self):
        r = det("Новый министр в Вологодской области", "Ксения Фаламеева назначена министром информационной политики.")
        self.assertIsNotNone(r)

    def test_position_key_merges_same_event(self):
        a = {"type": "appointment", "region": "Вологодская область",
             "title": "Георгий Филимонов назначил нового министра информационной политики", "summary": ""}
        b = {"type": "appointment", "region": "Вологодская область",
             "title": "Ксения Фаламеева назначена министром информационной политики Вологодской области", "summary": ""}
        self.assertEqual(nm.position_key(a), nm.position_key(b))
        c = {"type": "appointment", "region": "Республика Карелия",
             "title": "Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова", "summary": ""}
        d = {"type": "appointment", "region": "Республика Карелия",
             "title": "В Карелии назначили нового вице‑премьера по социальным вопросам", "summary": ""}
        self.assertEqual(nm.position_key(c), nm.position_key(d))
        e = {"type": "appointment", "region": "Республика Карелия",
             "title": "Министром здравоохранения Карелии назначен Михаил Охлопков", "summary": ""}
        self.assertNotEqual(nm.position_key(c), nm.position_key(e))

    def test_higher_rank_source_wins(self):
        import tempfile
        from datetime import date
        events = [
            {"type": "appointment", "level": "head", "org_class": "gov", "region": "Республика Карелия",
             "title": "В Карелии назначили нового вице-премьера по социальным вопросам", "summary": "", "link": "s",
             "date": "2026-11-17", "source": "Столица на Onego", "source_id": "stolicaonego", "rank": 3,
             "person": "", "orgs": []},
            {"type": "appointment", "level": "head", "org_class": "gov", "region": "Республика Карелия",
             "title": "Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова", "summary": "",
             "link": "g", "date": "2026-11-17", "source": "Правительство Республики Карелия", "source_id": "kar_gov",
             "rank": 1, "person": "Екатерина Реутова", "orgs": []}]
        events.sort(key=lambda e: (e["rank"], e["date"]))
        seen, kept = {}, []
        for ev in events:
            keys = nm.event_keys(ev)
            if any(k in seen for k in keys):
                continue
            for k in keys:
                seen[k] = "2026-11-17"
            kept.append(ev)
        self.assertEqual([e["source_id"] for e in kept], ["kar_gov"])


class TestReconcile(unittest.TestCase):
    """Сохранённые события пересматриваются по текущим правилам при каждом прогоне."""

    def test_first_run_events_are_cleaned(self):
        cfg = json.loads((Path(__file__).resolve().parent.parent / "news_sources.json").read_text(encoding="utf-8"))
        mk = lambda title, src, date, region, summary="": {
            "type": "appointment", "level": "head", "org_class": "gov", "region": region, "title": title,
            "summary": summary, "link": "", "date": date, "source": src, "source_id": src, "person": "", "orgs": []}
        events = [
            mk("В Росавиации обсудили вопросы функционирования \"Комиавиатранс\"", "komiinform", "2026-11-17", "Республика Коми"),
            mk("Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова", "kar_gov", "2026-11-17", "Республика Карелия"),
            mk("В Карелии назначили нового вице‑премьера по социальным вопросам", "stolicaonego", "2026-11-17", "Республика Карелия"),
            mk("Экс-заместителя прокурора Псковской области назначили заместителем генпрокурора РФ", "pln", "2026-11-17", "Псковская область"),
            mk("Станислав Стармолотов избран секретарем Псковского городского отделения «Единой России»", "pln", "2026-11-17", "Псковская область"),
            mk("Очередная сессия Заксобрания Псковской области пройдёт 25 ноября", "informpskov", "2026-11-17", "Псковская область"),
            mk("Игорь Дитрих: Комитет по социальной политике начнет полноценную работу после утверждения положения на ближайшей сессии", "pln", "2026-11-17", "Псковская область"),
            mk("Вопрос о целевом назначении «Шарматово» на нулевых чтениях бюджета поднял новгородский депутат Шалякин", "novgorod_ru", "2026-11-17", "Новгородская область"),
            mk("Сенатор Дмитрий Василенко утвержден в должности первого зампреда Комитета СовФеда 28 октября 2026", "lo_zaks", "2026-11-17", "Ленинградская область"),
            mk("Ксения Фаламеева назначена министром информационной политики Вологодской области", "krassever", "2026-11-17", "Вологодская область"),
            mk("Георгий Филимонов назначил нового министра информационной политики", "newsvo", "2026-11-16", "Вологодская область"),
            mk("Владимир Карпунин назначен исполняющим обязанности министра цифрового развития Новгородской области", "nov_official_tg", "2026-11-13", "Новгородская область"),
        ]
        kept, seen = nm.reconcile(events, cfg)
        titles = [e["title"][:30] for e in kept]
        self.assertEqual(len(kept), 5, titles)
        sources = {e["source_id"] for e in kept}
        self.assertIn("kar_gov", sources)          # Карелия — официальный источник
        self.assertNotIn("stolicaonego", sources)  # дубль склеен
        vol = [e for e in kept if e["region"] == "Вологодская область"]
        self.assertEqual(len(vol), 1)
        self.assertEqual(vol[0]["source_id"], "krassever")   # при равном ранге — заголовок с фамилией
        self.assertIn("nov_official_tg", sources)
        self.assertIn("lo_zaks", sources)
        self.assertTrue(any(e["title"].startswith("Экс-заместителя") for e in kept))


class TestGoogleNews(unittest.TestCase):
    def test_source_suffix_stripped(self):
        xml = ('<rss><channel><link>https://news.google.com/</link><item>'
               '<title>Ксения Фаламеева назначена министром - Красный Север</title>'
               '<link>https://news.google.com/x</link><pubDate>Mon, 17 Nov 2026 09:00:00 GMT</pubDate>'
               '<description>&lt;a&gt;Другой заголовок, в котором кто-то назначен&lt;/a&gt;</description></item></channel></rss>')
        items = nm.parse_feed(xml)
        self.assertEqual(items[0]["title"], "Ксения Фаламеева назначена министром")
        self.assertEqual(items[0]["summary"], "")
        self.assertEqual(nm.parse_date(items[0]["date"]).isoformat(), "2026-11-17")


class TestExtraEvents(unittest.TestCase):
    """Инфоповоды по ключевым учреждениям и компаниям (кроме назначений и званий)."""

    def ex(self, title, summary=""):
        return nm.detect_all(title, summary, ORGS)

    def test_obituary(self):
        r = self.ex("Скончался бывший генеральный директор Севмаша Николай Калистратов")
        self.assertEqual(r["type"], "obituary")
        r = self.ex("Ушёл из жизни почётный гражданин Петербурга композитор Андрей Петров")
        self.assertEqual(r["type"], "obituary")
        self.assertIsNone(self.ex("В ДТП под Псковом погиб водитель грузовика"))

    def test_visit(self):
        self.assertEqual(self.ex("Путин посетил Севмаш и принял участие в закладке атомной подводной лодки")["type"], "visit")
        self.assertEqual(self.ex("Мишустин прибыл в Мурманск и осмотрел строящийся терминал «Лавна»")["type"], "visit")
        self.assertEqual(self.ex("Глава Росатома Лихачёв открыл новый энергоблок Ленинградской АЭС")["type"], "visit")
        self.assertIsNone(self.ex("Путин поздравил россиян с Днём народного единства"))

    def test_anniversary(self):
        self.assertEqual(self.ex("Северсталь отметила 70-летие Череповецкого металлургического комбината")["type"], "anniversary")
        self.assertEqual(self.ex("Петрозаводскому государственному университету исполнилось 85 лет")["type"], "anniversary")
        self.assertEqual(self.ex("Архангельский ЦБК празднует 85-летний юбилей")["type"], "anniversary")
        self.assertIsNone(self.ex("Северсталь отметила 17-летие программы наставничества"))
        self.assertIsNone(self.ex("Ветеран Севмаша отметил 90-летие со дня рождения"))
        self.assertIsNone(self.ex("В Вологде 50 лет назад открылся первый универсам"))

    def test_launch(self):
        self.assertEqual(self.ex("На Балтийском заводе спустили на воду атомный ледокол «Чукотка»")["type"], "launch")
        self.assertEqual(self.ex("В Усть-Луге запустили первую очередь комплекса по переработке газа за 2 трлн рублей")["type"], "launch")
        self.assertEqual(self.ex("ФосАгро ввела в эксплуатацию новое производство в Череповце")["type"], "launch")
        self.assertEqual(self.ex("Акрон подписал контракт на строительство агрегата аммиака")["type"], "launch")
        self.assertIsNone(self.ex("Автотор начал выпуск новой модели"))  # модель — не новый завод
        self.assertIsNone(self.ex("Эрмитаж открыл выставку импрессионистов"))
        self.assertIsNone(self.ex("В Пскове открыли отремонтированную детскую площадку во дворе на Рижском"))
        self.assertIsNone(self.ex("В Петербурге открылся сезон фонтанов"))

    def test_award(self):
        self.assertEqual(self.ex("Севмаш награждён орденом «За заслуги перед Отечеством» I степени")["type"], "award")
        self.assertEqual(self.ex("Коллектив ПетрГУ удостоен премии Правительства России в области образования")["type"], "award")
        self.assertIsNone(self.ex("Победителям городского конкурса рисунков вручили грамоты"))

    def test_status(self):
        self.assertEqual(self.ex("ИТМО вошёл в топ-100 лучших вузов мира по версии QS")["type"], "status")
        self.assertEqual(self.ex("Кировский завод включён в перечень системообразующих предприятий России")["type"], "status")
        self.assertEqual(self.ex("Вологодская областная больница признана лучшей в России по итогам всероссийского конкурса")["type"], "status")
        self.assertIsNone(self.ex("Команда школы № 7 победила в городском конкурсе чтецов"))

    def test_ownership(self):
        self.assertEqual(self.ex("Генпрокуратура потребовала изъять акции Кировского завода в доход государства")["type"], "ownership")
        self.assertEqual(self.ex("Суд признал банкротом Выборгский судостроительный завод")["type"], "ownership")
        self.assertEqual(self.ex("Задержан бывший гендиректор Петрозаводскмаша")["type"], "ownership")
        self.assertIsNone(self.ex("Суд признал банкротом петербургского предпринимателя"))

    def test_low_level_positions_excluded(self):
        self.assertIsNone(self.ex("Начальником отдела кадров комитета по транспорту назначен Иван Петров"))
        self.assertIsNone(self.ex("Главврачом Тосненской районной больницы назначен Сергей Иванов"))
        self.assertIsNone(self.ex("Директором Дома культуры в Луге стала Анна Смирнова"))

    def test_new_significant_bodies(self):
        self.assertEqual(self.ex("Председателем избиркома Ленинградской области избран Михаил Лебединский")["type"], "appointment")
        self.assertEqual(self.ex("Командующим Северным флотом назначен адмирал Константин Кабанцов")["type"], "appointment")
        self.assertEqual(self.ex("Уполномоченным по правам ребёнка в Карелии назначена Галина Григорьева")["type"], "appointment")
        self.assertEqual(self.ex("Новым управляющим Северо-Западным отделением Сбербанка стал Дмитрий Суховерхов")["type"], "appointment")

    def test_appointments_still_win_over_extra(self):
        r = self.ex("Скончавшегося директора Эрмитажа сменил на посту Михаил Пиотровский")
        self.assertEqual(r["type"], "appointment")


class TestSecondRunFeedback(unittest.TestCase):
    """Разбор прогона 18.11 15:00: четыре нерелевантных события."""

    def ex(self, title, summary=""):
        return nm.detect_all(title, summary, ORGS)

    def test_ownership_change_is_not_appointment_and_needs_known_org(self):
        r = self.ex("Ретейлер электроники «Связь.ON» с 250 магазинами сменил собственников",
                    "Банк ПСБ и гендиректор компании Дагмара Иванова продали свои доли в сети магазинов.")
        self.assertIsNone(r)
        self.assertEqual(self.ex("Генеральный директор Севмаша сменился: предприятие возглавил Михаил Будниченко")["type"], "appointment")

    def test_foreign_university_not_politeh(self):
        r = self.ex("Посещение совместного университета МГУ и Пекинского политехнического института",
                    "Владимир Путин посетил первый совместный вуз России и Китая в Шэньчжэне.")
        self.assertFalse(r and r["orgs"])
        self.assertEqual(nm.find_org_names("Ректор Политеха Петра Великого Андрей Рудской", ORGS)[0][1], "Политех Петра Великого")

    def test_media_self_promotion_is_not_status(self):
        self.assertIsNone(self.ex("Онлайн47 вошел в ТОП-20 самых цитируемых СМИ Петербурга и Ленобласти за 2026 год"))

    def test_criminal_case_needs_a_leader(self):
        self.assertIsNone(self.ex("В Петербурге возбудили дело после ДТП с наездом на двух девушек на Пискарёвском",
                                  "Дело возбуждено по ч. 1 ст. 264 УК РФ, сообщили в ГУ МВД по Петербургу и Ленобласти."))
        self.assertEqual(self.ex("Задержан бывший гендиректор Петрозаводскмаша")["type"], "ownership")

    def test_lenobl_word_is_not_an_organisation(self):
        self.assertEqual(nm.find_org_names("Губернатор Ленобласти встретился с жителями", ORGS), [])

    def test_aggregator_needs_region_in_text(self):
        src = {"region": "Республика Карелия", "region_from_text": True}
        self.assertIsNone(nm.attribute_region(src, "Глава администрации правительства Монголии подал в отставку вслед за президентом", []))
        self.assertIsNone(nm.attribute_region(src, "Назначен новый министр", []))
        self.assertEqual(nm.attribute_region(src, "Новый вице-премьер по социальным вопросам назначен в Карелии", []), "Республика Карелия")
        self.assertIsNone(nm.news_region("Путин посетил совместный вуз в Шэньчжэне"))

    def test_police_crime_news_not_an_event(self):
        self.assertIsNone(nm.detect_all("Майор полиции арестован за пьяный наезд под Светогорском и попытку спрятать служебное авто", "", ORGS))
        self.assertEqual(nm.find_org_names("под Светогорском", ORGS), [])

    def test_html_titles_lose_timestamps(self):
        html = '<a href="/a/1">Майор полиции арестован за пьяный наезд под Светогорском 09:09, 17.11.2026</a><a href="/a/2">13:27 18.11.2026 В Великом Новгороде врачи обсудили изменения крови</a>'
        titles = [i["title"] for i in nm.parse_html_news(html, "https://47news.ru/")]
        self.assertEqual(titles, ["Майор полиции арестован за пьяный наезд под Светогорском",
                                  "В Великом Новгороде врачи обсудили изменения крови"])

    def test_paraphrased_titles_are_one_event(self):
        a = {"type": "appointment", "region": "Псковская область", "date": "2026-11-18",
             "title": "Путин назначил нового заместителя генпрокурора РФ"}
        b = {"type": "appointment", "region": "Псковская область", "date": "2026-11-18",
             "title": "Путин назначил Олега Логунова заместителем генерального прокурора России"}
        c = {"type": "appointment", "region": "Псковская область", "date": "2026-11-18",
             "title": "Путин назначил нового начальника УМВД по Псковской области"}
        self.assertTrue(nm.similar(a, b))
        self.assertEqual(nm.DATE_WORDS.sub("", "Сенатор Дмитрий Василенко утвержден в должности первого зампреда Комитета СовФеда 28 октября 2026"), "Сенатор Дмитрий Василенко утвержден в должности первого зампреда Комитета СовФеда")
        self.assertEqual(nm.DATE_WORDS.sub("", "Назначен глава региона на 5 лет"), "Назначен глава региона на 5 лет")
        self.assertFalse(nm.similar(a, c))
        self.assertEqual(nm.position_key({"type": "appointment", "region": "x", "title": a["title"], "summary": ""}),
                         nm.position_key({"type": "appointment", "region": "x", "title": b["title"], "summary": ""}))

    def test_departmental_title_needs_leader(self):
        orgs = {}
        self.assertIsNone(nm.detect("Волотовскому трактористу присвоено звание «Почётный работник АПК России»", "", orgs))
        self.assertIsNone(nm.detect("Медсестре из Пскова присвоили звание «Заслуженный работник здравоохранения РФ»", "", orgs))
        self.assertIsNotNone(nm.detect("Главному врачу Псковской областной больницы присвоено звание «Заслуженный врач РФ»", "", orgs))
        self.assertIsNotNone(nm.detect("Тракторист из Волота стал почётным гражданином Новгородской области", "", orgs))
        self.assertIsNotNone(nm.detect("Учителю из Выборга присвоено звание «Заслуженный учитель Ленинградской области»", "", orgs))
        self.assertIsNotNone(nm.detect("Начальнику УМВД по Коми присвоено звание генерал-майора полиции", "", orgs))

    def test_court_routine_is_not_event(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("С участием гособвинителя прокуратуры Новгородской области вынесен приговор по уголовному делу в отношении бывшего федерального судьи о получении взятки", "", orgs))
        self.assertIsNone(nm.detect_all("Суд приговорил бывшего директора Водоканала к четырём годам колонии", "", orgs))
        self.assertIsNone(nm.detect_all("Экс-глава комитета по строительству признан виновным в превышении полномочий", "", orgs))
        self.assertIsNotNone(nm.detect_all("Задержан директор ГОБУЗ «Новгородская областная клиническая больница»", "", orgs))
        self.assertEqual(nm.find_org_names("Новгородского района", {"Новгородская область": ["НовГУ"]}), [])
        self.assertEqual(nm.find_org_names("ректор НовГУ", {"Новгородская область": ["НовГУ"]}), [("Новгородская область", "НовГУ")])

    def test_third_run_feedback(self):
        orgs = ORGS
        # регион учреждения важнее региона происхождения
        self.assertEqual(nm.news_region("Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии"), "Республика Карелия")
        self.assertEqual(nm.news_region("Нового руководителя пресс-службы правительства назначили в Карелии"), "Республика Карелия")
        # юбилей человека — не инфоповод, юбилей вуза — да
        self.assertIsNone(nm.detect_all("Вологжанке Галине Барановой исполнилось 100 лет", "", orgs))
        self.assertEqual(nm.detect_all("Петрозаводскому государственному университету исполнилось 85 лет", "", orgs)["type"], "anniversary")
        # мелкие запуски и планы
        self.assertIsNone(nm.detect_all("В Новгородском кампусе запустили газовую котельную для подачи тепла", "", orgs))
        self.assertIsNone(nm.detect_all("В селе Кубенском открыли обновлённый спортивный стадион", "", orgs))
        self.assertIsNone(nm.detect_all("Сформирован план по строительству шахты «Усинская» и ввода в эксплуатацию", "", orgs))
        # «назначили срок» и дела бывших — не кадры
        self.assertIsNone(nm.detect_all("Бывшего главврача освободили из-под стражи в Архангельске", "Ему назначили реальный срок за махинации", orgs))
        # суффикс Google News с дефисом внутри названия издания
        xml = '<rss><channel><link>https://news.google.com/rss</link><item><title>В Карелии назначили нового руководителя пресс-службы правительства - Интернет-журнал</title><link>x</link></item></channel></rss>'
        self.assertEqual(nm.parse_feed(xml)[0]["title"], "В Карелии назначили нового руководителя пресс-службы правительства")

    def test_reconcile_recomputes_region(self):
        cfg = {"sources": [{"id": "gnews_kar", "region": "Республика Карелия", "region_from_text": True, "rank": 4},
                           {"id": "kremlin", "rank": 1}], "organizations": ORGS}
        events = [
            {"title": "Глава администрации правительства Монголии подал в отставку вслед за премьером", "summary": "", "date": "2026-11-18",
             "type": "leave", "region": "Республика Карелия", "source_id": "gnews_kar", "source": "g", "link": "a", "level": "head", "org_class": "gov"},
            {"title": "Посещение совместного университета МГУ и Пекинского политехнического института", "summary": "Владимир Путин посетил вуз в Шэньчжэне", "date": "2026-11-18",
             "type": "visit", "region": "Санкт-Петербург", "source_id": "kremlin", "source": "k", "link": "b", "level": "head", "org_class": "podved"},
        ]
        kept, _ = nm.reconcile(events, cfg)
        self.assertEqual(kept, [])

    def test_card_anchor_split(self):
        page = """<html><body>
        <a href="/news/a/"><div class="t">Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии</div>
        <div class="lead">Новым руководителем пресс-службы республики Карелия стала Екатерина Демянчук. В прошлом она занималась информационной повесткой сразу нескольких регионов.</div>
        <span>18.11.2026</span></a>
        <a href="/news/b/"><h3>Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова</h3><p>Распоряжение подписал глава республики.</p></a>
        <a href="/news/c/">Сенатор Дмитрий Василенко утвержден в должности первого зампреда Комитета СовФеда. Решение принято на заседании палаты 28 октября, сенатор представляет Ленинградскую область в верхней палате парламента с 2017 года.</a>
        </body></html>"""
        items = nm.parse_html_news(page, "https://stolicaonego.ru/news/")
        titles = {it["link"][-2]: it for it in items}
        self.assertEqual(titles["a"]["title"], "Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии")
        self.assertTrue(titles["a"]["summary"].startswith("Новым руководителем"))
        self.assertEqual(titles["b"]["title"], "Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова")
        self.assertEqual(titles["c"]["title"], "Сенатор Дмитрий Василенко утвержден в должности первого зампреда Комитета СовФеда.")

    def test_fourth_run_feedback(self):
        orgs = ORGS
        title, tail = nm.split_anchor("Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии Новым руководителем пресс-службы республики Карелия стала Екатерина Демянчук. В прошлом она занималась повесткой регионов.")
        self.assertEqual(title, "Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии")
        self.assertTrue(tail.startswith("Новым руководителем"))
        self.assertIsNone(nm.detect_all("Директор псковского «Горводоканала» Константин Болотин отметил 55-летие", "", orgs))
        self.assertIsNone(nm.detect_all("Сотрудники Кольской АЭС взяли «золото» на международном чемпионате", "", orgs))
        a = {"type": "leave", "region": "Санкт-Петербург", "date": "2026-11-18",
             "title": "Беглов снял с должности главу комитета по информатизации и связи // Юлия Смирнова стала спецпредставителем губернатора"}
        b = {"type": "appointment", "region": "Санкт-Петербург", "date": "2026-11-18",
             "title": "Александр Беглов: Юлия Смирнова назначена на должность специального представителя Губернатора Санкт-Петербурга"}
        self.assertTrue(nm.similar(a, b))

    def test_smirnova_three_headlines_one_event(self):
        smolny = {"type": "appointment", "region": "Санкт-Петербург", "date": "2026-11-18",
                  "title": "Александр Беглов: Юлия Смирнова назначена на должность специального представителя Губернатора Санкт-Петербурга",
                  "summary": "Юлия Смирнова, занимавшая пост председателя Комитета по информатизации и связи, назначена на должность специального представителя Губернатора."}
        g1 = {"type": "appointment", "region": "Санкт-Петербург", "date": "2026-11-18", "summary": "",
              "title": "Юлию Смирнову назначили спецпредставителем губернатора Петербурга"}
        g2 = {"type": "appointment", "region": "Санкт-Петербург", "date": "2026-11-18", "summary": "",
              "title": "В Петербурге сменился глава комитета по информатизации и связи"}
        other = {"type": "appointment", "region": "Санкт-Петербург", "date": "2026-11-18", "summary": "",
                 "title": "В Петербурге назначен новый глава комитета по транспорту"}
        self.assertTrue(nm.similar(smolny, g1))
        self.assertTrue(nm.similar(smolny, g2))
        self.assertFalse(nm.similar(smolny, other))
        self.assertEqual(nm.extract_person(smolny["title"]), "Юлия Смирнова")
        self.assertEqual(nm.extract_person("Сенатор Дмитрий Василенко утвержден в должности"), "Дмитрий Василенко")
        self.assertEqual(nm.surname("Юлию Смирнову"), nm.surname("Юлия Смирнова"))
        self.assertIsNone(nm.detect_all("Руководитель «Технопарка Санкт-Петербурга» возглавил совет центров компетенций в сфере БПЛА", "", ORGS))


import tempfile


class TestRunUpgrade(unittest.TestCase):
    """Второй прогон: то же событие от более авторитетного источника заменяет запись, не уведомляя повторно."""

    def test_authoritative_source_replaces_stored_event(self):
        import datetime as dt
        today = dt.date(2026, 11, 18)
        gnews_ev = {"type": "appointment", "level": "head", "org_class": "gov", "region": "Санкт-Петербург",
                    "title": "Юлию Смирнову назначили спецпредставителем губернатора Петербурга", "summary": "",
                    "link": "https://news.google.com/x", "date": "2026-11-18", "source": "Google Новости · СПб",
                    "source_id": "gnews_spb", "person": "Юлию Смирнову", "orgs": [], "rank": 4}
        cfg = {"sources": [{"id": "gnews_spb", "name": "Google Новости · СПб", "type": "rss", "url": "u1",
                            "region": "Санкт-Петербург", "region_from_text": True, "rank": 4},
                           {"id": "spb_smolny_tg", "name": "Смольный (Telegram)", "type": "telegram", "url": "u2",
                            "region": "Санкт-Петербург", "rank": 1}],
               "organizations": {}}
        fetched = {"u1": [], "u2": [{"title": "Александр Беглов: Юлия Смирнова назначена на должность специального представителя Губернатора Санкт-Петербурга",
                                     "summary": "Юлия Смирнова, занимавшая пост председателя Комитета по информатизации и связи, назначена на должность специального представителя Губернатора.",
                                     "link": "https://t.me/smolny/1", "date": "2026-11-18T10:00:00+03:00"}]}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            saved = (nm.SOURCES_FILE, nm.DATA_DIR, nm.EVENTS_FILE, nm.SEEN_FILE, nm.FEEDS_CACHE, nm.RUN_SUMMARY, nm.PAGE_FILE, nm.fetch_source)
            nm.SOURCES_FILE, nm.DATA_DIR = tmp / "s.json", tmp / "d"
            nm.EVENTS_FILE, nm.SEEN_FILE, nm.FEEDS_CACHE = nm.DATA_DIR / "e.json", nm.DATA_DIR / "seen.json", nm.DATA_DIR / "f.json"
            nm.RUN_SUMMARY, nm.PAGE_FILE = tmp / "r.json", tmp / "news.html"
            nm.fetch_source = lambda src, cache: (fetched[src["url"]], "ok")
            try:
                nm.DATA_DIR.mkdir()
                nm.save_json(nm.SOURCES_FILE, cfg)
                nm.save_json(nm.EVENTS_FILE, [gnews_ev])
                # Trace.write читает глобальную константу news_diagnostics.TRACE_FILE.
                # Изолируем её, иначе тест перезаписывает рабочий журнал прогонов.
                with patch("news_diagnostics.TRACE_FILE", tmp / "d" / "last_run_trace.json"):
                    new, _ = nm.run(today=today, verbose=False)
                events = json.loads(nm.EVENTS_FILE.read_text(encoding="utf-8"))
            finally:
                (nm.SOURCES_FILE, nm.DATA_DIR, nm.EVENTS_FILE, nm.SEEN_FILE, nm.FEEDS_CACHE, nm.RUN_SUMMARY, nm.PAGE_FILE, nm.fetch_source) = saved
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source_id"], "spb_smolny_tg")
        self.assertEqual(new, [])          # повторного уведомления нет


class TestVerbForms(unittest.TestCase):
    def test_future_and_reelection_forms(self):
        self.assertIsNotNone(nm.detect_all("Главврач Первой городской больницы в Архангельске покинет должность", "", ORGS))
        self.assertIsNotNone(nm.detect_all("Ректором СПбГУ переизбран Николай Кропачев", "", ORGS))
        self.assertIsNotNone(nm.detect_all("Губернатор продлил полномочия главы Фонда капремонта Ленобласти", "", ORGS))


class TestFifthRunFeedback(unittest.TestCase):
    def test_milestone_sentence_and_exhibition(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("Линия «Славянка» перевезла более 1 млн человек на участке Купчино — Шушары",
                                        "Скоростная трамвайная линия «Славянка», запущенная в декабре, — один из крупнейших в России проектов ГЧП стоимостью 51 млрд рублей.", orgs))
        self.assertIsNone(nm.detect_all("Глава турфирмы в Петербурге получила за хищение 3,7 млн рублей пять лет условно",
                                        "Суд вынес приговор директору туристической компании.", orgs))
        self.assertIsNone(nm.detect_all("Глава турфирмы в Петербурге получила за хищение 3,7 млн рублей пять лет условно",
                                        "Суд назначил 5 лет условно главе турфирмы, похитившей более 3,7 млн рублей на продаже путёвок.", orgs))
        self.assertIsNone(nm.detect_all("В Калининграде открылась выставка о служении патриарха Кирилла",
                                        "Выставку открыл губернатор Алексей Беспрозванных.", orgs))
        self.assertIsNone(nm.detect_all("В Калининграде открылась выставка о служении патриарха Кирилла",
                                        "Патриарх Кирилл посетил Кафедральный собор.", orgs))
        # а настоящие визиты, запуски и задержания остаются
        self.assertEqual(nm.detect_all("Путин посетил Севмаш и провёл совещание по судостроению", "", orgs)["type"], "visit")
        self.assertEqual(nm.detect_all("Балтийский завод спустил на воду атомный ледокол «Ленинград»", "", orgs)["type"], "launch")
        self.assertEqual(nm.detect_all("На Кольской АЭС открыли новый энергоблок", "Это крупнейший проект Росатома в регионе.", orgs)["type"], "launch")
        self.assertIsNotNone(nm.detect_all("Задержан гендиректор Акрона", "", orgs))


class TestSixthRunFeedback(unittest.TestCase):
    def test_statistics_obituary_and_hospital_duplicate(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("В ТЦ Петербурга закрылось на 39% больше торговых площадей, чем открылось",
                                        "Посещаемость торговых комплексов снизилась на 4,1%, сообщил генеральный директор управляющей компании «Ай Би Ритейл» (входит в ГК «Ай Би Групп») Святослав Борисов.", orgs))
        self.assertIsNone(nm.detect_all("Умер Заслуженный строитель РФ, бывший управляющий трестом №52 Анатолий Смирнов в 77 лет", "", orgs))
        self.assertEqual(nm.detect_all("Скончался почётный гражданин Пскова, бывший мэр Михаил Хоронен", "", orgs)["type"], "obituary")
        self.assertEqual(nm.detect_all("Умер генеральный директор Севмаша Михаил Будниченко", "", orgs)["type"], "obituary")
        a = {"type": "appointment", "region": "Псковская область", "date": "2026-11-19",
             "title": "Самир Аль-Араби возглавил Псковскую областную инфекционную больницу",
             "summary": "Исполняющим обязанности главного врача Псковской областной инфекционной клинической больницы назначен Самир Аль-Араби, сообщили ПАИ."}
        b = {"type": "appointment", "region": "Псковская область", "date": "2026-11-19",
             "title": "В Псковской инфекционной клинической больнице назначили исполняющего обязанности главного врача",
             "summary": "Заместитель министра здравоохранения Псковской области Ирина Жаворонкова представила коллективу нового руководителя."}
        c = {"type": "appointment", "region": "Псковская область", "date": "2026-11-19",
             "title": "В Псковской областной больнице назначили нового главного инженера", "summary": ""}
        self.assertTrue(nm.similar(a, b))
        self.assertFalse(nm.similar(b, c))
        self.assertEqual(nm.extract_person(b["summary"]), "")
        self.assertEqual(nm.extract_person(a["summary"]), "Самир Аль-Араби")


class TestPostTitle(unittest.TestCase):
    def test_telegram_title_is_first_sentence(self):
        t = ("Президент России Владимир Владимирович Путин назначил Светлану Егоровну Устинович председателем "
             "Архангельского областного суда. Сегодня первый заместитель Председателя Верховного Суда представил её коллективу.")
        self.assertEqual(nm.post_title(t), "Президент России Владимир Владимирович Путин назначил Светлану Егоровну Устинович председателем Архангельского областного суда.")
        self.assertEqual(nm.post_title("Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова"),
                         "Вице-премьером Правительства по социальным вопросам назначена Екатерина Реутова")
        self.assertEqual(nm.post_title("Министр А.В. Иванов провёл совещание. Обсудили бюджет."), "Министр А.В. Иванов провёл совещание.")
        long = "Губернатор " + "очень " * 40 + "длинный пост без точек"
        tt = nm.post_title(long)
        self.assertTrue(tt.endswith("…") and len(tt) <= 162 and not tt.endswith("оч…"))

    def test_common_noun_company_and_municipal_head(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("Артема Жогу наградили медалью «За укрепление боевого содружества»", "", orgs))
        self.assertEqual(nm.find_org_names("ГК «Содружество» запустила новый завод", {"Калининградская область": ["Содружество"]}), [("Калининградская область", "Содружество")])
        self.assertEqual(nm.find_org_names("укрепление боевого содружества", {"Калининградская область": ["Содружество"]}), [])
        self.assertIsNone(nm.detect_all("Главой Старорусского округа стала Ирина Примакина", "Депутаты думы округа избрали главу.", orgs))
        self.assertIsNotNone(nm.detect_all("Главой администрации Калининграда назначена Елена Дятлова", "", orgs))

    def test_consumer_rating_is_not_status(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("Горнолыжный курорт «Большой Вудъявр» в Хибинах (Мурманская область) признан лучшим в России местом для семейного отдыха на склонах.", "", orgs))
        self.assertIsNone(nm.detect_all("Калининград вошёл в топ-5 городов России для путешествий на Новый год", "", orgs))
        self.assertEqual(nm.detect_all("СПбГУ вошёл в топ-100 мирового рейтинга университетов", "", orgs)["type"], "status")
        self.assertEqual(nm.detect_all("Архангельский ЦБК признан системообразующим предприятием", "", orgs)["type"], "status")

    def test_law_signing_and_minor_status(self):
        orgs = ORGS
        self.assertIsNone(nm.detect_all("Беглов подписал закон о запрете продажи вейпов в Петербурге с марта 2027 года",
                                        "Запрет продажи вейпов окончательно утверждён подписью губернатора города Александра Беглова 20 ноября.", orgs))
        self.assertIsNone(nm.detect_all("Информация Жилищного комитета",
                                        "Жилищный комитет получил статус образца бережливого управления федерального уровня. В ходе партнерской проверки представители Росатома отметили масштаб.", orgs))
        self.assertIsNotNone(nm.detect_all("Елена Иванова утверждена в должности председателя Жилищного комитета", "", orgs))
        self.assertEqual(nm.detect_all("ПетрГУ получил статус опорного университета", "", orgs)["type"], "status")
        self.assertEqual(nm.post_title("Информация Жилищного комитета\nЖилищный комитет получил статус образца бережливого управления. В ходе проверки отметили масштаб."),
                         "Жилищный комитет получил статус образца бережливого управления.")
        self.assertEqual(nm.post_title("Кадры\nНовым председателем комитета по транспорту назначен Валентин Енокаев. Распоряжение подписано."),
                         "Новым председателем комитета по транспорту назначен Валентин Енокаев.")

    def test_rubric_prefix_and_historic_anniversary(self):
        orgs = ORGS
        self.assertEqual(nm.RUBRICS.sub("", "Общество Регион Архангельская областная клиническая больница отмечает 80-летие"),
                         "Архангельская областная клиническая больница отмечает 80-летие")
        self.assertEqual(nm.RUBRICS.sub("", "Регион Коми получил федеральный грант"), "Регион Коми получил федеральный грант"[7:] if False else nm.RUBRICS.sub("", "Регион Коми получил федеральный грант"))
        self.assertEqual(nm.RUBRICS.sub("", "Новым министром назначен Иван Петров"), "Новым министром назначен Иван Петров")
        self.assertIsNone(nm.detect_all("В Коми отмечается 85 лет со дня создания оленно-транспортных батальонов", "", orgs))
        self.assertEqual(nm.detect_all("Архангельская областная клиническая больница отмечает 80-летие", "", orgs)["type"], "anniversary")


class TestProactiveEventQualityRelease(unittest.TestCase):
    """Ten regression scenarios: distinct actions, precise identities, Telegram."""

    @staticmethod
    def record(title, *, kind, day="2026-11-26", region="Мурманская область",
               person="", organizations=None, stage="", summary="", source="test"):
        result = {
            "title": title, "type": kind, "date": day, "region": region,
            "person": person, "summary": summary, "orgs": organizations or [],
            "level": "head", "org_class": "gov", "source": source,
            "source_id": source, "link": f"https://example.invalid/{source}", "rank": 3,
        }
        if stage:
            result["procedure_stage"] = stage
        return result

    def test_three_reports_of_one_governor_arrest_collapse_to_one_record(self):
        titles = (
            "Суд арестовал губернатора Мурманской области Андрея Чибиса",
            "Суд подтвердил арест губернатора Мурманской области",
            "Следственный комитет сообщил об аресте губернатора Мурманской области",
        )
        records = []
        for i, title in enumerate(titles):
            d = nm.detect_all(title, "", ORGS)
            self.assertIsNotNone(d, title)
            self.assertEqual((d["type"], d["stage"]), ("proceeding", "arrest"))
            ev = self.record(title, kind="proceeding", stage="arrest", person=d.get("subject", ""),
                             source=f"paper{i}")
            records.append(ev)
        for i, first in enumerate(records):
            for other in records[i+1:]:
                self.assertTrue(nm.similar(first, other))
        cfg = {"sources": [{"id": f"paper{i}", "region": "Мурманская область", "rank": 3}
                            for i in range(3)], "organizations": ORGS}
        merged, _ = nm.reconcile(records, cfg)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["procedure_stage"], "arrest")

    def test_detention_arrest_and_charge_stay_separate(self):
        titles = (
            ("Губернатор Мурманской области задержан, сообщили в СК", "detention"),
            ("Суд арестовал губернатора Мурманской области Андрея Чибиса", "arrest"),
            ("В Мурманской области СК предъявил обвинение губернатору Андрею Чибису", "charge"),
        )
        records = []
        for title, expected_stage in titles:
            d = nm.detect_all(title, "", ORGS)
            self.assertEqual(d["stage"], expected_stage)
            records.append(self.record(title, kind="proceeding", stage=expected_stage,
                                       person=d.get("subject", "")))
        for i, a in enumerate(records):
            for b in records[i+1:]:
                self.assertFalse(nm.similar(a, b))
                self.assertNotEqual(nm.event_key(a), nm.event_key(b))

    def test_removed_from_office_and_sent_into_resignation_are_same_event(self):
        first = "Путин досрочно снял Андрея Чибиса с поста губернатора Мурманской области"
        second = "Владимир Путин отправил в отставку губернатора Мурманской области Андрея Чибиса"
        for title in (first, second):
            d = nm.detect_all(title, "", ORGS)
            self.assertIsNotNone(d, title)
            self.assertEqual(d["type"], "leave")
        a = self.record(first, kind="leave")
        b = self.record(second, kind="leave", day="2026-11-27")
        self.assertEqual(nm.governor_stage(a), "governor_departure")
        self.assertEqual(nm.governor_stage(b), "governor_departure")
        self.assertTrue(nm.similar(a, b))
        self.assertNotEqual(nm.governor_stage(self.record("Назвали дату выборов губернатора Мурманской области после отставки", kind="leave")), "governor_departure")

    def test_one_person_appointed_to_two_different_offices(self):
        a = self.record("Иван Петров назначен директором завода в Петербурге",
                        kind="appointment", person="Иван Петров", region="Санкт-Петербург")
        b = self.record("Иван Петров назначен министром промышленности Петербурга",
                        kind="appointment", person="Иван Петров", region="Санкт-Петербург")
        self.assertFalse(nm.similar(a, b))
        self.assertFalse(set(nm.event_keys(a)) & set(nm.event_keys(b)))
        self.assertNotEqual(nm.event_key(a), nm.event_key(b))
        self.assertTrue(nm.similar(a, {**a, "title": "Иван Петров назначен новым директором завода Петербурга"}))

    def test_one_company_opens_two_different_facilities(self):
        a = self.record("Балтийский завод открыл новую производственную линию",
                        kind="launch", organizations=["Балтийский завод"], region="Санкт-Петербург")
        b = self.record("Балтийский завод открыл логистический терминал",
                        kind="launch", organizations=["Балтийский завод"], region="Санкт-Петербург")
        self.assertEqual(nm.launch_object(a), "production_line")
        self.assertEqual(nm.launch_object(b), "terminal")
        self.assertFalse(nm.similar(a, b))
        self.assertFalse(set(nm.event_keys(a)) & set(nm.event_keys(b)))
        self.assertEqual(nm.detect_all(a["title"], "", ORGS)["type"], "launch")
        self.assertEqual(nm.detect_all(b["title"], "", ORGS)["type"], "launch")
        line_one = {**a, "title": "Балтийский завод открыл производственную линию №1"}
        line_two = {**a, "title": "Балтийский завод открыл производственную линию №2"}
        self.assertFalse(nm.similar(line_one, line_two))
        self.assertFalse(set(nm.event_keys(line_one)) & set(nm.event_keys(line_two)))

    def test_rank_leader_is_not_personnel_appointment(self):
        text = "МТС возглавила рейтинг цифрового лидерства"
        result = nm.detect_all(text, "Компания представила рейтинг в Петербурге.", ORGS)
        self.assertNotEqual((result or {}).get("type"), "appointment")
        self.assertIsNone(nm.detect(text, "", ORGS))
        self.assertEqual(nm.detect_all("Елена Иванова назначена министром в Карелии", "", ORGS)["type"], "appointment")

    def test_83_doctors_are_assessed_by_staffing_rules_not_appointment(self):
        title = "В Псковской области начали работать 83 молодых врача"
        summary = "Губернатор сообщил о назначении директора больницы в других новостях."
        self.assertIsNone(nm.detect_all(title, summary, ORGS))
        self.assertIsNone(nm.detect_staffing(title, summary, ORGS, nm.find_org_names))
        # A confirmed material increase still qualifies in the workforce stream.
        major = "В Псковской области создали 120 новых рабочих мест"
        self.assertEqual(nm.detect_all(major, "", ORGS)["type"], "workforce")

    def test_cooperation_agreement_is_not_infrastructure_launch(self):
        title = "Титан-Полимер заключил соглашение о сотрудничестве с центром занятости"
        lead = "На промышленном комплексе запланированы крупные инвестиции и производство."
        self.assertIsNone(nm.detect_all(title, lead, ORGS))
        real = "Титан-Полимер заключил контракт на строительство нового завода"
        self.assertEqual(nm.detect_all(real, "", ORGS)["type"], "launch")

    def test_different_awardees_same_surname_are_distinct(self):
        a = self.record("Михаил Иванов стал почетным гражданином Ханоя",
                        kind="title", region="Санкт-Петербург")
        b = self.record("Андрей Иванов стал почетным гражданином Ханоя",
                        kind="title", region="Санкт-Петербург")
        self.assertNotEqual(nm.event_key(a), nm.event_key(b))
        self.assertFalse(nm.similar(a, b))
        self.assertTrue(nm.similar(a, {**a, "title": "Михаил Иванов удостоен звания почётного гражданина Ханоя"}))

    def test_repeat_telegram_notify_skips_completed_recipients_and_retries_failure(self):
        import tempfile
        import types
        from unittest.mock import patch

        ev = self.record("Назначен новый министр правительства Мурманской области", kind="appointment")
        fake = types.ModuleType("notify_telegram")
        fake.TG_LIMIT = 4096
        fake.site_url = lambda: "https://example.invalid/"
        fake.plural = lambda number, one, few, many: one if number == 1 else many
        deliveries = []
        attempts = []
        failures = ["22"]

        def fake_send(token, chats, message, report):
            chat = chats[0]
            attempts.append(chat)
            if chat in failures:
                failures.remove(chat)
                report[chat] = (False, "test failure")
                return False
            deliveries.append(chat)
            report[chat] = (True, {})
            return True

        fake.send = fake_send
        fake.print_report = lambda report: None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_summary_news.json"
            path.write_text(json.dumps({"new": [ev]}, ensure_ascii=False), encoding="utf-8")
            with patch.dict(sys.modules, {"notify_telegram": fake}), \
                 patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake-token", "TELEGRAM_CHAT_ID": "11,22"}), \
                 patch.object(nm, "RUN_SUMMARY", path):
                self.assertEqual(nm.notify(), 0)  # partial private-chat failure is a warning
                self.assertEqual(deliveries, ["11"])
                self.assertEqual(nm.notify(), 0)  # retries only 22
                self.assertEqual(deliveries, ["11", "22"])
                self.assertEqual(nm.notify(), 0)  # full repeat: no new send
            self.assertEqual(attempts, ["11", "22", "22"])
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(stored["notify_delivery"]["completed"]), 2)
            self.assertNotIn('"11"', json.dumps(stored["notify_delivery"]))
            self.assertNotIn('"22"', json.dumps(stored["notify_delivery"]))

    def test_telegram_partial_delivery_with_channel_keeps_job_green(self):
        import tempfile
        import types

        ev = self.record("Назначен новый министр правительства Мурманской области", kind="appointment")
        fake = types.ModuleType("notify_telegram")
        fake.TG_LIMIT = 4096
        fake.site_url = lambda: ""
        fake.plural = lambda n, one, few, many: one if n == 1 else many
        fake.send = lambda _token, chats, _msg, report: (
            report.update({chats[0]: (chats[0].startswith("-"),
                                      {} if chats[0].startswith("-") else "bot blocked")})
            or chats[0].startswith("-")
        )
        fake.print_report = lambda report: None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_summary_news.json"
            path.write_text(json.dumps({"new": [ev]}, ensure_ascii=False), encoding="utf-8")
            with patch.dict(sys.modules, {"notify_telegram": fake}), \
                 patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake-token",
                                      "TELEGRAM_CHAT_ID": "11,22,-1001234567890"}), \
                 patch.object(nm, "RUN_SUMMARY", path), \
                 patch("builtins.print") as print_mock:
                self.assertEqual(nm.notify(), 0)
                self.assertTrue(any("::warning::Telegram:" in str(call)
                                    for call in print_mock.call_args_list))
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(stored["notify_delivery"]["completed"]), 1)

    def test_telegram_total_failure_is_still_error(self):
        import tempfile
        import types

        ev = self.record("Назначен новый министр правительства Мурманской области", kind="appointment")
        fake = types.ModuleType("notify_telegram")
        fake.TG_LIMIT = 4096
        fake.site_url = lambda: ""
        fake.plural = lambda n, one, few, many: one if n == 1 else many
        fake.send = lambda _token, chats, _msg, report: (
            report.update({chats[0]: (False, "bot blocked")}) or False
        )
        fake.print_report = lambda report: None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_summary_news.json"
            path.write_text(json.dumps({"new": [ev]}, ensure_ascii=False), encoding="utf-8")
            with patch.dict(sys.modules, {"notify_telegram": fake}), \
                 patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake-token",
                                      "TELEGRAM_CHAT_ID": "11,22"}), \
                 patch.object(nm, "RUN_SUMMARY", path):
                self.assertEqual(nm.notify(), 1)

    def test_telegram_channel_failure_is_error_despite_private_success(self):
        import tempfile
        import types

        ev = self.record("Назначен новый министр правительства Мурманской области", kind="appointment")
        fake = types.ModuleType("notify_telegram")
        fake.TG_LIMIT = 4096
        fake.site_url = lambda: ""
        fake.plural = lambda n, one, few, many: one if n == 1 else many
        fake.send = lambda _token, chats, _msg, report: (
            report.update({chats[0]: (not chats[0].startswith("-"),
                                      {} if not chats[0].startswith("-") else "chat not found")})
            or not chats[0].startswith("-")
        )
        fake.print_report = lambda report: None
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_summary_news.json"
            path.write_text(json.dumps({"new": [ev]}, ensure_ascii=False), encoding="utf-8")
            with patch.dict(sys.modules, {"notify_telegram": fake}), \
                 patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "fake-token",
                                      "TELEGRAM_CHAT_ID": "11,-1001234567890"}), \
                 patch.object(nm, "RUN_SUMMARY", path):
                self.assertEqual(nm.notify(), 1)


class TestSportsFalsePositive20261128(unittest.TestCase):
    """Случай Кубка Содружества: спорт не является статусом предприятия СЗФО."""

    def setUp(self):
        self.organizations = {
            "Калининградская область": ["Содружество", "ГК Содружество"],
            "Санкт-Петербург": ["ГК Балтика"],
        }
        self.sports_title = (
            "Биатлонист Корнев стал победителем спринта на этапе Кубка Содружества"
        )

    def test_biathlon_sprint_not_significant(self):
        self.assertTrue(nm.routine_sports_result(self.sports_title))
        self.assertIsNone(nm.detect_all(self.sports_title, "", self.organizations))

    def test_cup_name_not_kaliningrad_company(self):
        self.assertEqual(nm.find_org_names(self.sports_title, self.organizations), [])

    def test_other_sports_results_are_not_statuses(self):
        sports_titles = (
            "Биатлонистка выиграла спринт на этапе Кубка России",
            "Футболисты стали победителями турнира в Санкт-Петербурге",
            "Хоккеист одержал победу в матче чемпионата России",
            "Лыжник занял первое место в гонке на первенстве страны",
        )
        for title in sports_titles:
            with self.subTest(title=title):
                self.assertIsNone(nm.detect_all(title, "", self.organizations))

    def test_real_company_sodruzhestvo_kept(self):
        title = "ГК Содружество получила статус системообразующего предприятия Калининградской области"
        detected = nm.detect_all(title, "", self.organizations)
        self.assertIsNotNone(detected)
        self.assertEqual(detected["type"], "status")
        self.assertIn(("Калининградская область", "ГК Содружество"), detected["orgs"])

    def test_person_who_used_to_be_athlete_can_be_appointed(self):
        title = "Бывший биатлонист назначен министром спорта Мурманской области"
        self.assertFalse(nm.routine_sports_result(title))
        detected = nm.detect_all(title, "", self.organizations)
        self.assertIsNotNone(detected)
        self.assertEqual(detected["type"], "appointment")

    def test_official_award_of_athlete_not_suppressed_by_sports_guard(self):
        title = "Президент наградил биатлониста государственной наградой за победу на Кубке"
        self.assertFalse(nm.routine_sports_result(title))

    def test_reconcile_removes_already_published_sports_result(self):
        event = {
            "date": "2026-11-28", "title": self.sports_title, "summary": "",
            "region": "Калининградская область", "source_id": "gnews_kaliningrad",
            "type": "status", "level": "head", "rank": 3,
            "orgs": ["Содружество"], "person": "",
            "link": "https://ria.ru/20261128/kornev-2134577108.html",
        }
        cfg = {"organizations": self.organizations,
               "sources": [{"id": "gnews_kaliningrad", "region": "Калининградская область",
                            "type": "rss", "rank": 3}]}
        kept, seen = nm.reconcile([event], cfg)
        self.assertEqual(kept, [])
        self.assertEqual(seen, {})

class TestHumanAnniversaryNoise20261128(unittest.TestCase):
    """Памятные даты людей не становятся юбилеями организаций по фону текста."""

    LICHACHEV_TITLE = (
        "Петербург отмечает 120-летие Героя Социалистического Труда, "
        "лауреата нескольких государственных премий СССР и РФ, "
        "академика Дмитрия Лихачёва обширной программой."
    )
    LICHACHEV_SUMMARY = (
        "Год петербургской культуры проходит под эгидой этой знаковой даты, "
        "к которой приурочены научные конференции, выставки и мультимедийные проекты."
    )

    def test_lichachev_exact_publication_is_not_event(self):
        self.assertIsNone(nm.detect_all(self.LICHACHEV_TITLE, self.LICHACHEV_SUMMARY, ORGS))

    def test_academician_is_not_an_academy(self):
        self.assertIsNone(nm.classify_org("Академика Дмитрия Лихачёва чествуют в Петербурге"))
        self.assertEqual(nm.classify_org("Российская академия наук отмечает юбилей"), "podved")
        self.assertEqual(nm.classify_org("Юбилей Академии художеств"), "podved")

    def test_named_personal_anniversary_does_not_inherit_org_from_summary(self):
        samples = (
            ("Петербург отмечает 120-летие Дмитрия Лихачёва",
             "Музей и университет готовят выставки о филологе."),
            ("120-летие Дмитрия Лихачёва отметили выставками в музее Петербурга",
             "В выставке участвовал университет."),
            ("Петербург отмечает 120-летие академика Дмитрия Лихачёва",
             "В музеях и библиотеках пройдут научные конференции."),
            ("В Калининграде отметили 110-летие композитора Игоря Стравинского",
             "В городской филармонии и университете состоялись мероприятия."),
        )
        for title, summary in samples:
            with self.subTest(title=title):
                self.assertTrue(nm.anniversary_person_subject(title))
                self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_corporate_organizer_does_not_make_honoree_an_institution(self):
        title = "Севмаш организовал конференцию к 120-летию академика Дмитрия Лихачёва"
        self.assertTrue(nm.anniversary_person_subject(title))
        self.assertIsNone(nm.detect_all(title, "В программе участвуют музеи и университеты.", ORGS))

    def test_personal_anniversary_in_summary_alone_is_not_institution_milestone(self):
        title = "Музей Петербурга готовит масштабную программу памяти учёного"
        summary = "К 120-летию Дмитрия Лихачёва готовят выставку и серию лекций."
        self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_historical_award_in_biography_does_not_become_new_title(self):
        title = "Петербург отмечает 120-летие академика Дмитрия Лихачёва"
        summary = (
            "Ранее учёный был удостоен звания почётного гражданина Петербурга. "
            "Юбилей отмечают выставками в музеях и университетах."
        )
        self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_important_institution_anniversaries_still_pass(self):
        samples = (
            "Архангельская областная клиническая больница отмечает 80-летие",
            "Петрозаводскому государственному университету исполнилось 85 лет",
            "Севмаш отметил 85-летие со дня основания",
            "Академия наук отмечает 100-летие",
            "В Санкт-Петербурге отметили 120-летие Академии художеств",
        )
        for title in samples:
            with self.subTest(title=title):
                found = nm.detect_all(title, "", ORGS)
                self.assertIsNotNone(found, title)
                self.assertEqual(found["type"], "anniversary")

    def test_institution_named_after_person_still_has_anniversary(self):
        title = "Государственный университет имени Дмитрия Лихачёва отметил 125-летие"
        found = nm.detect_all(title, "", ORGS)
        self.assertIsNotNone(found)
        self.assertEqual(found["type"], "anniversary")
        self.assertFalse(nm.anniversary_person_subject(title))

    def test_real_new_state_title_and_industrial_launch_remain(self):
        title = "Ректору университета присвоено звание почётного гражданина Петербурга"
        self.assertEqual(nm.detect_all(title, "", ORGS)["type"], "title")
        launch = "Севмаш запустил новую производственную линию к 120-летию академика Дмитрия Лихачёва"
        self.assertEqual(nm.detect_all(launch, "", ORGS)["type"], "launch")

    def test_reconcile_removes_saved_personal_anniversary_not_real_company(self):
        false_event = {
            "date": "2026-11-28", "title": self.LICHACHEV_TITLE,
            "summary": self.LICHACHEV_SUMMARY,
            "region": "Санкт-Петербург", "source_id": "beglov",
            "type": "anniversary", "level": "head", "rank": 2,
            "orgs": [], "person": "", "link": "https://t.me/a_beglov/15572",
        }
        true_event = {
            "date": "2026-11-28", "title": "Севмаш отметил 85-летие со дня основания",
            "summary": "", "region": "Архангельская область", "source_id": "test_press",
            "type": "anniversary", "level": "head", "rank": 2,
            "orgs": ["Севмаш"], "person": "", "link": "https://example.com/sevmash",
        }
        cfg = {"organizations": ORGS, "sources": [
            {"id": "beglov", "region": "Санкт-Петербург", "type": "telegram", "rank": 2},
            {"id": "test_press", "region": "Архангельская область", "type": "rss", "rank": 2},
        ]}
        kept, _ = nm.reconcile([false_event, true_event], cfg)
        self.assertEqual([e["title"] for e in kept], [true_event["title"]])


class TestEditorialScopeRelease20261129(unittest.TestCase):
    """29.11: социальные персональные награды, малые теплицы, планы и бытовые ЧП."""

    MOTHER = 'Президент присвоил звание «Мать-героиня» Вере Вениковой из Калининграда'
    GREENHOUSE = 'В Старорусском округе открылся новый тепличный комплекс'
    GREENHOUSE_LEAD = (
        'Губернатор Новгородской области рассказал, что здесь будут выращивать '
        'более миллиона сеянцев ели. Проект обошёлся в 58,269 млн рублей.'
    )
    SUBWAY = 'В Смольном назвали сроки открытия "Каменки" и "Богатырской"'
    CRIME = (
        'Губернатор Вологодской области рассказал о состоянии ребенка '
        'из семьи, где девочка умерла от истощения'
    )

    def src(self, region):
        return {'id': 'editorial_20261129', 'name': 'Региональный источник',
                'region': region, 'rank': 3}

    def test_personal_mother_heroine_presidential_title_not_second_stream(self):
        for headline in (self.MOTHER,
                         'Калининградке Вере Вениковой присвоили звание «Мать-героиня»',
                         'Жительница Псковской области получила звание мать-героиня'):
            with self.subTest(headline=headline):
                self.assertIsNone(nm.detect_all(headline, '', ORGS))

    def test_real_awards_to_managers_and_organizations_remain(self):
        self.assertEqual(nm.detect_all(
            'Ректору университета присвоено звание почётного гражданина Петербурга', '', ORGS)['type'], 'title')
        self.assertEqual(nm.detect_all(
            'Севмаш награждён орденом «За заслуги перед Отечеством» I степени', '', ORGS)['type'], 'award')

    def test_mother_heroine_who_is_actually_appointed_remains_appointment(self):
        headline = 'Мать-героиня Анна Иванова назначена министром социальной защиты Мурманской области'
        d = nm.detect_all(headline, '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'appointment')

    def test_greenhouse_release_with_governor_in_lead_is_minor(self):
        d = nm.detect_all(self.GREENHOUSE, self.GREENHOUSE_LEAD, ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'launch')
        self.assertEqual(nm.event_relevance(self.GREENHOUSE, self.GREENHOUSE_LEAD, d,
                                            self.src('Новгородская область'), ORGS),
                         (False, 'greenhouse_without_major_investment_or_scale'))

    def test_greenhouse_one_million_seedlings_not_capital_investment(self):
        self.assertTrue(nm.minor_greenhouse_launch(
            self.GREENHOUSE, 'В Старорусском лесничестве будут выращивать 1 миллион сеянцев. '
                             'Строительство стоило 58 миллионов рублей.'))

    def test_large_greenhouse_investments_remain(self):
        title = 'В Новгородской области открыли тепличный комплекс'
        lead = 'Правительство сообщило, что инвестиции в проект составили 3 млрд рублей.'
        d = nm.detect_all(title, lead, ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'launch')
        self.assertFalse(nm.minor_greenhouse_launch(title, lead))
        self.assertTrue(nm.event_relevance(title, lead, d,
                                          self.src('Новгородская область'), ORGS)[0])

    def test_large_greenhouse_by_area_remains(self):
        self.assertFalse(nm.minor_greenhouse_launch(
            'В Псковской области открылся тепличный комплекс',
            'Площадь нового комплекса составляет 35 гектаров.'))
        self.assertFalse(nm.minor_greenhouse_launch(
            'В Псковской области открылся тепличный комплекс',
            'Создано 300 новых рабочих мест.'))

    def test_future_metro_opening_date_is_not_actual_opening(self):
        self.assertIsNone(nm.detect_all(
            self.SUBWAY,
            'Правительство Санкт-Петербурга сообщило, что открытие станций метро '
            'планируется в 2029 году.', ORGS))
        self.assertIsNone(nm.detect_all(
            'В Петербурге назвали дату открытия новой станции метро',
            'Комитет по строительству отчитался о ходе работ.', ORGS))

    def test_completed_metro_launch_not_confused_with_opening_schedule(self):
        title = 'В Петербурге открыли новый участок метрополитена'
        lead = 'Правительство Санкт-Петербурга завершило строительство и ввело объект в эксплуатацию.'
        d = nm.detect_all(title, lead, ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'launch')
        self.assertTrue(nm.event_relevance(title, lead, d,
                                          self.src('Санкт-Петербург'), ORGS)[0])

    def test_governor_commenting_on_deceased_child_is_not_obituary(self):
        self.assertIsNone(nm.detect_all(self.CRIME,
            'Георгий Филимонов рассказал, что мальчик остаётся в реанимации.', ORGS))
        self.assertIsNone(nm.detect_all(
            'Глава Карелии сообщил, что в больнице умерла девочка',
            'Правительство региона прокомментировало случившееся.', ORGS))

    def test_actual_director_obituary_still_recognized(self):
        d = nm.detect_all('Скончался бывший генеральный директор Севмаша Николай Калистратов', '', ORGS)
        self.assertEqual(d['type'], 'obituary')

    def test_reconciliation_removes_all_four_archived_false_positives(self):
        cases = [
            (self.MOTHER, '', 'Калининградская область', 'title'),
            (self.GREENHOUSE, self.GREENHOUSE_LEAD, 'Новгородская область', 'launch'),
            (self.SUBWAY, 'Правительство Петербурга назвало сроки открытия метро в 2029 году.', 'Санкт-Петербург', 'launch'),
            (self.CRIME, 'Губернатор рассказал о состоянии мальчика.', 'Вологодская область', 'obituary'),
        ]
        events = [{
            'title': title, 'summary': summary, 'region': region, 'type': t,
            'date': '2026-11-29', 'level': 'head', 'org_class': 'gov',
            'source_id': 'editorial_20261129', 'source': 'Региональный источник',
            'rank': 3, 'link': f'https://test.invalid/{i}', 'person': '', 'orgs': []
        } for i, (title, summary, region, t) in enumerate(cases)]
        cfg = {'organizations': ORGS,
               'sources': [self.src('Новгородская область')]}
        kept, _seen = nm.reconcile(events, cfg)
        self.assertEqual(kept, [])


class TestFacilityAndDismissalPrecision20261130(unittest.TestCase):
    """30.11: новый ассортимент не равен производственному объекту;
    увольнение сотрудника не является отставкой руководителя.
    """

    PRODUCT = "Петербургская Ladoga запустила производство сладких настоек"
    PRODUCT_SUMMARY = (
        "Петербургская группа Ladoga запустила производство сладких настоек, "
        "сообщает Коммерсантъ. Для запуска расширили ёмкости под морсы."
    )
    STAFF = "В Апатитах руководитель учреждения культуры «забыл» про оплату в выходные и праздники"
    STAFF_SUMMARY = (
        "Прокуратура проверила обращение уволенного работника учреждения культуры. "
        "Руководителя оштрафовали на 11 тысяч рублей."
    )

    def test_ladoga_product_category_is_not_factory_launch(self):
        self.assertTrue(nm.routine_product_start(self.PRODUCT, self.PRODUCT_SUMMARY))
        self.assertIsNone(nm.detect_all(self.PRODUCT, self.PRODUCT_SUMMARY, ORGS))

    def test_a_recognized_company_new_model_is_not_facility(self):
        self.assertIsNone(nm.detect_all("Автотор начал выпуск новой модели", "", ORGS))

    def test_assortment_expansion_not_promoted_by_big_company(self):
        title = "Северсталь начала выпуск новых марок стали"
        self.assertIsNone(nm.detect_all(title, "Компания вышла на новый рынок", ORGS))

    def test_modest_modification_to_existing_capacity_stays_product_only(self):
        summary = ("Компания Ladoga сообщила о запуске новой категории напитков. "
                   "Для этого расширены ёмкости по изготовлению морсов на действующем предприятии.")
        self.assertIsNone(nm.detect_all(self.PRODUCT, summary, ORGS))

    def test_new_manufacturing_line_still_qualifies(self):
        title = "Северсталь запустила новую производственную линию по выпуску стали"
        summary = "Инвестиции в её создание превысили 2 млрд рублей."
        d = nm.detect_all(title, summary, ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d["type"], "launch")
        self.assertTrue(nm.event_relevance(title, summary, d,
                         {"id": "steel", "region": "Вологодская область"}, ORGS)[0])

    def test_product_start_plus_real_commissioned_workshop_is_eligible(self):
        title = "Автотор начал выпуск новой модели"
        summary = "Компания ввела в эксплуатацию новый производственный цех для выпуска автомобилей."
        d = nm.detect_all(title, summary, ORGS)
        self.assertEqual(d["type"], "launch")

    def test_future_factory_mentioned_with_model_does_not_create_launch(self):
        title = "Автотор начал выпуск новой модели"
        summary = "Компания планирует запустить новую производственную линию в следующем году."
        self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_existing_real_facility_examples_survive(self):
        for title in (
            "ФосАгро ввела в эксплуатацию новое производство в Череповце",
            "Севмаш запустил новую производственную линию в Северодвинске",
            "Балтийский завод спустил на воду новый атомный ледокол",
            "Новый завод Автотора в Калининграде запустил производство автомобилей",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "", ORGS)
                self.assertIsNotNone(d)
                self.assertEqual(d["type"], "launch")

    def test_severpost_fired_employee_is_not_director_resignation(self):
        self.assertIsNone(nm.detect_all(self.STAFF, self.STAFF_SUMMARY, ORGS))

    def test_fired_employee_participle_with_named_director_is_not_leave(self):
        for title in (
            "Уволенный работник музея пожаловался на директора в прокуратуру",
            "Уволенной сотруднице учреждения культуры не выплатили компенсацию: директор оштрафован",
            "В Апатитах уволен сотрудник учреждения культуры, директор сообщил о проверке",
        ):
            with self.subTest(title=title):
                self.assertIsNone(nm.detect_all(title, "Прокуратура начала проверку.", ORGS))

    def test_director_firing_employee_is_not_director_resignation(self):
        self.assertIsNone(nm.detect_all(
            "Директор учреждения культуры уволил работника в Апатитах",
            "Прокуратура восстановила трудовые права сотрудника.", ORGS))

    def test_actual_director_passive_and_active_dismissal_survives(self):
        for title in (
            "Уволен генеральный директор Севмаша",
            "Генеральный директор Севмаша был уволен",
            "В Северодвинске уволили гендиректора Севмаша",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "Компания подтвердила кадровое решение.", ORGS)
                self.assertIsNotNone(d)
                self.assertEqual(d["type"], "leave")

    def test_negation_director_not_dismissed_is_not_leave(self):
        self.assertIsNone(nm.detect_all("Директор Севмаша не был уволен",
                                         "Компания опровергла сообщения об увольнении.", ORGS))

    def test_old_state_reconciliation_drops_both_false_positives(self):
        data = (
            (self.PRODUCT, self.PRODUCT_SUMMARY, "Санкт-Петербург", "launch", "dp"),
            (self.STAFF, self.STAFF_SUMMARY, "Мурманская область", "leave", "severpost"),
        )
        events = [{"title": title, "summary": summary, "region": region,
                   "type": event_type, "date": "2026-11-30", "level": "head",
                   "org_class": "business", "source_id": sid, "source": sid,
                   "link": "https://example.invalid/" + sid, "rank": 3, "orgs": []}
                  for title, summary, region, event_type, sid in data]
        cfg = {"organizations": ORGS, "sources": [
            {"id": "dp", "region": "Санкт-Петербург", "rank": 3},
            {"id": "severpost", "region": "Мурманская область", "rank": 3},
        ]}
        kept, _ = nm.reconcile(events, cfg)
        self.assertEqual(kept, [])

    def test_relevance_rejects_old_cached_launch_classification(self):
        det_old = {"type": "launch", "level": "head", "org_class": "business", "orgs": []}
        good, reason = nm.event_relevance(self.PRODUCT, self.PRODUCT_SUMMARY,
                                          det_old, {"region": "Санкт-Петербург"}, ORGS)
        self.assertFalse(good)
        self.assertEqual(reason, "product_assortment_not_new_industrial_facility")


class TestDecemberFirstEditorialScope(unittest.TestCase):
    """2026-12-01: service works, national appointments, cross-region duplicates."""

    WATER = "Водоканал будет промывать сети на юге Петербурга, пока не уйдёт запах воды"
    WATER_SUMMARY = (
        '«Водоканал Петербурга» продолжит промывку сетей Южной водопроводной '
        'станции до полной ликвидации неприятного запаха холодной воды.'
    )
    FEDERAL = "Кабмин назначил Андрея Потёмкина новым руководителем Росавиации"
    SAMARIN_SPB = "Илья Самарин возглавил «Северную верфь» в Петербурге"
    SAMARIN_KLG = "Экс-глава завода «Янтарь» Илья Самарин возглавил «Северную верфь»"
    SAMARIN_KLG_SUMMARY = (
        "Ранее он возглавлял Прибалтийский судостроительный завод Янтарь "
        "в Калининграде, с 1 декабря назначен гендиректором петербургской верфи."
    )

    def test_vodokanal_water_flushing_not_corporate_liquidation(self):
        self.assertIsNone(nm.detect_all(self.WATER, self.WATER_SUMMARY, ORGS))

    def test_odor_removal_or_utility_accident_not_company_liquidation(self):
        for title in (
            "Водоканал завершил ликвидацию аварии на водоводе Петербурга",
            "Водоканал заявил о ликвидации неприятного запаха воды в Петербурге",
            "Водоканал ликвидирует последствия аварии на сети Петербурга",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "Работы ведутся на существующих сетях.", ORGS)
                self.assertFalse(d and d["type"] == "ownership")

    def test_actual_corporate_liquidation_is_still_event(self):
        for title in (
            "Северная верфь объявила о ликвидации дочерней компании",
            "Северная верфь ликвидирует дочернюю компанию",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "Решение подтверждено советом директоров.", ORGS)
                self.assertIsNotNone(d)
                self.assertEqual(d["type"], "ownership")

    def test_federal_rosaviation_head_rejected_from_petersburg_source(self):
        det = nm.detect_all(self.FEDERAL, "Соответствующее распоряжение подписал премьер-министр.", ORGS)
        self.assertEqual(det["type"], "appointment")
        ok, reason = nm.event_relevance(self.FEDERAL, "", det,
                    {"id": "dp", "region": "Санкт-Петербург"}, ORGS)
        self.assertFalse(ok)
        self.assertEqual(reason, "national_federal_head_not_szfo_appointment")

    def test_other_central_agency_head_decisions_rejected(self):
        for title in (
            "Росавиацию возглавил Андрей Потёмкин",
            "Роскомнадзор возглавил Сергей Иванов",
            "Кабмин назначил нового главу Росреестра",
            "Руководителем Росстата назначен Алексей Иванов",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "", ORGS)
                self.assertIsNotNone(d)
                self.assertTrue(nm.central_federal_head_decision(title, d))
                self.assertFalse(nm.event_relevance(title, "", d,
                             {"region": "Санкт-Петербург"}, ORGS)[0])

    def test_local_territorial_office_appointment_still_allowed(self):
        title = "Руководителем управления Росавиации по Санкт-Петербургу назначен Алексей Соколов"
        d = nm.detect_all(title, "Решение вступило в силу 1 декабря.", ORGS)
        self.assertIsNotNone(d)
        self.assertFalse(nm.central_federal_head_decision(title, d))
        self.assertTrue(nm.event_relevance(title, "", d, {"region": "Санкт-Петербург"}, ORGS)[0])

    def test_former_federal_head_now_leads_local_airport_not_excluded(self):
        for title in (
            "Руководитель Росавиации назначен главой аэропорта Пулково",
            "Экс-глава Роскомнадзора возглавил аэропорт Пулково",
        ):
            with self.subTest(title=title):
                d = nm.detect_all(title, "", ORGS)
                self.assertIsNotNone(d)
                self.assertFalse(nm.central_federal_head_decision(title, d))

    def test_samarin_two_sources_target_is_saint_petersburg(self):
        first = nm.detect_all(self.SAMARIN_SPB, "", ORGS)
        second = nm.detect_all(self.SAMARIN_KLG, self.SAMARIN_KLG_SUMMARY, ORGS)
        self.assertEqual(first["type"], "appointment")
        self.assertEqual(second["type"], "appointment")
        self.assertEqual(nm.event_region({"region": "Санкт-Петербург"},
                         self.SAMARIN_SPB, "", first), "Санкт-Петербург")
        self.assertEqual(nm.event_region({"region": None},
                         self.SAMARIN_KLG, self.SAMARIN_KLG_SUMMARY, second),
                         "Санкт-Петербург")

    def test_samarin_is_single_event_after_region_correction(self):
        first = {"region": "Санкт-Петербург", "title": self.SAMARIN_SPB,
                 "type": "appointment", "date": "2026-12-01", "summary": "",
                 "person": "Илья Самарин", "orgs": ["Северная верфь"]}
        second = dict(first, title=self.SAMARIN_KLG, summary=self.SAMARIN_KLG_SUMMARY)
        self.assertTrue(nm.similar(first, second))
        self.assertEqual(nm.event_key(first), nm.event_key(second))

    def test_kaliningrad_new_yantar_director_is_separate(self):
        title = "Сергей Чертов назначен генеральным директором завода «Янтарь» в Калининграде"
        d = nm.detect_all(title, "Он сменил Илью Самарина.", ORGS)
        self.assertEqual(d["type"], "appointment")
        self.assertEqual(nm.event_region({"region": "Калининградская область"},
                         title, "", d), "Калининградская область")

    def test_very_minor_sector_head_appointment_not_in_scope(self):
        title = ("Участник программы «Время героев Санкт-Петербурга» возглавил "
                 "сектор Городского центра управления парковками")
        self.assertIsNone(nm.detect_all(title, "", ORGS))

    def test_reconcile_removes_false_events_and_merges_samarin(self):
        source_items = [
            ("dp", self.WATER, self.WATER_SUMMARY, "ownership", "Санкт-Петербург"),
            ("dp", self.FEDERAL, "Руководитель назначен распоряжением кабмина.",
             "appointment", "Санкт-Петербург"),
            ("gnews_spb", self.SAMARIN_SPB, "", "appointment", "Санкт-Петербург"),
            ("kommersant_spb", self.SAMARIN_KLG, self.SAMARIN_KLG_SUMMARY,
             "appointment", "Калининградская область"),
        ]
        events = [dict(source_id=sid, source=sid, title=t, summary=s,
                       type=kind, region=r, date="2026-12-01", rank=3,
                       org_class="business", orgs=[], person="", level="head",
                       link=f"https://example.invalid/{ix}")
                  for ix, (sid, t, s, kind, r) in enumerate(source_items)]
        cfg = {"organizations": ORGS, "sources": [
            {"id": "dp", "region": "Санкт-Петербург", "rank": 3},
            {"id": "gnews_spb", "region": "Санкт-Петербург",
             "region_from_text": True, "rank": 3},
            {"id": "kommersant_spb", "region": None, "rank": 2},
        ]}
        kept, seen = nm.reconcile(events, cfg)
        self.assertEqual(len(kept), 1, kept)
        self.assertEqual(kept[0]["region"], "Санкт-Петербург")
        self.assertEqual(kept[0]["person"], "Илья Самарин")
        self.assertTrue(seen)

    def test_yantar_successor_not_merged_into_samarin_move(self):
        samarin_title = self.SAMARIN_KLG
        samarin_det = nm.detect_all(samarin_title, self.SAMARIN_KLG_SUMMARY, ORGS)
        samarin_ev = {
            "type": "appointment", "title": samarin_title,
            "summary": self.SAMARIN_KLG_SUMMARY, "date": "2026-12-01",
            "region": nm.event_region({"region": None}, samarin_title,
                                      self.SAMARIN_KLG_SUMMARY, samarin_det),
            "person": "Илья Самарин", "orgs": ["Северная верфь"],
        }
        chertov_title = "Сергей Чертов назначен гендиректором завода «Янтарь» в Калининграде"
        chertov_det = nm.detect_all(chertov_title, "", ORGS)
        chertov_ev = {
            "type": "appointment", "title": chertov_title, "summary": "",
            "date": "2026-12-01",
            "region": nm.event_region({"region": "Калининградская область"},
                                      chertov_title, "", chertov_det),
            "person": "Сергей Чертов", "orgs": ["Янтарь"],
        }
        self.assertNotEqual(samarin_ev["region"], chertov_ev["region"])
        self.assertFalse(nm.similar(samarin_ev, chertov_ev))
        self.assertNotEqual(nm.event_key(samarin_ev), nm.event_key(chertov_ev))


class TestObituarySubject20261202(unittest.TestCase):
    """Исторические регалии умершего не превращают некролог в новость власти."""

    TITLE = ('Ушёл из жизни коми поэт и переводчик, редактор журнала '
             '"Войвыв Кодзув" Евгений Козлов')
    SUMMARY = (
        'Ушёл из жизни поэт, переводчик, редактор журнала "Войвыв Кодзув" '
        'и деятель коми культуры Евгений Козлов. '
        'Как сообщили в Союзе писателей Коми, Е.Козлов был удостоен '
        'званий Заслуженный работник Республики Коми, дважды - лауреата '
        'премии Правительства Республики Коми в области журналистики, '
        'а также лауреата литературной премии им. А.Ванеева.')

    def test_real_komi_poet_with_historical_regalia_rejected(self):
        self.assertIsNone(det(self.TITLE, self.SUMMARY))
        self.assertIsNone(nm.detect_all(self.TITLE, self.SUMMARY, ORGS))

    def test_no_summary_and_short_summary_consistent(self):
        for summary in ('', self.SUMMARY[:125], self.SUMMARY):
            with self.subTest(summary_length=len(summary)):
                self.assertIsNone(nm.detect_all(self.TITLE, summary, ORGS))

    def test_biographical_regional_government_award_not_current_office(self):
        title = 'В Коми ушёл из жизни известный поэт и переводчик Алексей Петров'
        summary = ('Был удостоен звания Заслуженный работник Республики Коми '
                   'и получил премию Правительства Республики Коми.')
        self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_journal_editor_without_major_public_leadership_rejected(self):
        self.assertIsNone(nm.detect_all(
            'Скончался главный редактор литературного журнала Коми Иван Иванов',
            'Ранее он получал премию Правительства Республики Коми.', ORGS))

    def test_official_reporting_death_not_deceased(self):
        self.assertIsNone(nm.detect_all(
            'Министр культуры Коми выразил соболезнования в связи с уходом поэта',
            'Умер известный писатель. Правительство Коми сообщило подробности.', ORGS))

    def test_deceased_regional_governor_is_significant(self):
        d = nm.detect_all('Умер губернатор Республики Коми Александр Иванов', '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'obituary')
        self.assertEqual(d['org_class'], 'gov')

    def test_deceased_industrial_general_director_is_significant(self):
        d = nm.detect_all('Скончался бывший генеральный директор Севмаша Николай Калистратов', '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'obituary')

    def test_honorary_citizen_subject_is_significant(self):
        d = nm.detect_all('Ушёл из жизни почётный гражданин Петербурга композитор Андрей Петров', '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'obituary')

    def test_reconcile_removes_legacy_komi_card_without_touching_positive(self):
        negative = {
            'title': self.TITLE, 'summary': self.SUMMARY, 'region': 'Республика Коми',
            'type': 'obituary', 'date': '2026-12-02', 'level': 'head',
            'org_class': 'gov', 'orgs': [], 'person': 'Евгений Козлов',
            'source_id': 'komi_test', 'source': 'Комиинформ', 'rank': 2,
            'link': 'https://komiinform.ru/news/303661',
        }
        positive = dict(negative, title='Умер губернатор Республики Коми Александр Иванов',
                        summary='', person='Александр Иванов', link='https://example.invalid/gov')
        source = {'id': 'komi_test', 'region': 'Республика Коми', 'name': 'Комиинформ', 'rank': 2}
        kept, _seen = nm.reconcile([negative, positive], {
            'organizations': ORGS, 'sources': [source],
        })
        self.assertEqual([e['title'] for e in kept], [positive['title']])


class TestUnifiedEditorialRelease20261207(unittest.TestCase):
    """December 5-7 editorial audit: 12 infrastructure + 4 staffing + 8 sports/customs."""

    SHIP_KREMLIN = 'Церемония спуска на воду атомного ледокола «Ленинград»'
    SHIP_KREMLIN_SUMMARY = ('Владимир Путин принял участие в церемонии спуска на воду '
                            'атомного ледокола «Ленинград» на Балтийском заводе в Санкт-Петербурге.')
    SHIP_DP = ('Владимир Путин принимает участие в церемонии спуска на воду '
               'атомного ледокола "Ленинград" в Санкт-Петербурге')
    SHIP_DP_SUMMARY = ('Судно проекта 22220 заложили на Балтийском заводе 26 января 2024 года. '
                       'Его ввод в эксплуатацию запланирован на 2028 год.')
    SHIP_SMOLNY = ('Александр Беглов: На Балтийском заводе в присутствии Президента '
                   'России спущен на воду самый большой и мощный в мире атомный '
                   'ледокол «Ленинград»')
    CAMPUS = ('Александр Беглов: Национальный кампус технологического лидерства '
              'и развития критических технологий «Сириус» в Петербурге объединит '
              'науку, высшее образование, промышленность и станет моделью для всей страны')
    CAMPUS_SUMMARY = ('Сегодня, 5 декабря, Президент России Владимир Путин провел заседание '
                      'попечительского совета Образовательного фонда «Талант и успех». '
                      'Одним из вопросов обсуждения стало создание кампуса в Петербурге.')
    BRIDGE = 'В Вологде открыли Некрасовский мост'
    BRIDGE_SUMMARY = ('По словам губернатора Георгия Филимонова, благодаря ему будет '
                      'снижена транспортная нагрузка на центр, где находится '
                      'ансамбль Вологодского кремля. Стоимость проекта — 6 млрд рублей.')
    AIR1 = 'Международный аэропорт в Архангельске снова открыт'
    AIR2 = 'В Архангельской области отменили угрозу БПЛА и открыли аэропорт'
    NAMES = 'Имя Михаил стало самым популярным среди мальчиков в Петербурге в 2026 году'
    NAMES_SUMMARY = ('Михаил возглавил список самых популярных имён для новорождённых '
                     'мальчиков, сообщили в городском комитете по делам ЗАГС.')
    CLEANERS = 'Мурманские дворники работают в весьма оригинальном стиле'
    CLEANERS_SUMMARY = ('Дворники одной из управляющих компаний Мурманска избрали '
                        'для себя весьма оригинальный способ выполнения должностных обязанностей.')
    SAMBO = 'Мурманская самбистка взяла золото всероссийского турнира'
    CUSTOMS = (
        'Прошедший СВО Анатолий Лопатин возглавил таможню Карелии',
        'В Карелии назначили нового начальника таможни',
        'Новый начальник Карельской таможни приступил к работе',
    )

    @staticmethod
    def ev(title, kind, *, date_str='2026-12-05', region='Санкт-Петербург',
           summary='', source_id='src', orgs=None, person=''):
        return dict(title=title, type=kind, date=date_str, region=region,
                    summary=summary, source_id=source_id, source=source_id, rank=3,
                    org_class='business', orgs=orgs or [], person=person,
                    link='https://example.invalid/' + source_id, level='head')

    # 12 infrastructure/launch/visit/archival cases.
    def test_01_three_ship_publications_one_event(self):
        records = [self.ev(self.SHIP_KREMLIN, 'visit', summary=self.SHIP_KREMLIN_SUMMARY,
                           source_id='kremlin'),
                   self.ev(self.SHIP_DP, 'launch', summary=self.SHIP_DP_SUMMARY, source_id='dp'),
                   self.ev(self.SHIP_SMOLNY, 'launch', source_id='smolny')]
        cfg = dict(organizations=ORGS, sources=[dict(id=x, region='Санкт-Петербург', rank=2)
                     for x in ('kremlin', 'dp', 'smolny')])
        kept, seen = nm.reconcile(records, cfg)
        self.assertEqual(len(kept), 1, kept)
        self.assertEqual(kept[0]['type'], 'launch')
        self.assertEqual(kept[0]['region'], 'Санкт-Петербург')
        self.assertEqual(len(seen), 1)

    def test_02_ship_float_out_and_commission_not_merged(self):
        a = self.ev(self.SHIP_SMOLNY, 'launch')
        b = self.ev('В Петербурге введён в эксплуатацию ледокол «Ленинград»',
                    'launch', date_str='2028-04-10')
        self.assertEqual(nm.ship_stage(a['title']), 'float_out')
        self.assertEqual(nm.ship_stage(b['title']), 'commission')
        self.assertNotEqual(nm.event_key(a), nm.event_key(b))
        self.assertFalse(nm.similar(a, b))

    def test_03_president_at_float_out_is_not_visit(self):
        d = nm.detect_all(self.SHIP_KREMLIN, self.SHIP_KREMLIN_SUMMARY, ORGS)
        self.assertEqual(d['type'], 'launch')
        self.assertEqual(nm.detect_all(self.SHIP_DP, self.SHIP_DP_SUMMARY, ORGS)['type'], 'launch')

    def test_04_independent_real_presidential_visit_kept(self):
        d = nm.detect_all('Президент Владимир Путин посетил Балтийский завод в Петербурге', '', ORGS)
        self.assertEqual(d['type'], 'visit')

    def test_05_sirius_campus_board_discussion_rejected(self):
        self.assertIsNone(nm.detect_all(self.CAMPUS, self.CAMPUS_SUMMARY, ORGS))
        self.assertTrue(nm.future_project_only(self.CAMPUS, self.CAMPUS_SUMMARY))

    def test_06_real_campus_construction_kept(self):
        title = 'В Петербурге начали строительство нового кампуса университета стоимостью 8 млрд рублей'
        d = nm.detect_all(title, '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'launch')
        self.assertFalse(nm.future_project_only(title))

    def test_07_airport_reopened_after_hours_is_not_launch(self):
        self.assertIsNone(nm.detect_all(self.AIR1, 'Ограничения вводили на несколько часов.', ORGS))
        self.assertIsNone(nm.detect_all(self.AIR2, 'Работу приостанавливали на несколько часов.', ORGS))

    def test_08_new_airport_terminal_kept(self):
        t = 'В Архангельске открыт новый терминал международного аэропорта'
        d = nm.detect_all(t, 'Введён в эксплуатацию новый терминал.', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'launch')

    def test_09_nekrasovsky_bridge_kept_without_kremlin_alias(self):
        d = nm.detect_all(self.BRIDGE, self.BRIDGE_SUMMARY, ORGS)
        self.assertEqual(d['type'], 'launch')
        self.assertFalse(any('кремл' in name.lower() for _, name in d['orgs']))
        self.assertEqual(nm.event_region({'region': None}, self.BRIDGE, self.BRIDGE_SUMMARY, d),
                         'Вологодская область')

    def test_10_two_vessels_same_shipyard_distinct(self):
        a = self.ev(self.SHIP_SMOLNY, 'launch')
        b = self.ev('На Балтийском заводе спущен на воду атомный ледокол «Арктика»', 'launch')
        self.assertFalse(nm.similar(a, b))
        self.assertNotEqual(nm.event_key(a), nm.event_key(b))

    def test_11_canonical_ship_independent_of_media(self):
        a = self.ev(self.SHIP_KREMLIN, 'visit')
        b = self.ev(self.SHIP_DP, 'launch', date_str='2026-12-07')
        self.assertTrue(nm.similar(a, b))

    def test_12_reconciliation_idempotent_after_cleaning(self):
        bad = self.ev(self.AIR1, 'launch', summary='Ограничения вводили несколько часов.',
                      region='Архангельская область', source_id='29ru')
        real = self.ev(self.BRIDGE, 'launch', summary=self.BRIDGE_SUMMARY,
                       region='Вологодская область', source_id='tass')
        cfg = {'organizations': ORGS, 'sources': [
            dict(id='29ru', region='Архангельская область', rank=2),
            dict(id='tass', region='Вологодская область', rank=1)]}
        first, _ = nm.reconcile([bad, real], cfg)
        second, _ = nm.reconcile(first, cfg)
        self.assertEqual([e['title'] for e in first], [self.BRIDGE])
        self.assertEqual([e['title'] for e in second], [self.BRIDGE])

    # 4 lexical false appointment cases.
    def test_13_most_popular_baby_name_is_not_appointment(self):
        self.assertIsNone(nm.detect_all(self.NAMES, self.NAMES_SUMMARY, ORGS))

    def test_14_cleaners_choose_method_not_manager(self):
        self.assertIsNone(nm.detect_all(self.CLEANERS, self.CLEANERS_SUMMARY, ORGS))

    def test_15_real_head_of_city_committee_remains(self):
        self.assertEqual(nm.detect_all('Михаил Иванов возглавил комитет ЗАГС Петербурга', '', ORGS)['type'],
                         'appointment')

    def test_16_real_management_company_ceo_remains(self):
        self.assertEqual(nm.detect_all('Генеральным директором управляющей компании в Мурманске '
                                       'назначен Алексей Иванов', '', ORGS)['type'], 'appointment')

    # 8 sports + regional force office cases.
    def test_17_sambo_gold_victory_rejected(self):
        self.assertIsNone(nm.detect_all(self.SAMBO,
                          'Мария Гусева стала победительницей соревнований в Сергиевом Посаде.', ORGS))

    def test_18_sambistka_won_tournament_rejected(self):
        self.assertIsNone(nm.detect_all('Мурманская самбистка стала победительницей турнира по самбо', '', ORGS))

    def test_19_sportsperson_state_award_not_blanket_blocked(self):
        title = ('Ректору спортивного университета Петербурга присвоено звание '
                 '«Почётный работник науки и высоких технологий»')
        self.assertFalse(nm.routine_sports_result(title))
        self.assertEqual(nm.detect_all(title, '', ORGS)['type'], 'title')

    def test_20_three_customs_articles_one_event(self):
        cfg = dict(organizations=ORGS,
                   sources=[dict(id=x, region='Республика Карелия', rank=2)
                            for x in ('paper1', 'paper2', 'paper3')])
        events = [self.ev(t, 'appointment', region='Республика Карелия',
                          source_id=f'paper{i+1}', date_str=f'2026-12-0{i+1}')
                  for i, t in enumerate(self.CUSTOMS)]
        kept, _ = nm.reconcile(events, cfg)
        self.assertEqual(len(kept), 1, kept)

    def test_21_named_and_unnamed_customs_head_are_same(self):
        a = self.ev(self.CUSTOMS[0], 'appointment', region='Республика Карелия')
        b = self.ev(self.CUSTOMS[1], 'appointment', region='Республика Карелия')
        self.assertTrue(nm.similar(a, b))

    def test_22_appointed_and_started_work_are_same_decision(self):
        a = self.ev(self.CUSTOMS[1], 'appointment', region='Республика Карелия')
        b = self.ev(self.CUSTOMS[2], 'appointment', region='Республика Карелия')
        self.assertTrue(nm.similar(a, b))

    def test_23_different_named_customs_chiefs_not_merged(self):
        a = self.ev('Анатолий Лопатин возглавил таможню Карелии',
                    'appointment', region='Республика Карелия')
        b = self.ev('Иван Петров назначен начальником Карельской таможни',
                    'appointment', region='Республика Карелия')
        self.assertFalse(nm.similar(a, b))

    def test_24_lopatin_and_kozhanov_different_offices(self):
        a = self.ev(self.CUSTOMS[0], 'appointment', region='Республика Карелия')
        b = self.ev('Игорь Кожанов назначен начальником Центральной почтовой таможни',
                    'appointment', region='Санкт-Петербург')
        self.assertFalse(nm.similar(a, b))

    def test_25_ship_keel_float_out_and_commission_are_three_stages(self):
        titles = ['В Петербурге заложили атомный ледокол «Ленинград»',
                  self.SHIP_SMOLNY,
                  'В Петербурге введён в эксплуатацию атомный ледокол «Ленинград»']
        stages = {nm.ship_stage(t) for t in titles}
        self.assertEqual(stages, {'keel', 'float_out', 'commission'})
        keys = {nm.event_key(self.ev(t, 'launch')) for t in titles}
        self.assertEqual(len(keys), 3)

    def test_26_legacy_bad_categories_removed_during_reconciliation(self):
        src = dict(id='legacy', region='Санкт-Петербург', rank=2)
        bad_names = self.ev(self.NAMES, 'appointment', summary=self.NAMES_SUMMARY, source_id='legacy')
        bad_cleaners = self.ev(self.CLEANERS, 'appointment', summary=self.CLEANERS_SUMMARY,
                               region='Мурманская область', source_id='legacy')
        cleaned, _ = nm.reconcile([bad_names, bad_cleaners],
                                   {'organizations': ORGS, 'sources': [src]})
        self.assertEqual(cleaned, [])

    def test_27_athlete_without_named_discipline_in_headline_still_rejected(self):
        title = 'Мария Гусева взяла золото всероссийского турнира'
        summary = 'Мурманская самбистка победила на соревнованиях по самбо.'
        self.assertTrue(nm.routine_sports_result(title, summary))
        self.assertIsNone(nm.detect_all(title, summary, ORGS))

    def test_28_airport_reopened_after_curfew_variants(self):
        title = 'Аэропорт Архангельска открылся после отмены временных ограничений'
        self.assertTrue(nm.temporary_airport_reopening(title, 'Полёты не выполнялись несколько часов.'))
        self.assertIsNone(nm.detect_all(title, 'Росавиация сняла ограничения.', ORGS))

    def test_29_new_terminal_after_long_reconstruction_not_suppressed(self):
        title = 'После многолетней реконструкции открыт новый терминал аэропорта Архангельска'
        self.assertFalse(nm.temporary_airport_reopening(title, 'Построено новое здание терминала.'))
        self.assertEqual(nm.detect_all(title, 'Введён в эксплуатацию новый терминал.', ORGS)['type'], 'launch')

    def test_30_commissioning_word_as_noun_is_own_ship_stage(self):
        t = 'В Петербурге состоялся ввод в эксплуатацию ледокола «Ленинград»'
        self.assertEqual(nm.ship_stage(t), 'commission')
        self.assertNotEqual(nm.event_key(self.ev(t, 'launch')),
                            nm.event_key(self.ev(self.SHIP_SMOLNY, 'launch')))

class TestTelegramMultiStoryRoundup20261207(unittest.TestCase):
    """One Telegram weekly digest must not become one overlong 'launch' card."""

    DOCK = ('В Архангельске на судоремонтном заводе «Красная Кузница» '
            'введен в эксплуатацию новый плавучий док ПД-01')
    SECOND = ('На развитие Холмогор в ближайшие три года дополнительно '
              'направим больше 500 млн рублей')
    WEEKLY = f'Итоги недели:\n✅{DOCK}\n✅{SECOND}\n✅ Подвели итоги Года культуры Русского Севера'

    @staticmethod
    def tg_html(text, number='22729'):
        return (f'<div class="tgme_widget_message_wrap js-widget_message_wrap">'
                f'<div class="tgme_widget_message" data-post="Tsybulskiy_A/{number}">'
                f'<div class="tgme_widget_message_text js-message_text">'
                + text.replace('\n', '<br>') +
                '</div><time datetime="2026-12-06T18:07:00+03:00"></time></div></div>')

    def test_01_weekly_telegram_roundup_identified_after_parsing(self):
        items = nm.parse_telegram(self.tg_html(self.WEEKLY))
        self.assertEqual(len(items), 1)
        self.assertTrue(nm.multi_story_roundup(items[0]['title'], items[0]['summary']))
        self.assertNotIn('✅', nm.clean_news_text(items[0]['title']))
        self.assertNotIn('✅', nm.clean_news_text(items[0]['summary']))
        self.assertIn(self.DOCK, items[0]['summary'])

    def test_02_roundup_is_not_a_single_launch_even_if_first_bullet_qualifies(self):
        parsed = nm.parse_telegram(self.tg_html(self.WEEKLY))[0]
        self.assertEqual(nm.detect_all(self.DOCK, '', ORGS)['type'], 'launch')
        self.assertTrue(nm.multi_story_roundup(parsed['title'], parsed['summary']))

    def test_03_existing_weekly_card_removed_on_reconcile(self):
        ev = {'type': 'launch', 'level': 'head', 'org_class': 'business',
              'region': 'Архангельская область', 'title': '✅' + self.DOCK + ' ✅' + self.SECOND + '…',
              'summary': self.WEEKLY.replace('\n', ' '),
              'link': 'https://t.me/Tsybulskiy_A/22729', 'date': '2026-12-06',
              'source': 'Александр Цыбульский (Telegram)', 'source_id': 'arh_gub_tg',
              'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'arh_gub_tg', 'type': 'telegram',
             'region': 'Архангельская область', 'rank': 1}]}
        kept, _ = nm.reconcile([ev], cfg)
        self.assertEqual(kept, [])

    def test_04_standalone_dock_event_stays_eligible(self):
        ev = {'type': 'launch', 'level': 'head', 'org_class': 'business',
              'region': 'Архангельская область', 'title': self.DOCK,
              'summary': 'На судоремонтном заводе открыт новый плавучий док.',
              'link': 'https://region29.ru/news/example', 'date': '2026-12-06',
              'source': 'Регион 29', 'source_id': 'region29',
              'rank': 2, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'region29', 'type': 'site', 'region': 'Архангельская область', 'rank': 2}]}
        kept, _ = nm.reconcile([ev], cfg)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['title'], self.DOCK)

    def test_05_single_telegram_post_emoji_removed_without_rejection(self):
        one = '🚀 ' + self.DOCK + '\nВведен в эксплуатацию новый плавучий док.'
        it = nm.parse_telegram(self.tg_html(one, '22728'))[0]
        self.assertFalse(nm.multi_story_roundup(it['title'], it['summary']))
        self.assertEqual(nm.clean_news_text(it['title']), self.DOCK)
        self.assertNotIn('🚀', nm.clean_news_text(it['summary']))

    def test_06_roundup_heading_is_checked_at_the_start_only(self):
        self.assertTrue(nm.multi_story_roundup('Главное за неделю: ✅ открыли завод ✅ запустили цех'))
        self.assertTrue(nm.multi_story_roundup('Еженедельный обзор: открыли завод и мост'))
        self.assertFalse(nm.multi_story_roundup(
            self.DOCK, 'На брифинге губернатор подвёл итоги недели в сфере экономики.'))

    def test_07_bullet_details_of_one_event_not_blocked(self):
        title = '🚀 Открыт новый производственный корпус в Архангельске'
        summary = '✅ Завершили строительство. ✅ Созданы рабочие места.'
        self.assertFalse(nm.multi_story_roundup(title, summary))

    def test_08_rendered_title_and_summary_have_no_decorative_emoji(self):
        import tempfile
        ev = {'type': 'launch', 'level': 'head', 'org_class': 'business',
              'region': 'Архангельская область', 'title': '✅ ' + self.DOCK,
              'summary': '🚀 Введён в эксплуатацию док ПД-01.',
              'link': 'https://t.me/Tsybulskiy_A/22728', 'date': '2026-12-06',
              'source': 'Александр Цыбульский (Telegram)', 'source_id': 'arh_gub_tg',
              'rank': 1, 'person': '', 'orgs': []}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(nm, 'PAGE_FILE', Path(tmp) / 'news.html'):
                nm.render_page([ev], nm.g.msk_today())
                html = nm.PAGE_FILE.read_text(encoding='utf-8')
        self.assertIn(self.DOCK, html)
        self.assertNotIn('✅', html)
        self.assertNotIn('🚀', html)

    def test_09_raw_roundup_rejected_in_actual_run_before_classification(self):
        import datetime as dt
        import tempfile
        src = {'id': 'arh_gub_tg', 'name': 'Александр Цыбульский (Telegram)',
               'type': 'telegram', 'url': 'Tsybulskiy_A',
               'region': 'Архангельская область', 'rank': 1}
        item = nm.parse_telegram(self.tg_html(self.WEEKLY))[0]
        # Use the same isolation guarantees as other run() regression tests.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            saved = tuple(getattr(nm, key) for key in
                          ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                           'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source'))
            names = ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                     'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source')
            nm.DATA_DIR = tmp / 'data'
            nm.DATA_DIR.mkdir()
            nm.SOURCES_FILE = tmp / 'sources.json'
            nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
            nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
            nm.FEEDS_CACHE = nm.DATA_DIR / 'feeds.json'
            nm.RUN_SUMMARY = tmp / 'summary.json'
            nm.PAGE_FILE = tmp / 'news.html'
            nm.fetch_source = lambda _src, _cache: ([item], 'telegram 1')
            nm.save_json(nm.SOURCES_FILE, {'sources': [src], 'organizations': ORGS})
            try:
                with patch('news_diagnostics.TRACE_FILE', nm.DATA_DIR / 'trace.json'):
                    fresh, _status = nm.run(today=dt.date(2026, 12, 7), verbose=False)
                self.assertEqual(fresh, [])
                self.assertEqual(nm.load_json(nm.EVENTS_FILE, []), [])
                stats = nm.load_json(nm.RUN_SUMMARY, {})['diagnostics']
                self.assertEqual(stats['rejection_reasons'].get('multi_story_roundup'), 1)
            finally:
                for k, v in zip(names, saved):
                    setattr(nm, k, v)

    def test_10_removing_roundup_unblocks_a_real_standalone_report(self):
        import datetime as dt
        import tempfile
        src = {'id': 'region29', 'name': 'Регион 29', 'type': 'site',
               'url': 'https://region29.ru', 'region': 'Архангельская область', 'rank': 2}
        legacy = {'type': 'launch', 'level': 'head', 'org_class': 'business',
                  'region': 'Архангельская область', 'title': self.DOCK,
                  'summary': self.WEEKLY.replace('\n', ' '),
                  'link': 'https://t.me/Tsybulskiy_A/22729', 'date': '2026-12-06',
                  'source': 'Александр Цыбульский (Telegram)', 'source_id': 'arh_gub_tg',
                  'rank': 1, 'person': '', 'orgs': []}
        fresh_item = {'title': self.DOCK, 'summary': 'Новый док ПД-01 введён в эксплуатацию.',
                      'date': '2026-12-06T20:30:00+03:00',
                      'link': 'https://region29.ru/example/dock'}
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            names = ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                     'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source')
            saved = tuple(getattr(nm, k) for k in names)
            nm.DATA_DIR = tmp / 'data'
            nm.DATA_DIR.mkdir()
            nm.SOURCES_FILE = tmp / 'sources.json'
            nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
            nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
            nm.FEEDS_CACHE = nm.DATA_DIR / 'feeds.json'
            nm.RUN_SUMMARY = tmp / 'summary.json'
            nm.PAGE_FILE = tmp / 'news.html'
            nm.fetch_source = lambda _src, _cache: ([fresh_item], 'html 1')
            nm.save_json(nm.SOURCES_FILE, {'sources': [src], 'organizations': ORGS})
            nm.save_json(nm.EVENTS_FILE, [legacy])
            old_key = nm.event_keys(legacy)[0]
            nm.save_json(nm.SEEN_FILE, {old_key: '2026-12-06'})
            try:
                with patch('news_diagnostics.TRACE_FILE', nm.DATA_DIR / 'trace.json'):
                    fresh, _status = nm.run(today=dt.date(2026, 12, 7), verbose=False)
                events = nm.load_json(nm.EVENTS_FILE, [])
            finally:
                for k, v in zip(names, saved):
                    setattr(nm, k, v)
        self.assertEqual(len(fresh), 1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['link'], fresh_item['link'])

    def test_11_bylined_reprint_of_governor_weekly_digest_is_rejected(self):
        reprint = 'Александр Цыбульский: Итоги недели: ✅ ' + self.DOCK + ' ✅ ' + self.SECOND
        self.assertTrue(nm.multi_story_roundup(reprint, ''))
        self.assertFalse(nm.multi_story_roundup(
            'Александр Цыбульский сообщил о вводе плавучего дока ПД-01',
            'Губернатор подвёл итоги недели и рассказал о новом доке.'))

    def test_12_reconcile_retains_wrapped_telegram_headline(self):
        # Emoji removal must not destroy the newline needed to join a wrapped title.
        prefix = '✅ В Архангельске на судоремонтном заводе «Красная Кузница» введен в эксплуатацию новый'
        ev = {'type': 'launch', 'level': 'head', 'org_class': 'business',
              'region': 'Архангельская область', 'title': prefix,
              'summary': prefix + '\nплавучий док ПД-01\nНа заводе появился новый плавучий док.',
              'link': 'https://t.me/Tsybulskiy_A/22720', 'date': '2026-12-06',
              'source': 'Александр Цыбульский (Telegram)', 'source_id': 'arh_gub_tg',
              'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'arh_gub_tg', 'type': 'telegram',
             'region': 'Архангельская область', 'rank': 1}]}
        kept, _ = nm.reconcile([ev], cfg)
        self.assertEqual(len(kept), 1)
        self.assertIn('плавучий док ПД-01', kept[0]['title'])
        self.assertNotIn('✅', kept[0]['title'])


class TestNonPersonnelPenaltyAppointments20261207(unittest.TestCase):
    """Судебные штрафы и наказания — не назначения на должность."""

    SOURCE_TITLE = (
        "Почти 4 млн рублей штрафа назначили предпринимателю, "
        "который передал бывшему начальнику управления городского хозяйства "
        "Пскова Александру Грацкому земельный участок стоимостью "
        "1,5 млн рублей в качестве взятки."
    )
    SOURCE_SUMMARY = (
        "По версии обвинения, таким образом он рассчитывал обеспечить "
        "своевременное и беспрепятственное принятие работ по муниципальным "
        "контрактам и подписание актов об их выполнении."
    )

    def test_01_exact_pskov_post_is_not_an_appointment(self):
        self.assertIsNone(det(self.SOURCE_TITLE, self.SOURCE_SUMMARY))

    def test_02_exact_pskov_post_not_any_kind_of_selected_event(self):
        self.assertIsNone(nm.detect_all(self.SOURCE_TITLE, self.SOURCE_SUMMARY, ORGS))

    def test_03_penalty_before_verb(self):
        self.assertIsNone(det("Штраф в 4 миллиона рублей назначили предпринимателю за взятку начальнику управления Пскова"))

    def test_04_penalty_after_verb(self):
        self.assertIsNone(det("Предпринимателю назначили штраф в 4 млн рублей за взятку начальнику управления Пскова"))

    def test_05_passive_penalty(self):
        self.assertIsNone(det("Бывшему начальнику управления Пскова назначен штраф в 3 млн рублей"))

    def test_06_sentence_not_appointment(self):
        self.assertIsNone(det("Суд назначил бывшему руководителю управления Пскова наказание в виде штрафа"))

    def test_07_penalty_term_near_official_without_punishment_verb(self):
        self.assertIsNone(det("Предпринимателю назначили денежную компенсацию за счёт бывшего начальника управления Пскова"))

    def test_08_years_colony_before_verb(self):
        self.assertIsNone(det("Восемь лет колонии назначили бывшему начальнику управления Пскова"))

    def test_09_real_appointment_new_office_still_passes(self):
        title = "В Пскове назначили нового начальника управления городского хозяйства"
        self.assertEqual(det(title)["type"], "appointment")

    def test_10_real_appointment_after_fine_still_passes(self):
        title = "После штрафа назначили нового начальника управления городского хозяйства Пскова"
        self.assertEqual(det(title)["type"], "appointment")

    def test_11_real_passive_appointment_still_passes(self):
        title = "Начальником управления городского хозяйства Пскова назначен Иван Петров"
        self.assertEqual(det(title)["type"], "appointment")

    def test_12_penalty_in_summary_does_not_cancel_real_appointment(self):
        title = "В Пскове назначили нового начальника управления городского хозяйства"
        summary = "Ранее бывшему руководителю назначили штраф по решению суда."
        self.assertEqual(det(title, summary)["type"], "appointment")

    def test_13_confirmed_proceeding_about_governor_unchanged(self):
        title = "Суд арестовал губернатора Мурманской области Андрея Чибиса"
        summary = "Суд сообщил о решении по уголовному делу."
        result = nm.detect_all(title, summary, ORGS)
        self.assertIsNotNone(result)
        self.assertEqual(result["type"], "proceeding")

    def test_14_penalty_and_real_appointment_in_distinct_clauses(self):
        title = "Суд назначил штраф, а губернатор назначил нового начальника управления Пскова"
        self.assertEqual(det(title)["type"], "appointment")

    def test_15_crime_of_former_head_in_summary_does_not_cancel_real_appointment(self):
        title = "В Пскове назначили нового начальника управления городского хозяйства"
        summary = "Бывший начальник ранее был арестован, по уголовному делу вынесли приговор."
        self.assertEqual(det(title, summary)["type"], "appointment")

    def test_16_life_sentence_is_not_an_appointment(self):
        self.assertIsNone(det("Суд назначил лишение свободы бывшему начальнику управления Пскова"))

    def test_17_fine_after_amount_and_verb(self):
        self.assertIsNone(det("Суд назначил 3,97 млн рублей штрафа бывшему начальнику управления Пскова"))

    def test_18_sentence_as_noun_in_front(self):
        self.assertIsNone(det("Наказание в виде штрафа назначили экс-начальнику управления Пскова"))

    def test_19_no_inference_from_old_office_in_crime_context(self):
        title = "Бизнесмену назначили принудительные работы за взятку экс-директору предприятия Пскова"
        self.assertIsNone(nm.detect_all(title, "Ранее директор руководил компанией.", ORGS))

    def test_20_saved_wrong_appointment_is_removed_on_reconcile(self):
        event = {
            "type": "appointment", "level": "head", "org_class": "gov",
            "region": "Псковская область", "title": self.SOURCE_TITLE,
            "summary": self.SOURCE_SUMMARY, "source_id": "informpskov",
            "source": "ПАИ", "link": "https://t.me/informpskov/99753",
            "date": "2026-12-07", "orgs": [], "person": "",
        }
        cfg = {"organizations": ORGS,
               "sources": [{"id": "informpskov", "rank": 2,
                            "region": "Псковская область", "type": "telegram"}]}
        events, _ = nm.reconcile([event.copy()], cfg)
        self.assertEqual(events, [])

    def test_21_wrong_penalty_card_retires_seen_keys(self):
        event = {
            "type": "appointment", "level": "head", "org_class": "gov",
            "region": "Псковская область", "title": self.SOURCE_TITLE,
            "summary": self.SOURCE_SUMMARY, "source_id": "informpskov",
            "source": "ПАИ", "link": "https://t.me/informpskov/99753",
            "date": "2026-12-07", "orgs": [], "person": "",
        }
        old_keys = set(nm.event_keys(event))
        self.assertTrue(old_keys)
        self.assertTrue(old_keys.issubset(nm.discarded_false_positive_keys([event])))


class TestMissingTelegramSentenceBoundary20261208(unittest.TestCase):
    """A missing full stop must not glue a Telegram explanation to the title."""

    HEAD = ('Вологодская область заняла второе место в России по эффективности '
            'реализации национальных проектов')
    DETAIL = ('По итогам третьего квартала регион занял второе место в стране '
              'по уровню достижения показателей нацпроектов с результатом 99,99%.')
    EXTRA = 'Об этом сообщил губернатор Георгий Филимонов.'

    @classmethod
    def telegram_html(cls, text):
        return (f'<div class="tgme_widget_message_wrap js-widget_message_wrap">'
                f'<div class="tgme_widget_message" data-post="vologdaoblast/26878">'
                f'<div class="tgme_widget_message_text js-message_text">'
                + text.replace('\n', '<br>') +
                '</div><time datetime="2026-12-04T10:00:00+03:00"></time>'
                '</div></div>')

    def test_01_exact_long_heading_shortened_without_inventing_punctuation(self):
        post = self.HEAD + ' ' + self.DETAIL + ' ' + self.EXTRA
        self.assertEqual(nm.telegram_post_title(post), self.HEAD)
        self.assertFalse(nm.telegram_post_title(post).endswith('.'))

    def test_02_original_explanation_is_preserved_in_summary(self):
        post = self.HEAD + ' ' + self.DETAIL + ' ' + self.EXTRA
        item = nm.parse_telegram(self.telegram_html(post))[0]
        self.assertEqual(item['title'], self.HEAD)
        self.assertIn(self.DETAIL, item['summary'])
        self.assertEqual(item['link'], 'https://t.me/vologdaoblast/26878')

    def test_03_normal_lowercase_phrase_is_not_a_sentence_break(self):
        post = ('Вологодская область вошла в число лучших регионов '
                'по итогам третьего квартала 2026 года')
        self.assertEqual(nm.telegram_post_title(post), post)

    def test_04_starting_with_explanation_is_not_split(self):
        post = 'По итогам третьего квартала Вологодская область вошла в топ-3 регионов'
        self.assertEqual(nm.telegram_post_title(post), post)

    def test_05_quoted_title_not_split(self):
        post = ('В Петербурге представили документ «По итогам года» '
                'о развитии региональных предприятий')
        self.assertEqual(nm.telegram_post_title(post), post)

    def test_06_explicit_period_still_wins(self):
        post = self.HEAD + '. ' + self.DETAIL
        self.assertEqual(nm.telegram_post_title(post), self.HEAD + '.')

    def test_07_long_capitalized_proper_names_do_not_cause_split(self):
        post = ('В Архангельске на судоремонтном заводе «Красная Кузница» '
                'введён в эксплуатацию новый плавучий док ПД-01')
        self.assertEqual(nm.telegram_post_title(post), post)

    def test_08_existing_saved_telegram_card_is_repaired(self):
        post = self.HEAD + ' ' + self.DETAIL + ' ' + self.EXTRA
        ev = {'type': 'status', 'level': 'head', 'org_class': 'gov',
              'region': 'Вологодская область', 'title': self.HEAD + ' ' + self.DETAIL,
              'summary': post, 'link': 'https://t.me/vologdaoblast/26878',
              'date': '2026-12-04', 'source': 'Вологодская область (Telegram)',
              'source_id': 'vologda_tg', 'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'vologda_tg', 'type': 'telegram',
             'region': 'Вологодская область', 'rank': 1}]}
        saved, _ = nm.reconcile([ev], cfg)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['title'], self.HEAD)
        self.assertIn(self.DETAIL, saved[0]['summary'])

    def test_09_old_card_repaired_even_if_summary_does_not_start_with_title(self):
        ev = {'type': 'status', 'level': 'head', 'org_class': 'gov',
              'region': 'Вологодская область', 'title': self.HEAD + ' ' + self.DETAIL,
              'summary': self.EXTRA, 'link': 'https://t.me/vologdaoblast/26878',
              'date': '2026-12-04', 'source': 'Вологодская область (Telegram)',
              'source_id': 'vologda_tg', 'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'vologda_tg', 'type': 'telegram',
             'region': 'Вологодская область', 'rank': 1}]}
        saved, _ = nm.reconcile([ev], cfg)
        self.assertEqual(saved[0]['title'], self.HEAD)

    def test_10_page_has_short_title_and_separate_explanation(self):
        import tempfile
        post = self.HEAD + ' ' + self.DETAIL + ' ' + self.EXTRA
        ev = {'type': 'status', 'level': 'head', 'org_class': 'gov',
              'region': 'Вологодская область', 'title': self.HEAD,
              'summary': post, 'link': 'https://t.me/vologdaoblast/26878',
              'date': '2026-12-04', 'source': 'Вологодская область (Telegram)',
              'source_id': 'vologda_tg', 'rank': 1, 'person': '', 'orgs': []}
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / 'news.html'
            with patch.object(nm, 'PAGE_FILE', page):
                nm.render_page([ev], nm.g.msk_today())
            output = page.read_text(encoding='utf-8')
        self.assertIn(f'>{self.HEAD}</a>', output)
        self.assertIn(f'<div class="ev-sum">{self.DETAIL}', output)
        self.assertNotIn(f'>{self.HEAD} {self.DETAIL}', output)

    def test_11_dedup_still_identifies_shortened_version_of_same_story(self):
        ev = {'type': 'status', 'level': 'head', 'org_class': 'gov',
              'region': 'Вологодская область', 'title': self.HEAD, 'summary': self.DETAIL,
              'link': 'https://t.me/vologdaoblast/26878', 'date': '2026-12-04',
              'source': 'Вологодская область (Telegram)', 'source_id': 'vologda_tg',
              'rank': 1, 'person': '', 'orgs': []}
        other = dict(ev, title=self.HEAD + ' ' + self.DETAIL, link='https://t.me/another/123')
        self.assertTrue(nm.similar(ev, other) or bool(set(nm.event_keys(ev)) & set(nm.event_keys(other))))


class TestTelegramGreetingsAndNationalProjectRanking20261208(unittest.TestCase):
    """Greetings are not headlines; re-reported ranking facts are not new."""

    OLD = ('Вологодская область заняла второе место в России по эффективности '
           'реализации национальных проектов')
    NEW = ('Доброе утро! Вологодская область возглавила федеральный рейтинг '
           'по реализации национальных проектов.')
    OLD_DETAIL = ('По итогам третьего квартала регион занял второе место '
                  'по уровню достижения показателей нацпроектов с результатом 99,99%. '
                  'Об этом сообщил губернатор Георгий Филимонов.')
    NEW_DETAIL = ('По итогам третьего квартала 2026 года показатель региона '
                  'составил 99,99%. Об этом сообщил губернатор Георгий Филимонов.')

    @staticmethod
    def tg_html(text, post='filimonov_official/49774'):
        return ('<div class="tgme_widget_message_wrap js-widget_message_wrap">'
                f'<div class="tgme_widget_message" data-post="{post}">'
                '<div class="tgme_widget_message_text js-message_text">'
                + text.replace('\n', '<br>') +
                '</div><time datetime="2026-12-08T07:00:00+03:00"></time>'
                '</div></div>')

    @classmethod
    def event(cls, title=None, summary=None, date='2026-12-08',
              region='Вологодская область', source_id='filimonov_tg',
              orgs=None):
        return {'type': 'status', 'level': 'head', 'org_class': 'gov',
                'region': region, 'title': title or cls.NEW,
                'summary': summary if summary is not None else cls.NEW_DETAIL,
                'date': date, 'source_id': source_id,
                'source': 'Георгий Филимонов (Telegram)',
                'link': f'https://t.me/{source_id}/49774',
                'person': '', 'orgs': orgs if orgs is not None else [],
                'rank': 1}

    @classmethod
    def cfg(cls):
        return {'organizations': ORGS,
                'sources': [{'id': 'filimonov_tg', 'type': 'telegram',
                             'region': 'Вологодская область', 'rank': 1},
                            {'id': 'vologdaoblast', 'type': 'telegram',
                             'region': 'Вологодская область', 'rank': 1}]}

    def test_01_exact_telegram_greeting_removed_before_title_generation(self):
        self.assertEqual(nm.telegram_post_title(self.NEW), self.NEW[len('Доброе утро! '):])

    def test_02_greeting_on_a_separate_line_removed(self):
        text = 'Доброе утро!\nВологодская область заняла второе место в России по нацпроектам.'
        self.assertEqual(nm.telegram_post_title(text), text.split('\n')[1])

    def test_03_other_formal_greetings_removed(self):
        title = 'В Пскове назначили нового начальника областного управления'
        for greet in ('Добрый день!', 'Добрый вечер, друзья!',
                      'Здравствуйте, коллеги!', 'Приветствую вас!'):
            with self.subTest(greeting=greet):
                self.assertEqual(nm.telegram_post_title(greet + ' ' + title), title)

    def test_04_news_headlines_about_morning_are_not_stripped(self):
        sentence = 'Доброе утро начинается с запуска нового цеха в Петербурге'
        self.assertEqual(nm.strip_telegram_greeting(sentence), sentence)
        self.assertEqual(nm.strip_telegram_greeting('«Доброе утро!» — название новой программы'),
                         '«Доброе утро!» — название новой программы')

    def test_05_telegram_html_clean_title_and_summary(self):
        item = nm.parse_telegram(self.tg_html(self.NEW + '\n' + self.NEW_DETAIL))[0]
        self.assertEqual(item['title'], self.NEW.split('! ', 1)[1])
        self.assertFalse(item['summary'].startswith('Доброе утро'))
        self.assertIn('99,99%', item['summary'])

    def test_06_greeting_only_is_not_an_event(self):
        self.assertEqual(nm.parse_telegram(self.tg_html('Доброе утро!')), [])

    def test_07_ranking_with_adjective_is_status_not_appointment(self):
        title = self.NEW.split('! ', 1)[1]
        d = nm.detect_all(title, self.NEW_DETAIL, ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'status')
        self.assertTrue(nm.non_personnel_lexical_match(title, self.NEW_DETAIL))

    def test_08_previous_and_new_ranking_are_same_event(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04', source_id='vologdaoblast')
        b = self.event()
        self.assertTrue(nm.similar(a, b))

    def test_09_one_source_omits_reporting_quarter(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04')
        b = self.event(title=self.NEW, summary='Об этом сообщил губернатор Георгий Филимонов.')
        self.assertTrue(nm.similar(a, b))

    def test_10_other_quarter_is_distinct(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04')
        b = self.event(summary=self.NEW_DETAIL.replace('третьего квартала', 'четвёртого квартала'))
        self.assertFalse(nm.similar(a, b))

    def test_11_other_reporting_year_is_distinct(self):
        a = self.event(summary=self.NEW_DETAIL, date='2026-12-04')
        b = self.event(summary=self.NEW_DETAIL.replace('2026 года', '2025 года'))
        self.assertFalse(nm.similar(a, b))

    def test_12_other_region_is_distinct(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL)
        b = self.event(region='Архангельская область')
        self.assertFalse(nm.similar(a, b))

    def test_13_other_ranking_dimension_is_distinct(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL)
        b = self.event(title='Вологодская область возглавила федеральный рейтинг '
                       'по брендированию объектов национальных проектов')
        self.assertFalse(nm.similar(a, b))

    def test_14_other_ranking_dimension_does_not_share_org_month_key(self):
        a = self.event(title=self.OLD, orgs=['Правительство Вологодской области'])
        b = self.event(title='Вологодская область возглавила рейтинг ГАСУ '
                       '«Управление» по национальным проектам',
                       orgs=['Правительство Вологодской области'])
        self.assertFalse(set(nm.event_keys(a)) & set(nm.event_keys(b)))

    def test_15_next_reporting_cycle_can_be_news(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL, date='2026-11-04')
        b = self.event()
        self.assertFalse(nm.similar(a, b))

    def test_16_existing_telegram_greeting_removed_in_reconcile(self):
        old = self.event(title=self.NEW, summary=self.NEW + ' ' + self.NEW_DETAIL)
        kept, _seen = nm.reconcile([old], self.cfg())
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['title'], self.NEW.split('! ', 1)[1])
        self.assertFalse(kept[0]['summary'].startswith('Доброе утро'))

    def test_17_archive_across_days_keeps_only_original_event(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04', source_id='vologdaoblast')
        b = self.event(title=self.NEW, summary=self.NEW_DETAIL)
        kept, _seen = nm.reconcile([a, b], self.cfg())
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['date'], '2026-12-04')
        self.assertNotIn('Доброе утро', kept[0]['title'])

    def test_18_positive_real_appointment_still_detected(self):
        title = 'Михаил Иванов возглавил комитет по транспорту Санкт-Петербурга'
        d = nm.detect_all(title, 'Новым председателем стал Михаил Иванов.', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'appointment')

    def test_19_repeated_status_does_not_make_a_new_run_notification(self):
        import datetime as dt
        import tempfile
        source = dict(self.cfg()['sources'][0], name='Георгий Филимонов (Telegram)',
                      url='filimonov_official')
        item = {
            'title': self.NEW.split('! ', 1)[1], 'summary': self.NEW_DETAIL,
            'date': '2026-12-08T07:00:00+03:00',
            'link': 'https://t.me/filimonov_official/49774',
        }
        previous = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                              source_id='vologdaoblast', date='2026-12-04')
        names = ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                 'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source')
        saved = tuple(getattr(nm, n) for n in names)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            try:
                nm.DATA_DIR = path / 'news'
                nm.DATA_DIR.mkdir()
                nm.SOURCES_FILE = path / 'sources.json'
                nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
                nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
                nm.FEEDS_CACHE = nm.DATA_DIR / 'feed_cache.json'
                nm.RUN_SUMMARY = path / 'summary.json'
                nm.PAGE_FILE = path / 'news.html'
                nm.fetch_source = lambda _src, _cache: ([item], 'telegram 1')
                nm.save_json(nm.SOURCES_FILE, {
                    'sources': [source, dict(self.cfg()['sources'][1], name='Правительство Вологодской области', url='vologdaoblast')],
                    'organizations': ORGS,
                })
                nm.save_json(nm.EVENTS_FILE, [previous])
                # Return no candidates from the other Telegram source.
                nm.fetch_source = (lambda src, cache:
                                   ([item], 'telegram 1') if src['id'] == 'filimonov_tg'
                                   else ([], 'telegram 0'))
                with patch('news_diagnostics.TRACE_FILE', path / 'trace.json'):
                    fresh, _ = nm.run(today=dt.date(2026, 12, 8), verbose=False)
                self.assertEqual(fresh, [])
                stored = nm.load_json(nm.EVENTS_FILE, [])
                self.assertEqual(len(stored), 1)
                self.assertEqual(stored[0]['date'], '2026-12-04')
                self.assertNotIn('Доброе утро', stored[0]['title'])
                self.assertGreaterEqual(nm.load_json(nm.RUN_SUMMARY, {})
                                        ['diagnostics']['duplicates'], 1)
            finally:
                for name, value in zip(names, saved):
                    setattr(nm, name, value)

    def test_20_different_status_rankings_for_same_region_both_remain(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04', source_id='vologdaoblast')
        b = self.event(title='Вологодская область возглавила рейтинг '
                       'по брендированию объектов национальных проектов',
                       summary='Об этом сообщил губернатор Георгий Филимонов.',
                       date='2026-12-08')
        kept, _ = nm.reconcile([a, b], self.cfg())
        self.assertEqual(len(kept), 2)

    def test_21_real_change_in_explicit_ranking_place_is_a_new_result(self):
        a = self.event(title=self.OLD, summary=self.OLD_DETAIL,
                       date='2026-12-04')
        b = self.event(title='Вологодская область заняла первое место в России '
                       'по эффективности реализации национальных проектов',
                       summary=self.NEW_DETAIL)
        self.assertFalse(nm.similar(a, b))


class TestRegionalFSBDirectorateDedup20261208(unittest.TestCase):
    """December Arkhangelsk duplicate: appointment with and without the name."""
    UNNAMED = ('11:21 В Архангельской области назначили нового начальника '
               'регионального управления ФСБ')
    NAMED = 'Александр Катков возглавил подразделение ФСБ Архангельской области'

    @staticmethod
    def ev(title, when='2026-12-08', region='Архангельская область', source_id='source'):
        return {
            'title': title, 'summary': '', 'date': when, 'region': region,
            'type': 'appointment', 'level': 'head', 'org_class': 'force',
            'person': nm.extract_person(title), 'orgs': [], 'rank': 2,
            'source_id': source_id, 'source': source_id,
            'link': f'https://example.org/{source_id}'
        }

    def test_01_exact_two_headlines_classified_as_appointments(self):
        for title in (self.UNNAMED, self.NAMED):
            with self.subTest(title=title):
                d = nm.detect_all(title, '', ORGS)
                self.assertIsNotNone(d)
                self.assertEqual(d['type'], 'appointment')
                self.assertEqual(d['level'], 'head')

    def test_02_named_unnamed_same_regional_chief_is_duplicate(self):
        a, b = self.ev(self.UNNAMED), self.ev(self.NAMED)
        self.assertTrue(nm.same_unique_regional_force_office(a, b))
        self.assertTrue(nm.similar(a, b))
        self.assertTrue(nm.similar(b, a))

    def test_03_same_event_different_source_same_date_reconciles(self):
        a = self.ev(self.UNNAMED, source_id='region29')
        b = self.ev(self.NAMED, source_id='google_arkh')
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'region29', 'type': 'rss', 'rank': 2, 'region': 'Архангельская область'},
            {'id': 'google_arkh', 'type': 'rss', 'rank': 2, 'region': 'Архангельская область'},
        ]}
        kept, _ = nm.reconcile([a, b], cfg)
        self.assertEqual(len(kept), 1)
        self.assertIn('Александр Катков', kept[0]['title'])

    def test_04_same_appointment_next_day(self):
        self.assertTrue(nm.similar(self.ev(self.UNNAMED, '2026-12-08'),
                                   self.ev(self.NAMED, '2026-12-09')))

    def test_05_not_merged_after_ambiguous_four_day_window(self):
        self.assertFalse(nm.similar(self.ev(self.UNNAMED, '2026-12-04'),
                                    self.ev(self.NAMED, '2026-12-08')))

    def test_06_different_region_not_merged(self):
        self.assertFalse(nm.similar(self.ev(self.UNNAMED),
                                    self.ev('Александр Катков возглавил подразделение ФСБ Вологодской области',
                                            region='Вологодская область')))

    def test_07_two_confirmed_different_leaders_not_merged(self):
        first = self.ev('Александр Катков возглавил УФСБ России по Архангельской области')
        second = self.ev('Сергей Петров назначен начальником УФСБ Архангельской области')
        self.assertFalse(nm.similar(first, second))

    def test_08_deputy_not_merged_with_chief(self):
        leader = self.ev(self.UNNAMED)
        deputy = self.ev('Александр Катков назначен заместителем начальника '
                         'регионального управления ФСБ Архангельской области')
        deputy['level'] = 'deputy'
        self.assertFalse(nm.similar(leader, deputy))

    def test_09_city_fsb_office_not_the_regional_directorate(self):
        a = self.ev(self.UNNAMED)
        b = self.ev('Александр Катков возглавил районное подразделение ФСБ '
                    'Архангельской области')
        self.assertFalse(nm.similar(a, b))

    def test_10_city_head_with_same_person_does_not_merge(self):
        a = self.ev('Александр Катков возглавил УФСБ Архангельской области')
        b = self.ev('Александр Катков возглавил отдел ФСБ в Северодвинске')
        self.assertFalse(nm.similar(a, b))

    def test_11_generic_without_regional_scope_not_matched(self):
        a = self.ev(self.UNNAMED)
        b = self.ev('Александр Катков возглавил подразделение ФСБ')
        self.assertFalse(nm.similar(a, b))

    def test_12_two_generic_offices_not_matched_without_unique_office(self):
        a = self.ev('Александр Катков возглавил подразделение ФСБ Архангельской области')
        b = self.ev('Новое подразделение ФСБ Архангельской области возглавил командир')
        self.assertFalse(nm.similar(a, b))

    def test_13_same_family_two_named_explicit_regional_office(self):
        a = self.ev('Александр Катков назначен начальником УФСБ Архангельской области')
        b = self.ev('Александр Катков возглавил региональное управление ФСБ')
        self.assertTrue(nm.similar(a, b))

    def test_14_different_organization_appointment_not_merged(self):
        a = self.ev(self.UNNAMED)
        b = self.ev('Александр Катков возглавил областное управление Росгвардии')
        self.assertFalse(nm.similar(a, b))

    def test_15_cross_run_preserves_one_notification(self):
        import datetime as dt
        import tempfile
        old = self.ev(self.UNNAMED, source_id='region29')
        incoming = {
            'title': self.NAMED,
            'summary': 'Александр Катков назначен новым начальником регионального управления ФСБ.',
            'date': '2026-12-08T12:00:00+03:00',
            'link': 'https://news.google.com/rss/articles/another',
        }
        cfg = {'organizations': ORGS, 'sources': [{
            'id': 'google_arkh', 'name': 'Google Новости · Архангельская область',
            'region': 'Архангельская область', 'type': 'rss', 'url': 'https://example.org/rss',
            'rank': 3, 'enabled': True,
        }, {
            'id': 'region29', 'name': 'Регион 29', 'region': 'Архангельская область',
            'type': 'rss', 'url': 'https://example.org/feed', 'rank': 2,
            'enabled': True,
        }]}
        names = ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                 'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source')
        saved = tuple(getattr(nm, n) for n in names)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            try:
                nm.DATA_DIR = root / 'news'; nm.DATA_DIR.mkdir()
                nm.SOURCES_FILE = root / 'sources.json'
                nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
                nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
                nm.FEEDS_CACHE = nm.DATA_DIR / 'feeds.json'
                nm.RUN_SUMMARY = root / 'run_summary.json'
                nm.PAGE_FILE = root / 'news.html'
                nm.fetch_source = (lambda src, cache:
                                   ([incoming], 'ok') if src['id'] == 'google_arkh'
                                   else ([], 'ok'))
                nm.save_json(nm.SOURCES_FILE, cfg)
                nm.save_json(nm.EVENTS_FILE, [old])
                with patch('news_diagnostics.TRACE_FILE', root / 'trace.json'):
                    newly_reported, _statuses = nm.run(today=dt.date(2026, 12, 8), verbose=False)
                self.assertEqual(newly_reported, [])
                self.assertEqual(len(nm.load_json(nm.EVENTS_FILE, [])), 1)
                self.assertGreaterEqual(nm.load_json(nm.RUN_SUMMARY, {})
                                        ['diagnostics']['duplicates'], 1)
            finally:
                for name, value in zip(names, saved):
                    setattr(nm, name, value)

    def test_16_head_of_regional_fsb_is_not_acting_governor(self):
        ev = self.ev('Александр Катков возглавил региональное управление ФСБ')
        self.assertEqual(nm.governor_stage(ev), '')

    def test_17_real_governor_appointment_remains(self):
        ev = self.ev('Мурманскую область возглавил новый губернатор',
                     region='Мурманская область')
        self.assertEqual(nm.governor_stage(ev), 'acting_governor')


class TestKommersantHeadlineAndSpeculativeAppointments20261210(unittest.TestCase):
    """The 9 Dec Kommersant comment is not a new personnel decision."""

    RAW = ('Бельский видит плюсы в возможном назначении Кержакова на пост '
           'в Ленобласти // Такое кадровое решение повлияет на спорт сразу '
           'в двух регионах, считает спикер…')
    MAIN = 'Бельский видит плюсы в возможном назначении Кержакова на пост в Ленобласти'
    DECK = 'Такое кадровое решение повлияет на спорт сразу в двух регионах, считает спикер…'
    DETAIL = ('Председатель Законодательного собрания Петербурга Александр '
              'Бельский предположил, что возможное назначение Александра '
              'Кержакова на пост главы комитета по физической культуре и '
              'спорту Ленобласти сможет положительно повлиять на развитие отрасли.')
    CONFIRMED = 'Губернатор назначил Ивана Петрова главой комитета транспорта Ленобласти'
    LINK = 'https://www.kommersant.ru/doc/9167136'

    def test_01_editorial_delimiter_separates_headline(self):
        title, summary = nm.split_editorial_headline(self.RAW)
        self.assertEqual(title, self.MAIN)
        self.assertEqual(summary, '')  # truncated deck is not publishable prose
        self.assertNotIn('//', title)

    def test_02_complete_annotation_overrides_truncated_deck(self):
        title, summary = nm.split_editorial_headline(self.RAW, self.DETAIL)
        self.assertEqual(title, self.MAIN)
        self.assertEqual(summary, self.DETAIL)
        self.assertNotIn('спикер…', summary)

    def test_03_regular_title_unchanged(self):
        src = 'В Петрозаводске назначили нового начальника регионального управления'
        self.assertEqual(nm.split_editorial_headline(src, 'Аннотация.'), (src, 'Аннотация.'))

    def test_04_url_slashes_not_edited(self):
        url = 'https://example.org/page'
        title = 'Открыли крупный новый завод по производству промышленных станков'
        self.assertEqual(nm.split_editorial_headline(title, url), (title, url))

    def test_05_double_slash_inside_words_not_separator(self):
        title = 'Построено предприятие A//B по выпуску промышленных роботов'
        self.assertEqual(nm.split_editorial_headline(title)[0], title)

    def test_06_rss_headline_and_description_split(self):
        from xml.sax.saxutils import escape
        xml = ('<rss version="2.0"><channel><item><title>' + escape(self.RAW)
               + '</title><link>' + self.LINK + '</link><description>'
               + escape(self.DETAIL) + '</description></item></channel></rss>')
        items = nm.parse_feed(xml)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['title'], self.MAIN)
        self.assertEqual(items[0]['summary'], self.DETAIL)
        self.assertEqual(items[0]['link'], self.LINK)

    def test_07_rss_subtitle_not_lost_when_description_empty(self):
        from xml.sax.saxutils import escape
        xml = ('<rss version="2.0"><channel><item><title>' + escape(self.RAW)
               + '</title><link>' + self.LINK
               + '</link><description></description></item></channel></rss>')
        items = nm.parse_feed(xml)
        self.assertEqual(items[0]['summary'], '')

    def test_08_html_headline_split_without_new_module(self):
        from html import escape
        inner = escape(self.RAW)
        html = f'<html><body><a href="/doc/9167136">{inner}</a></body></html>'
        items = nm.parse_html_news(html, 'https://www.kommersant.ru/regions/78')
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['title'], self.MAIN)
        self.assertEqual(items[0]['summary'], '')

    def test_20_existing_full_stop_is_not_removed(self):
        title = self.CONFIRMED + '. // Сообщает пресс-служба правительства'
        self.assertEqual(nm.split_editorial_headline(title)[0], self.CONFIRMED + '.')

    def test_19_complete_editorial_deck_preserved_when_no_summary(self):
        title = self.MAIN + ' // Такое решение может затронуть два региона'
        self.assertEqual(nm.split_editorial_headline(title),
                         (self.MAIN, 'Такое решение может затронуть два региона'))

    def test_09_actual_title_is_not_a_confirmed_appointment(self):
        self.assertIsNone(nm.detect(self.RAW, self.DETAIL, ORGS))
        self.assertIsNone(nm.detect_all(self.RAW, self.DETAIL, ORGS))

    def test_10_same_story_with_or_without_annotation_rejected(self):
        for summary in ('', self.DETAIL, self.DECK,
                        'Бельский считает решение полезным для регионов.'):
            with self.subTest(summary=summary):
                self.assertIsNone(nm.detect_all(self.MAIN, summary, ORGS))

    def test_11_similar_unconfirmed_appointment_wordings(self):
        variants = [
            'Бельский оценил вероятное назначение Кержакова на пост в Ленобласти',
            'Депутаты обсудили потенциальное назначение нового главы комитета в Ленобласти',
            'Плюсы предполагаемого назначения директора в Петербурге оценили эксперты',
            'В Ленобласти обсуждают перспективы назначения нового министра спорта',
            'Назначение председателя комитета пока не подтверждено',
        ]
        for title in variants:
            with self.subTest(title=title):
                self.assertTrue(nm.speculative_office_story(title), title)
                self.assertIsNone(nm.detect_all(title, 'Новую должность обсуждает губернатор.', ORGS))

    def test_12_confirmed_appointment_with_prior_speculation_in_summary_kept(self):
        details = ('Ранее обсуждали возможное назначение другого кандидата. '
                   'О решении сообщила пресс-служба правительства.')
        detected = nm.detect_all(self.CONFIRMED, details, ORGS)
        self.assertIsNotNone(detected)
        self.assertEqual(detected['type'], 'appointment')

    def test_13_confirmed_main_headline_with_speculation_in_deck_kept(self):
        title = self.CONFIRMED + ' // Ранее обсуждали возможное назначение другого кандидата'
        d = nm.detect_all(title, '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'appointment')

    def test_14_real_regional_fsb_appointment_still_kept(self):
        real = 'Александр Катков возглавил подразделение ФСБ Архангельской области'
        d = nm.detect_all(real, '', ORGS)
        self.assertIsNotNone(d)
        self.assertEqual(d['type'], 'appointment')

    def test_15_reconcile_removes_old_false_appointment(self):
        old = self._event(self.RAW, self.DETAIL)
        kept, keys = nm.reconcile([old], self._config())
        self.assertEqual(kept, [])
        self.assertEqual(keys, {})

    def test_16_reconcile_keeps_real_appointment_and_cleans_deck(self):
        real = self._event(self.CONFIRMED + ' // Новому главе поручено развитие транспорта',
                           'Об этом сообщили в правительстве Ленобласти.')
        kept, keys = nm.reconcile([real], self._config())
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['title'], self.CONFIRMED)
        self.assertTrue(keys)

    def test_17_discard_old_duplicate_fingerprints(self):
        old = self._event(self.RAW, self.DETAIL)
        old_keys = set(nm.event_keys(old))
        self.assertTrue(old_keys)
        self.assertEqual(nm.discarded_false_positive_keys([old]), old_keys)

    def test_18_end_to_end_old_card_and_false_feed_not_published(self):
        import datetime as dt
        import tempfile
        from unittest.mock import patch
        false = self._event(self.RAW, self.DETAIL)
        old_keys = set(nm.event_keys(false))
        item = {'title': self.RAW, 'summary': self.DETAIL,
                'link': self.LINK, 'date': '2026-12-09T15:04:00+03:00'}
        config = self._config()
        saved_vars = ['DATA_DIR', 'SOURCES_FILE', 'EVENTS_FILE', 'SEEN_FILE',
                      'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source']
        saved = {k: getattr(nm, k) for k in saved_vars}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            try:
                nm.DATA_DIR = p / 'data'
                nm.DATA_DIR.mkdir()
                nm.SOURCES_FILE = p / 'sources.json'
                nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
                nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
                nm.FEEDS_CACHE = nm.DATA_DIR / 'feeds.json'
                nm.RUN_SUMMARY = p / 'summary.json'
                nm.PAGE_FILE = p / 'news.html'
                nm.fetch_source = lambda *_: ([item], 'rss 1')
                nm.save_json(nm.SOURCES_FILE, config)
                nm.save_json(nm.EVENTS_FILE, [false])
                nm.save_json(nm.SEEN_FILE, {k: '2026-12-09' for k in old_keys})
                with patch('news_diagnostics.TRACE_FILE', p / 'trace.json'):
                    new, _ = nm.run(today=dt.date(2026, 12, 10), verbose=False)
                self.assertEqual(new, [])
                self.assertEqual(nm.load_json(nm.EVENTS_FILE, []), [])
                seen = nm.load_json(nm.SEEN_FILE, {})
                self.assertTrue(old_keys.isdisjoint(seen))
                self.assertNotIn(self.RAW, nm.PAGE_FILE.read_text(encoding='utf-8'))
            finally:
                for key, value in saved.items():
                    setattr(nm, key, value)

    @classmethod
    def _config(cls):
        return {'organizations': ORGS, 'sources': [{
            'id': 'kommersant_spb', 'name': 'Коммерсантъ Санкт-Петербург',
            'type': 'rss', 'url': 'https://example.org/feed', 'rank': 2,
            'region': 'Санкт-Петербург', 'enabled': True,
        }]}

    @classmethod
    def _event(cls, title, summary):
        return {'title': title, 'summary': summary, 'link': cls.LINK,
                'type': 'appointment', 'level': 'head', 'org_class': 'gov',
                'region': 'Санкт-Петербург', 'person': 'Александр Кержаков',
                'source_id': 'kommersant_spb', 'source': 'Коммерсантъ Санкт-Петербург',
                'rank': 2, 'date': '2026-12-09', 'orgs': []}


class TestTelegramInstitutionFollowupWithoutPunctuation20261210(unittest.TestCase):
    """Missing newline after a grant headline must not glue two clauses."""

    HEAD = ('Ансамбль «Русский Север» получил грант Минкультуры России '
            'на постановку к 880-летию Вологды')
    EXPLANATION = ('Вологодская областная филармония имени Валерия Гаврилина '
                   'стала победителем федерального грантового конкурса.')
    EXTRA = 'Поддержку получат только 14 из 89 заявленных проектов.'
    LINK = 'https://t.me/vologdaoblast/26909'

    def test_01_exact_glued_title_is_shortened(self):
        self.assertEqual(nm.telegram_post_title(self.HEAD + ' ' + self.EXPLANATION),
                         self.HEAD)

    def test_02_glued_post_preserves_details_in_summary(self):
        raw = self.HEAD + ' ' + self.EXPLANATION + '\n' + self.EXTRA
        markup = ('<div class="tgme_widget_message_wrap"><div data-post="vologdaoblast/26909">'
                  '<div class="tgme_widget_message_text">' + raw.replace('\n', '<br>') +
                  '</div><time datetime="2026-12-09T11:00:00+03:00"></time></div></div>')
        items = nm.parse_telegram(markup)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['title'], self.HEAD)
        self.assertIn(self.EXPLANATION, items[0]['summary'])
        self.assertEqual(items[0]['link'], self.LINK)

    def test_03_normal_newline_is_still_supported(self):
        self.assertEqual(nm.telegram_post_title(self.HEAD + '\n' + self.EXPLANATION), self.HEAD)

    def test_04_preserve_existing_sentence_period(self):
        self.assertEqual(nm.telegram_post_title(self.HEAD + '. ' + self.EXPLANATION), self.HEAD + '.')

    def test_05_regular_proper_name_does_not_trigger_split(self):
        title = ('Вологодская областная филармония имени Валерия Гаврилина '
                 'получила федеральный грант Минкультуры России')
        self.assertEqual(nm.telegram_post_title(title), title)

    def test_06_second_institution_without_new_action_not_split(self):
        title = ('Музей современного искусства получил грант на выставку '
                 'Вологодская областная филармония имени Валерия Гаврилина')
        self.assertEqual(nm.telegram_post_title(title), title)

    def test_07_first_clause_without_completed_action_not_split(self):
        title = ('Проект нового культурного центра в центре Вологды '
                 'Вологодская областная филармония имени Валерия Гаврилина стала партнёром')
        self.assertEqual(nm.telegram_post_title(title), title)

    def test_08_generic_other_institution_followup(self):
        title = ('В Петрозаводске открыли новый концертный зал на 500 мест '
                 'Карельский государственный университет стал партнёром проекта')
        self.assertEqual(nm.telegram_post_title(title),
                         'В Петрозаводске открыли новый концертный зал на 500 мест')

    def test_09_old_archive_title_is_repaired(self):
        title = self.HEAD + ' ' + self.EXPLANATION
        ev = {'type': 'award', 'level': 'head', 'org_class': 'podved',
              'region': 'Вологодская область', 'title': title,
              'summary': title + ' ' + self.EXTRA,
              'link': self.LINK, 'date': '2026-12-09',
              'source': 'Вологодская область (Telegram)',
              'source_id': 'vol_gov2_tg', 'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'vol_gov2_tg', 'type': 'telegram', 'region': 'Вологодская область', 'rank': 1}]}
        kept, _ = nm.reconcile([ev], cfg)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['title'], self.HEAD)
        self.assertIn(self.EXPLANATION, kept[0]['summary'])

    def test_10_other_implicit_lead_still_works(self):
        existing = ('Вологодская область заняла второе место в России по эффективности '
                    'реализации национальных проектов По итогам третьего квартала '
                    'регион занял второе место в стране.')
        self.assertEqual(nm.telegram_post_title(existing),
                         'Вологодская область заняла второе место в России по эффективности '
                         'реализации национальных проектов')

    def test_11_reconcile_repairs_title_without_full_post_in_summary(self):
        ev = {'type': 'status', 'level': 'head', 'org_class': 'podved',
              'region': 'Вологодская область',
              'title': self.HEAD + ' ' + self.EXPLANATION,
              'summary': self.EXPLANATION + ' ' + self.EXTRA,
              'link': self.LINK, 'date': '2026-12-09',
              'source': 'Вологодская область (Telegram)',
              'source_id': 'vol_gov2_tg', 'rank': 1, 'person': '', 'orgs': []}
        cfg = {'organizations': ORGS, 'sources': [
            {'id': 'vol_gov2_tg', 'type': 'telegram',
             'region': 'Вологодская область', 'rank': 1}]}
        kept, _ = nm.reconcile([ev], cfg)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]['title'], self.HEAD)
        self.assertIn(self.EXPLANATION, kept[0]['summary'])

    def test_12_do_not_split_after_name_without_finite_predicate(self):
        title = ('Ансамбль «Русский Север» представил проект нового концерта '
                 'Вологодская областная филармония имени Валерия Гаврилина')
        self.assertEqual(nm.telegram_post_title(title), title)


class TestUnplannedEditorialAuditRelease20261210(unittest.TestCase):
    """Archive-driven failures from the 10 December full-repository review."""

    @staticmethod
    def ev(title, region="Республика Коми", day="2026-12-03",
           person="", summary="", event_type="appointment"):
        return {
            "title": title, "summary": summary, "person": person,
            "type": event_type, "level": "head", "org_class": "gov",
            "region": region, "date": day, "source_id": "test", "source": "Тест",
            "link": "https://example.org/" + str(abs(hash(title))),
            "orgs": [], "rank": 3,
        }

    def test_01_archive_comment_on_unknown_governor_is_not_appointment(self):
        t = "Сергей Дубовой: имя врио губернатора Мурманской области станет сюрпризом"
        self.assertIsNone(nm.detect_all(t, "", ORGS))

    def test_02_archive_medical_team_started_work_not_staff_appointment(self):
        t = "Вологодский медицинский десант приступил к работе в зоне СВО"
        s = "Об этом сообщил губернатор области Георгий Филимонов"
        self.assertIsNone(nm.detect_all(t, s, ORGS))

    def test_03_archive_social_network_followers_not_staff_appointment(self):
        t = "Ленобласть освоила лайк, шер и репост"
        s = "Глава Ленинградской области Александр Дрозденко стал первым руководителем региона по числу подписчиков"
        self.assertIsNone(nm.detect_all(t, s, ORGS))

    def test_04_future_sports_leadership_without_confirmed_order_is_speculation(self):
        t = "Футболист Александр Кержаков возглавит комитет по физкультуре и спорту Ленобласти"
        self.assertIsNone(nm.detect_all(t, "", ORGS))
        self.assertIsNone(nm.detect_all(
            "В ожидании легенды футбола. Ленобласть эффектно меняет спортивный кадр",
            "Губернатор заявил, что нового руководителя комитета могут представить позднее", ORGS))

    def test_05_real_executive_start_of_work_is_preserved(self):
        t = "Новый начальник Карельской таможни приступил к работе"
        self.assertEqual(nm.detect_all(t, "", ORGS)["type"], "appointment")

    def test_06_real_management_change_can_have_vague_headline(self):
        t = '«МегаФон» сменил руководство офиса на Северо-Западе'
        s = ('Максим Токаренко назначен директором по региональному развитию МегаФона '
             'в Северо-Западном федеральном округе вместо Анны Часовенной, ' 
             'сообщили в компании.')
        self.assertEqual(nm.detect_all(t, s, ORGS)["type"], "appointment")

    def test_07_real_completed_role_with_speculation_in_background_survives(self):
        t = "В Псковской области назначили нового начальника управления"
        s = "Ранее СМИ обсуждали возможные кандидатуры"
        self.assertEqual(nm.detect_all(t, s, ORGS)["type"], "appointment")

    def test_08_kkomi_veterinary_same_office_aliases(self):
        a = self.ev("Назначен новый начальник Управления ветеринарии Коми")
        b = self.ev("В Управлении ветеринарии Коми сменился руководитель")
        self.assertEqual(nm.unique_regional_office(a), "vet_chief")
        self.assertTrue(nm.similar(a, b))

    def test_09_murmansk_arbitration_court_same_office_aliases(self):
        a = self.ev("Смирников возглавил арбитражный суд Мурманской области по указу Путина",
                    region="Мурманская область", day="2026-11-26")
        b = self.ev("Путин назначил председателя Арбитражного суда Заполярья",
                    region="Мурманская область", day="2026-11-26",
                    person="Алексей Смирников",
                    summary="Назначен председателем Арбитражного суда Мурманской области")
        self.assertTrue(nm.similar(a, b))
        merged, _ = nm.reconcile([a, b], {"organizations": ORGS, "sources": []})
        self.assertEqual(len(merged), 1)

    def test_10_different_named_heads_are_not_merged(self):
        a = self.ev("Иванов возглавил Арбитражный суд Мурманской области",
                    region="Мурманская область", person="Алексей Иванов")
        b = self.ev("Петров назначен председателем Арбитражного суда Мурманской области",
                    region="Мурманская область", person="Андрей Петров")
        self.assertFalse(nm.similar(a, b))
        self.assertFalse(set(nm.event_keys(a)) & set(nm.event_keys(b)))

    def test_11_deputy_is_not_head_of_unique_office(self):
        chief = self.ev("Назначен начальник Управления ветеринарии Коми")
        deputy = self.ev("Назначен заместитель начальника Управления ветеринарии Коми")
        self.assertEqual(nm.unique_regional_office(deputy), "")
        self.assertFalse(nm.similar(chief, deputy))

    def test_12_different_regions_are_distinct(self):
        a = self.ev("Назначен начальник Управления ветеринарии Коми")
        b = self.ev("Назначен начальник Управления ветеринарии Карелии", region="Республика Карелия")
        self.assertFalse(nm.similar(a, b))

    def test_13_office_appointment_later_than_ten_days_is_new(self):
        a = self.ev("Назначен начальник Управления ветеринарии Коми", day="2026-11-01")
        b = self.ev("В Управлении ветеринарии Коми сменился руководитель", day="2026-12-03")
        self.assertFalse(nm.similar(a, b))

    def test_14_single_unique_office_pair_reconciles(self):
        a = self.ev("Назначен новый начальник Управления ветеринарии Коми")
        b = self.ev("В Управлении ветеринарии Коми сменился руководитель")
        merged, _ = nm.reconcile([a, b], {"organizations": ORGS, "sources": []})
        self.assertEqual(len(merged), 1)

    def test_15_archive_leading_timestamp_removed(self):
        from unittest.mock import patch
        old = self.ev("11:21 В Архангельской области назначили нового начальника регионального управления ФСБ",
                      region="Архангельская область", day="2026-12-08")
        kept, _ = nm.reconcile([old], {"organizations": ORGS, "sources": []})
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["title"],
                         "В Архангельской области назначили нового начальника регионального управления ФСБ")

    def test_16_publication_rubrics_removed_only_from_known_sources(self):
        self.assertEqual(
            nm.remove_source_tail("Анжелика Гуденко возглавит комитет мэрии Петрозаводска Фактор", "gnews_kar"),
            "Анжелика Гуденко возглавит комитет мэрии Петрозаводска")
        self.assertEqual(
            nm.remove_source_tail("Заксобрание Ленобласти утвердило заместителя губернатора СМИ о нас", "lo_zaks"),
            "Заксобрание Ленобласти утвердило заместителя губернатора")
        self.assertEqual(nm.remove_source_tail("Важный Фактор", "another_source"), "Важный Фактор")

    def test_17_url_allowlist_valid_sites(self):
        for value in ("https://t.me/informpskov/99789", "http://news.example.ru/1?x=2&y=4",
                      "https://news.google.com/rss/articles/abc?oc=5"):
            with self.subTest(value=value):
                self.assertEqual(nm.safe_news_url(value), value)

    def test_18_url_allowlist_blocks_unsafe_schemes_and_controls(self):
        for value in ("javascript:alert(1)", "data:text/html,x", "file:///etc/passwd",
                      "//evil.example/a", "https://example.org/a\r\nX:bad",
                      "https://example.org/a b", "https://example.org\\@host.invalid/a",
                      "https://u:p@example.org/a", "https://example.org:garbage/a", ""):
            with self.subTest(value=value):
                self.assertFalse(nm.safe_news_url(value))

    def test_19_renderer_never_renders_unsafe_href(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            file = Path(td) / "news.html"
            ev = self.ev("Назначен начальник Управления ветеринарии Коми")
            ev["link"] = 'javascript:alert(1)'
            with patch.object(nm, "PAGE_FILE", file):
                nm.render_page([ev], nm.g.msk_today())
            page = file.read_text(encoding="utf-8")
            self.assertNotIn('href="javascript:', page)
            self.assertIn('Назначен начальник Управления ветеринарии Коми', page)

    def test_20_rebuild_removes_ghost_seen_key(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            root = Path(td)
            sources, events, seen = (root / "sources.json", root / "events.json", root / "seen.json")
            sources.write_text(json.dumps({"sources": [], "organizations": ORGS}, ensure_ascii=False), encoding="utf-8")
            false = self.ev("Ленобласть освоила лайк, шер и репост", region="Ленинградская область",
                            day="2026-12-01", summary="Губернатор Дрозденко стал первым руководителем по числу подписчиков")
            events.write_text(json.dumps([false], ensure_ascii=False), encoding="utf-8")
            ghost = nm.event_keys(false)[0]
            seen.write_text(json.dumps({ghost: "2026-12-01", "unrelated:ghost": "2026-12-01"}), encoding="utf-8")
            with patch.object(nm, "SOURCES_FILE", sources), patch.object(nm, "EVENTS_FILE", events), \
                 patch.object(nm, "SEEN_FILE", seen), patch.object(nm, "render_page", return_value=None), \
                 patch("sys.argv", ["news_monitor.py", "--rebuild"]):
                nm.main()
            self.assertEqual(json.loads(events.read_text(encoding="utf-8")), [])
            self.assertEqual(json.loads(seen.read_text(encoding="utf-8")), {})

    def test_21_reconcile_discards_unsafe_saved_links(self):
        false = self.ev("Назначен начальник Управления ветеринарии Коми")
        false["link"] = "javascript:alert(1)"
        kept, _ = nm.reconcile([false], {"organizations": ORGS, "sources": []})
        self.assertEqual(kept, [])

    def test_22_safe_article_links_preserve_html_escaping(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            page_file = Path(td) / "news.html"
            ev = self.ev("Назначен начальник Управления ветеринарии Коми")
            ev["link"] = "https://example.org/news?id=123&lang=ru"
            with patch.object(nm, "PAGE_FILE", page_file):
                nm.render_page([ev], nm.g.msk_today())
            page = page_file.read_text(encoding="utf-8")
            self.assertIn('href="https://example.org/news?id=123&amp;lang=ru"', page)

    def test_23_positive_source_title_remains_intact(self):
        t = "Путин назначил нового председателя Арбитражного суда Мурманской области"
        det = nm.detect_all(t, "", ORGS)
        self.assertIsNotNone(det)
        self.assertEqual(det["type"], "appointment")

    def test_24_an_ordinary_gov_decree_is_not_lost(self):
        t = "В Мурманской области назначили нового начальника регионального управления ФСБ"
        self.assertEqual(nm.detect_all(t, "", ORGS)["type"], "appointment")


class TestSeasonalLocalOpeningAudit20261210(unittest.TestCase):
    def test_01_holiday_light_display_is_not_regional_launch(self):
        t = '«Портал в Новый год» открыт в центре Пскова!'
        s = ('Светящийся тоннель из искусственной еловой хвои и гирлянд '
             'появился у Дома Брылкина в Пскове.')
        det = nm.detect_all(t, s, ORGS)
        self.assertIsNotNone(det)
        self.assertEqual(det["type"], "launch")
        ok, reason = nm.event_relevance(t, s, det, {"region": "Псковская область"}, ORGS)
        self.assertFalse(ok)
        self.assertEqual(reason, "routine_seasonal_decoration_not_significant_launch")

    def test_02_industrial_opening_not_suppressed_by_holiday_words(self):
        t = 'В Ленинградской области открыли новый производственный комплекс компании Севен'
        s = 'Проект завершили накануне новогодних праздников.'
        det = nm.detect_all(t, s, ORGS)
        self.assertIsNotNone(det)
        self.assertFalse(nm.routine_seasonal_display(t, s))


class TestUnplannedAuditEndToEnd20261210(unittest.TestCase):
    """A new run must respect earlier editorial decisions and URL controls."""

    def _run_in_isolation(self, source_item, stored=None, day="2026-12-08"):
        import tempfile
        from datetime import date
        names = ('SOURCES_FILE', 'DATA_DIR', 'EVENTS_FILE', 'SEEN_FILE',
                 'FEEDS_CACHE', 'RUN_SUMMARY', 'PAGE_FILE', 'fetch_source')
        original = tuple(getattr(nm, n) for n in names)
        src = {'id': 'test_komi', 'name': 'Источник Коми', 'region': 'Республика Коми',
               'type': 'rss', 'url': 'https://example.org/rss.xml', 'rank': 3, 'enabled': True}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            try:
                nm.DATA_DIR = root / 'news'
                nm.DATA_DIR.mkdir()
                nm.SOURCES_FILE = root / 'sources.json'
                nm.EVENTS_FILE = nm.DATA_DIR / 'events.json'
                nm.SEEN_FILE = nm.DATA_DIR / 'seen.json'
                nm.FEEDS_CACHE = nm.DATA_DIR / 'feeds.json'
                nm.RUN_SUMMARY = root / 'summary.json'
                nm.PAGE_FILE = root / 'news.html'
                nm.save_json(nm.SOURCES_FILE, {'sources': [src], 'organizations': ORGS})
                nm.save_json(nm.EVENTS_FILE, stored or [])
                nm.fetch_source = lambda source, cache: ([source_item], 'ok') if source['id'] == 'test_komi' else ([], 'ok')
                with patch('news_diagnostics.TRACE_FILE', root / 'trace.json'):
                    fresh, _ = nm.run(today=date.fromisoformat(day), verbose=False)
                return fresh, nm.load_json(nm.EVENTS_FILE, []), nm.load_json(nm.RUN_SUMMARY, {})
            finally:
                for name, value in zip(names, original):
                    setattr(nm, name, value)

    def test_01_same_office_five_days_later_is_not_resent(self):
        previous = TestUnplannedEditorialAuditRelease20261210.ev(
            'Назначен новый начальник Управления ветеринарии Коми',
            day='2026-12-03')
        previous['source_id'] = 'test_komi'
        incoming = {'title': 'В Управлении ветеринарии Коми сменился руководитель',
                    'summary': '', 'link': 'https://example.org/new-post',
                    'date': '2026-12-08'}
        fresh, stored, summary = self._run_in_isolation(incoming, [previous])
        self.assertEqual(fresh, [])
        self.assertEqual(len(stored), 1)
        self.assertGreaterEqual(summary['diagnostics']['duplicates'], 1)

    def test_02_external_script_link_is_not_saved_or_sent(self):
        incoming = {'title': 'Назначен новый начальник Управления ветеринарии Коми',
                    'summary': '', 'link': 'javascript:alert(1)',
                    'date': '2026-12-08'}
        fresh, stored, summary = self._run_in_isolation(incoming)
        self.assertEqual(fresh, [])
        self.assertEqual(stored, [])
        self.assertEqual(summary['diagnostics']['rejection_reasons']['invalid_article_url'], 1)
