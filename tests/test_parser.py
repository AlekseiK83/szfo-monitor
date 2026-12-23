"""Регрессионные тесты szfo-monitor.

Каждая ошибка, найденная в реальных указах, фиксируется здесь как тест.
Если правка generate.py ломает хотя бы один старый кейс — тесты падают,
и ежедневная генерация не публикует сломанные данные.

Запуск локально:   python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generate as g  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

SPB = "Санкт-Петербург"
NOVGOROD = "Новгородская область"
PSKOV = "Псковская область"
KOMI = "Республика Коми"
KALININGRAD = "Калининградская область"
ARKH = "Архангельская область"
VOLOGDA = "Вологодская область"


# Разрыв страницы в фикстурах — видимая строка-метка, а не невидимый символ \f:
# так файлы переживают копирование через веб-редактор GitHub.
PAGE_MARK = "<<<PAGE>>>"


def load_fixture(name):
    path = FIXTURES / name
    if not path.exists():
        raise AssertionError(f"Нет файла фикстуры {path.relative_to(ROOT)} — "
                             f"загрузите папку tests/fixtures целиком")
    text = path.read_text(encoding="utf-8")
    return text.replace(PAGE_MARK, "\f")


def parse_fixture(name, number, date, eo="0000000000000000"):
    return g.parse_awardees(load_fixture(name), {"number": number, "date": date, "eo": eo})


def region_of(rec):
    # Та же логика, что в build_result_from_awardees
    return g.match_region(rec.get("position_org", "")) or g.match_region(rec.get("raw", ""))


def find(recs, fio_prefix):
    hits = [r for r in recs if r["fio"].lower().startswith(fio_prefix.lower())]
    if not hits:
        raise AssertionError(f"Запись «{fio_prefix}» не найдена. "
                             f"Есть: {[r['fio'] for r in recs]}")
    return hits[0]


# ═══════════════════════════════════════════════════════════════════════
# 0. Предпроверка окружения — понятные сообщения при ошибках загрузки
# ═══════════════════════════════════════════════════════════════════════
class Test00Setup(unittest.TestCase):
    def test_generate_py_is_current(self):
        for name in ("source_url", "render_decree_line", "COLLECTIVE_START"):
            self.assertTrue(hasattr(g, name),
                            f"В generate.py нет «{name}» — в репозитории старая версия "
                            f"generate.py, загрузите новую")

    def test_fixtures_present(self):
        expected = ["rp_316_2026-08-24.txt", "ukaz_548_2026-08-04.txt",
                    "ukaz_580_2026-08-12.txt", "ukaz_597_2026-08-24.txt",
                    "ukaz_667_2026-09-18.txt", "ukaz_736_2026-10-15.txt",
                    "ukaz_640_2026-09-05_goroda.txt", "ukaz_670_2026-09-19_abzac.txt",
                    "fio_anomalies_2026.txt", "rp_394_2026-10-23_kollektivy.txt",
                    "ukaz_705_2026-09-29_tire.txt", "geroi_2026.txt"]
        missing = [n for n in expected if not (FIXTURES / n).exists()]
        self.assertFalse(missing, f"Нет фикстур в tests/fixtures/: {missing}")

    def test_fixtures_have_page_marks(self):
        text = (FIXTURES / "ukaz_580_2026-08-12.txt").read_text(encoding="utf-8")
        self.assertIn(PAGE_MARK, text,
                      "В фикстурах нет меток <<<PAGE>>> — загружена старая версия фикстур")


class Base(unittest.TestCase):
    def check(self, recs, fio, award_part, region, page=None):
        rec = find(recs, fio)
        self.assertIn(award_part.lower(), rec["award"].lower(),
                      f"{fio}: неверная награда «{rec['award']}»")
        self.assertEqual(region_of(rec), region,
                         f"{fio}: неверный регион (position: {rec['position_org'][:150]})")
        if page is not None:
            self.assertEqual(rec.get("page"), page, f"{fio}: неверная страница")
        return rec


# ═══════════════════════════════════════════════════════════════════════
# Распоряжение № 316-рп от 24.08.2026 — грамоты, благодарности, коллективы
# ═══════════════════════════════════════════════════════════════════════
class TestRasporyazhenie316(Base):
    @classmethod
    def setUpClass(cls):
        cls.recs = parse_fixture("rp_316_2026-08-24.txt", "316-рп", "24.08.2026")

    def test_gramota_basic(self):
        self.check(self.recs, "Гребенникова", "грамота", SPB, page=1)

    def test_blagodarnost_basic(self):
        self.check(self.recs, "Бугаёвой", "благодарность", NOVGOROD, page=2)
        self.check(self.recs, "Рагозину", "благодарность", PSKOV, page=3)

    def test_gramota_heading_on_two_lines(self):
        # «наградить Почетной грамотой Президента Российской / Федерации» без двоеточия
        self.check(self.recs, "Карасеву", "грамота", None)

    def test_gramota_verb_and_object_on_different_lines(self):
        # «За активную общественную деятельность наградить / Почетной грамотой …»
        self.check(self.recs, "Куликову", "грамота", None)

    def test_edinaya_rossiya_is_not_an_award(self):
        for r in self.recs:
            self.assertNotIn("ЕДИНАЯ", r["award"].upper(),
                             f"{r['fio']}: «ЕДИНАЯ РОССИЯ» принята за награду")
        self.check(self.recs, "Шамшурину", "благодарность", None)
        self.check(self.recs, "Шерстобитову", "благодарность", None)
        self.check(self.recs, "Александрову", "благодарность", SPB)

    def test_mikhailova_komi_blagodarnost(self):
        # Регресс 24.08: была «ЕДИНАЯ РОССИЯ» вместо благодарности
        self.check(self.recs, "Михайловой", "благодарность", KOMI, page=8)

    def test_culture_section(self):
        self.check(self.recs, "Бурцева", "грамота", None)
        self.check(self.recs, "Василевича", "грамота", PSKOV)
        self.check(self.recs, "Бурукину", "благодарность", None)
        self.check(self.recs, "Сидоренко", "благодарность", SPB)
        self.check(self.recs, "Соколовой", "благодарность", KOMI)
        self.check(self.recs, "Шукшину", "благодарность", SPB)

    def test_after_collectives_persons_parse_again(self):
        self.check(self.recs, "Гаман-Голутвину", "грамота", None)
        self.check(self.recs, "Иванову Елену", "грамота", None)
        self.check(self.recs, "Карповой", "благодарность", NOVGOROD)
        rec = self.check(self.recs, "Храброй", "благодарность", PSKOV)
        self.assertNotIn("Путин", rec["position_org"])

    # ── Коллективы ──
    def collectives(self):
        return [r for r in self.recs if r.get("kind") == "collective"]

    def test_collectives_count(self):
        # Самара (архив), РВИО, Транснефть, ЛЭТИ, Саратовская юр. академия
        self.assertEqual(len(self.collectives()), 5,
                         [c["position_org"][:60] for c in self.collectives()])

    def test_leti_collective_is_spb(self):
        leti = [c for c in self.collectives() if "ЛЭТИ" in c["position_org"]]
        self.assertEqual(len(leti), 1)
        leti = leti[0]
        self.assertEqual(leti["award"], g.BLAGODARNOST_AWARD)
        self.assertEqual(region_of(leti), SPB)
        self.assertNotIn("Саратов", leti["position_org"],
                         "ЛЭТИ склеился с соседним коллективом")

    def test_non_szfo_collectives_have_no_region(self):
        for c in self.collectives():
            if "ЛЭТИ" in c["position_org"]:
                continue
            self.assertIsNone(region_of(c), c["position_org"][:100])
            self.assertEqual(c["award"], g.BLAGODARNOST_AWARD)

    def test_transneft_split_from_rvio(self):
        names = [c["position_org"] for c in self.collectives()]
        self.assertTrue(any("Транснефть" in n and "военно-историческое" not in n for n in names))


# ═══════════════════════════════════════════════════════════════════════
# Указ № 580 от 12.08.2026 — многострочные звания, прилагательные регионов
# ═══════════════════════════════════════════════════════════════════════
class TestUkaz580(Base):
    @classmethod
    def setUpClass(cls):
        cls.recs = parse_fixture("ukaz_580_2026-08-12.txt", "580", "12.08.2026")

    def test_zasluzhenny_vrach(self):
        self.check(self.recs, "Баранову", "ЗАСЛУЖЕННЫЙ ВРАЧ", None)
        self.check(self.recs, "Кроту", "ЗАСЛУЖЕННЫЙ ВРАЧ", NOVGOROD)
        self.check(self.recs, "Орлову", "ЗАСЛУЖЕННЫЙ ВРАЧ", SPB)
        self.check(self.recs, "Хатькову", "ЗАСЛУЖЕННЫЙ ВРАЧ", None)

    def test_radzhabova_double_patronymic(self):
        rec = self.check(self.recs, "Раджабовой", "ЗАСЛУЖЕННЫЙ ВРАЧ", SPB, page=2)
        self.assertEqual(rec["fio"], "Раджабовой Замире Ахмед-Гаджиевне")

    def test_sadovnikova_spb_adjective_split_by_hyphen(self):
        self.check(self.recs, "Садовниковой", "ЗАСЛУЖЕННЫЙ ВРАЧ", SPB)

    def test_multiline_header_buravleva(self):
        # Регресс 12.08: заголовок звания на 2 строках + «Новгородской» без «область»
        self.check(self.recs, "Буравлевой", "ЗДРАВООХРАНЕНИЯ", NOVGOROD, page=2)

    def test_kremkov_correct_award(self):
        self.check(self.recs, "Кремкову", "ЗДРАВООХРАНЕНИЯ", SPB, page=3)

    def test_kirov_is_not_szfo(self):
        self.check(self.recs, "Семеновскому", "ЗДРАВООХРАНЕНИЯ", None)

    def test_orders(self):
        self.check(self.recs, "Копцева", "ЗА СПАСЕНИЕ ПОГИБАВШИХ", None)
        self.check(self.recs, "Сазонову", "ОРДЕНОМ ДРУЖБЫ", SPB)
        self.check(self.recs, "Исаченко", "ОРДЕНОМ ПОЧЕТА", SPB)
        self.check(self.recs, "Найду", "ОРДЕНОМ ПОЧЕТА", SPB)

    def test_degree_appended_to_award(self):
        rec = self.check(self.recs, "Трофимова", "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ", NOVGOROD)
        self.assertTrue(rec["award"].endswith("II СТЕПЕНИ"), rec["award"])

    def test_komi_and_novgorod_sport(self):
        self.check(self.recs, "Ермолиной", "ФИЗИЧЕСКОЙ КУЛЬТУРЫ", KOMI)
        self.check(self.recs, "Нутрихиной", "ФИЗИЧЕСКОЙ КУЛЬТУРЫ", KOMI)
        self.check(self.recs, "Филиппову", "ФИЗИЧЕСКОЙ КУЛЬТУРЫ", NOVGOROD)

    def test_collective_in_ukaz(self):
        coll = [r for r in self.recs if r.get("kind") == "collective"]
        self.assertEqual(len(coll), 1)
        self.assertIn("ОРДЕНОМ ПОЧЕТА", coll[0]["award"])
        self.assertIn("радиовещательная сеть", coll[0]["position_org"])
        self.assertIsNone(region_of(coll[0]))


# ═══════════════════════════════════════════════════════════════════════
# Указ № 597 от 24.08.2026
# ═══════════════════════════════════════════════════════════════════════
class TestUkaz597(Base):
    @classmethod
    def setUpClass(cls):
        cls.recs = parse_fixture("ukaz_597_2026-08-24.txt", "597", "24.08.2026")

    def test_family_awards(self):
        self.check(self.recs, "Буравовой", "МАТЬ-ГЕРОИНЯ", None)
        self.check(self.recs, "Моршнева", "РОДИТЕЛЬСКАЯ СЛАВА", ARKH)
        self.check(self.recs, "Моршневу", "РОДИТЕЛЬСКАЯ СЛАВА", ARKH)
        rec = self.check(self.recs, "Казакова", "РОДИТЕЛЬСКАЯ СЛАВА", VOLOGDA)
        self.assertIn("МЕДАЛЬЮ", rec["award"])

    def test_senators(self):
        self.check(self.recs, "Кондратенко", "ОРДЕНОМ ДРУЖБЫ", None)
        self.check(self.recs, "Писареву", "ОРДЕНОМ ДРУЖБЫ", NOVGOROD)

    def test_moscow_region_collective_not_szfo(self):
        coll = [r for r in self.recs if r.get("kind") == "collective"]
        self.assertEqual(len(coll), 1)
        self.assertIsNone(region_of(coll[0]))

    def test_regions_by_cities_and_adjectives(self):
        self.check(self.recs, "Ермолаева", "II СТЕПЕНИ", KALININGRAD)
        self.check(self.recs, "Парамонова", "II СТЕПЕНИ", PSKOV)

    def test_veterinary(self):
        self.check(self.recs, "Ануфриевой", "ВЕТЕРИНАРНЫЙ", None)
        self.check(self.recs, "Беляковой", "ВЕТЕРИНАРНЫЙ", KOMI)
        self.check(self.recs, "Новиковой", "ВЕТЕРИНАРНЫЙ", KALININGRAD)


# ═══════════════════════════════════════════════════════════════════════
# Точечные регрессии
# ═══════════════════════════════════════════════════════════════════════
class TestPointRegressions(Base):
    def test_kuzmina_local_government(self):
        # Регресс 04.08: была «ЗАСЛУЖЕННЫЙ АРТИСТ»
        recs = parse_fixture("ukaz_548_2026-08-04.txt", "548", "04.08.2026")
        self.check(recs, "Кузьминой", "МЕСТНОГО САМОУПРАВЛЕНИЯ", KALININGRAD)
        self.check(recs, "Ивановой", "ЗАСЛУЖЕННЫЙ АРТИСТ", None)

    def test_zinina_intensive_is_not_inta(self):
        # Регресс 18.09: «интенсивным» ловилось как город Инта (Коми)
        recs = parse_fixture("ukaz_667_2026-09-18.txt", "667", "18.09.2026")
        self.check(recs, "Зининой", "ЗАСЛУЖЕННЫЙ ВРАЧ", None)

    def test_old_raw_text_without_page_marks(self):
        text = ('"ЗАСЛУЖЕННЫЙ ВРАЧ РОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
                'ПЕТРОВУ Ивану Ивановичу - врачу больницы, город Санкт-Петербург\n')
        recs = g.parse_awardees(text, {"number": "1", "date": "01.01.2026", "eo": "x"})
        self.assertEqual(len(recs), 1)
        self.assertIsNone(recs[0]["page"])
        self.assertEqual(region_of(recs[0]), SPB)


class TestUkaz705(Base):
    """Регресс 29.09.2026: штрих-код в должности, «П СТЕПЕНИ», ведущее тире."""

    def test_fokina_and_degree(self):
        text = "\n".join([
            "Наградить:",
            "ОРДЕНОМ \"РОДИТЕЛЬСКАЯ СЛАВА\"",
            "ФОКИНА Виталия Валерьевича, Республика Карелия",
            "ФОКИНУ Анну Сергеевну, Республика Карелия. О 2 100088 ПЕЙ,",
            "<<<PAGE>>>",
            "2",
            "МЕДАЛЬЮ ОРДЕНА \"ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ\"",
            "П СТЕПЕНИ",
            "ЖАРКОВА Александра Вячеславовича - председателя комитета",
            "по здравоохранению Ленинградской области",
            "СЕДОВА Дениса Станиславовича",
            "— вице-губернатора Ленинградской области.",
        ]).replace(PAGE_MARK, "\f")
        recs = g.parse_awardees(text, {"number": "705", "date": "29.09.2026", "eo": "x"})
        fok = self.check(recs, "Фокину", "РОДИТЕЛЬСКАЯ СЛАВА", "Республика Карелия", page=1)
        self.assertEqual(fok["position_org"], "Республика Карелия.")
        zh = self.check(recs, "Жаркова", "II СТЕПЕНИ", "Ленинградская область", page=2)
        self.assertNotIn(" П СТЕПЕНИ", zh["award"])
        sed = find(recs, "Седова")
        self.assertTrue(sed["position_org"].startswith("вице-губернатора"), sed["position_org"])


class TestUkaz736(Base):
    """Регресс 15.10.2026 (реальный OCR-текст указа № 736)."""

    @classmethod
    def setUpClass(cls):
        cls.recs = parse_fixture("ukaz_736_2026-10-15.txt", "736", "15.10.2026")

    def test_kaluga_is_not_luga(self):
        # «Ка-лужской епархии» ловилось как Лужский район Ленинградской области
        self.check(self.recs, "Ильину", "ОРДЕНОМ ПОЧЕТА", None, page=1)

    def test_header_not_glued_to_previous_record(self):
        # Заголовок медали прилипал к должности Петькиной, и её группа
        # получала награду предыдущего раздела («ОРДЕНОМ ДРУЖБЫ»)
        rec = self.check(self.recs, "Петькину", "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ", None, page=3)
        self.assertTrue(rec["award"].endswith("I СТЕПЕНИ") and "II" not in rec["award"], rec["award"])
        self.assertNotIn("МЕДАЛЬЮ", rec["position_org"])
        self.assertTrue(rec["position_org"].endswith("передающий центр\"."), rec["position_org"])
        for fio in ("Кузина", "Оболонкину"):
            self.check(self.recs, fio, "I СТЕПЕНИ", None)
        self.check(self.recs, "Малявко", "ОРДЕНОМ ДРУЖБЫ", None)
        self.assertNotIn("МЕДАЛЬЮ", find(self.recs, "Малявко")["position_org"])

    def test_ocr_degrees(self):
        self.assertTrue(find(self.recs, "Раева")["award"].endswith(" II СТЕПЕНИ"))      # «П»
        self.assertTrue(find(self.recs, "Графееву")["award"].endswith(" II СТЕПЕНИ"))
        self.assertEqual(g.normalize_award('ОРДЕНОМ "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ" ГУ СТЕПЕНИ'),
                         'ОРДЕНОМ "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ" IV СТЕПЕНИ')
        self.assertEqual(g.normalize_award('МЕДАЛЬЮ ОРДЕНА"ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ" Ш СТЕПЕНИ'),
                         'МЕДАЛЬЮ ОРДЕНА "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ" III СТЕПЕНИ')
        self.assertEqual(g.normalize_award('ОРДЕНОМ "РОДИТЕЛЬСКАЯ СЛАВА"'),
                         'ОРДЕНОМ "РОДИТЕЛЬСКАЯ СЛАВА"')


class TestAuditOctober(Base):
    """Пробелы, найденные аудитом архива 20.10.2026 (реальные тексты указов)."""

    def test_city_titles_ukhta(self):
        # Указ № 640: «Город трудовой доблести» 12 городам, среди них Ухта (Коми)
        recs = parse_fixture("ukaz_640_2026-09-05_goroda.txt", "640", "05.09.2026")
        cities = [r for r in recs if r["kind"] == "city"]
        self.assertEqual(len(cities), 12, [c["fio"] for c in cities])
        ukhta = self.check(recs, "г. Ухте", "Город трудовой доблести", KOMI)
        self.assertEqual(ukhta["kind"], "city")
        self.assertEqual([c["fio"] for c in cities if region_of(c)], ["г. Ухте"])
        self.assertIn("г. Вятские Поляны", [c["fio"] for c in cities])

    def test_single_person_paragraph_decree(self):
        # Указ № 670: ФИО внутри абзаца, а не с начала строки
        recs = parse_fixture("ukaz_670_2026-09-19_abzac.txt", "670", "19.09.2026")
        self.assertEqual(len(recs), 1)
        rec = self.check(recs, "Астанину Елену Викторовну", "ОРДЕНОМ МУЖЕСТВА", None)
        self.assertIn("Запорожской области", rec["position_org"])

    def test_dash_inside_fio(self):
        recs = parse_fixture("fio_anomalies_2026.txt", "597", "24.08.2026")
        rec = find(recs, "Зиннурова")
        self.assertEqual(rec["fio"], "Зиннурова Ирека Хайдаровича")
        self.assertIn("ОРДЕНОМ ПОЧЕТА", rec["award"])

    def test_bracket_before_patronymic(self):
        # Регресс 02.11 (№ 415-рп): «ПАРХОМУК Татьяне (Сергеевне - …»
        text = ("объявить благодарность Президента Российской Федерации:\n"
                "ПАРХОМУК Татьяне (Сергеевне - главному специалисту\n"
                "сектора отдела, Воронежская область\n")
        recs = g.parse_awardees(text, {"number": "415-рп", "date": "02.11.2026", "eo": "x"})
        self.assertEqual([r["fio"] for r in recs], ["Пархомук Татьяне Сергеевне"])
        self.assertTrue(recs[0]["position_org"].startswith("главному специалисту"))

    def test_abbreviation_line_is_not_fio(self):
        recs = parse_fixture("fio_anomalies_2026.txt", "597", "24.08.2026")
        self.assertFalse([r for r in recs if r["fio"].startswith("Мгимо")])
        rec = find(recs, "Демакову")
        self.assertIn("МГИМО Одинцовского филиала", rec["position_org"])
        self.assertTrue(rec["position_org"].endswith("Московская область"), rec["position_org"])

    def test_real_two_word_fio_still_parsed(self):
        text = '"ЗАСЛУЖЕННЫЙ ВРАЧ РОССИЙСКОЙ ФЕДЕРАЦИИ"\nКИМ Анна - врачу больницы, город Санкт-Петербург\n'
        recs = g.parse_awardees(text, {"number": "1", "date": "01.01.2026", "eo": "x"})
        self.assertEqual([r["fio"] for r in recs], ["Ким Анна"])

    def test_city_rendered_with_badge(self):
        html = g.render_fio({"kind": "city", "fio": "г. Ухте"})
        self.assertIn("г. Ухте", html)
        self.assertIn("населённый пункт", html)


class TestRasporyazhenie394(Base):
    """Регресс 23.10.2026: «филиала …» не отделялся от предыдущего коллектива."""

    def test_filial_is_separate_collective(self):
        recs = parse_fixture("rp_394_2026-10-23_kollektivy.txt", "394-рп", "23.10.2026")
        coll = [r for r in recs if r["kind"] == "collective"]
        self.assertEqual(len(coll), 3, [c["position_org"][:60] for c in coll])
        rostov = next(c for c in coll if "РИНХ" in c["position_org"])
        self.assertNotIn("Мурман", rostov["position_org"])
        self.assertIsNone(region_of(rostov))
        murm = next(c for c in coll if "Мурманский арктический" in c["position_org"])
        self.assertTrue(murm["position_org"].startswith("филиала"))
        self.assertEqual(region_of(murm), "Мурманская область")
        self.assertEqual(murm["award"], g.BLAGODARNOST_AWARD)
        self.check(recs, "Коробцу", "благодарность", None)


class TestDashAfterSurname(Base):
    """Регресс 29.09 (№ 705): «МИНАЕВА — Александра Григорьевича» склеивался с
    предыдущей записью, и депутат ЗакС Ленинградской области получал «город Москва»."""

    def test_records_not_glued(self):
        recs = parse_fixture("ukaz_705_2026-09-29_tire.txt", "705", "29.09.2026")
        self.assertEqual([r["fio"] for r in recs],
                         ["Мачинского Сергея Александровича", "Минаева Александра Григорьевича"])
        mach = self.check(recs, "Мачинского", "II СТЕПЕНИ", "Ленинградская область")
        self.assertNotIn("Москва", mach["position_org"])
        self.check(recs, "Минаева", "II СТЕПЕНИ", None)


class TestFullPositionShown(unittest.TestCase):
    def test_long_position_not_truncated(self):
        # Регресс 22.10: должность Любимцева обрезалась на 260 символах
        pos = ("ведущему специалисту " + "по обеспечению сохранности объектов " * 8 +
               '"Кижи", Республика Карелия')
        p = {"fio": "Любимцеву Александру Юрьевичу", "position_org": pos, "kind": "person",
             "decree": {"number": "761", "date": "22.10.2026", "eo": "x"}}
        data = {"date": "2026-10-22", "stats": {"documents": 1, "awarding": 1, "awardees": 1, "szfo": 1},
                "regions": [{"name": "Республика Карелия", "count": 1,
                             "awards": [{"title": "ОРДЕНОМ", "people": [p]}]}]}
        self.assertGreater(len(pos), 260)
        self.assertIn('&quot;Кижи&quot;, Республика Карелия', g.render_report_html(data))
        html = g.render_region_html("Республика Карелия", [{**p, "award": "ОРДЕНОМ", "iso_date": "2026-10-22"}],
                                    {"Республика Карелия": 1})
        self.assertIn('&quot;Кижи&quot;, Республика Карелия', html)


class TestHeroTitles(Base):
    """Регресс 10.11: «ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ» (без кавычек) не считалось
    наградой — Эйфман, Костин, Зубков (все — Санкт-Петербург) терялись целиком."""

    @classmethod
    def setUpClass(cls):
        cls.recs = parse_fixture("geroi_2026.txt", "476", "09.07.2026")

    def test_hero_of_labour_spb(self):
        self.check(self.recs, "Эйфману", "Звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ", SPB)
        self.check(self.recs, "Костину", "Звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ", SPB)

    def test_hero_of_russia(self):
        rec = self.check(self.recs, "Пескову", "Звание ГЕРОЯ РОССИЙСКОЙ ФЕДЕРАЦИИ", None)
        self.assertNotIn("ТРУДА", rec["award"])

    def test_dash_without_patronymic(self):
        rec = self.check(self.recs, "Калимуллина Рафика", "ОРДЕНОМ ПОЧЕТА", None)
        self.assertTrue(rec["position_org"].startswith("испытателя"), rec["position_org"])

    def test_double_name_with_dash(self):
        text = "ОРДЕНОМ ПОЧЕТА\nМОНГУША —Хонук-оола  Доржуевича  - председателя Совета, Республика Тыва\n"
        (rec,) = g.parse_awardees(text, {"number": "736", "date": "15.10.2026", "eo": "x"})
        self.assertEqual(rec["fio"], "Монгуша Хонук-оола Доржуевича")

    def test_awarding_classifier(self):
        yes = ['Указ "О присвоении звания Героя Российской Федерации"',
               'Указ "О награждении государственными наградами Российской Федерации"',
               'Распоряжение "О поощрении"', 'Указ "О присвоении почетного звания"']
        no = ['Федеральный закон № 191-ФЗ "О ратификации Соглашения ... о поощрении и взаимной защите инвестиций"',
              'Указ "О Совете при Президенте Российской Федерации"']
        for name in yes:
            self.assertTrue(g.is_awarding({"complexName": name}), name)
        for name in no:
            self.assertFalse(g.is_awarding({"complexName": name}), name)


class TestDegreesAndHeaders(unittest.TestCase):
    """Аудит 10.11: искажённые OCR степени, сроки службы, перенос заголовка."""
    MED = 'МЕДАЛЬЮ ОРДЕНА "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ"'
    ORD = 'ОРДЕНОМ "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ"'
    ZNAK = 'ЗНАКОМ ОТЛИЧИЯ "ЗА БЕЗУПРЕЧНУЮ СЛУЖБУ"'

    def award_of(self, header, degree_line):
        text = f"{header}\n{degree_line}\nИВАНОВА Ивана Ивановича - директора, город Москва\n"
        (rec,) = g.parse_awardees(text, {"number": "1", "date": "01.01.2026", "eo": "x"})
        return rec["award"]

    def test_medal_degrees(self):
        for line, deg in [("П СТЕПЕНИ", "II"), ("ПП СТЕПЕНИ", "II"), ("ИП СТЕПЕНИ", "II"),
                          ("И СТЕПЕНИ.", "II"), ("П СТЕНЕНИ", "II"), ("Г СТЕПЕНИ", "I"),
                          ("ГСТЕПЕНИ", "I"), ("ТСТЕПЕНИ", "I"), ("ТГ СТЕПЕНИ", "I"), ("{Г СТЕПЕНИ", "I")]:
            with self.subTest(line=line):
                self.assertEqual(self.award_of(self.MED, line), f"{self.MED} {deg} СТЕПЕНИ")

    def test_order_degrees(self):
        self.assertEqual(self.award_of(self.ORD, "ГУ СТЕПЕНИ"), f"{self.ORD} IV СТЕПЕНИ")
        self.assertEqual(self.award_of(self.ORD, "Ш СТЕПЕНИ"), f"{self.ORD} III СТЕПЕНИ")
        # у ордена четыре степени — «ТГ» однозначно не расшифровать, не угадываем
        self.assertIn("степень не распознана", self.award_of(self.ORD, "ТГ СТЕПЕНИ"))

    def test_service_years(self):
        self.assertEqual(self.award_of(self.ZNAK, "ХХХ ЛЕТ"), f"{self.ZNAK} XXX ЛЕТ")   # русские «Х»
        self.assertEqual(self.award_of(self.ZNAK, "ХХУ ЛЕТ"), f"{self.ZNAK} XXV ЛЕТ")
        self.assertEqual(self.award_of(self.ZNAK, "ХХ ЛЕТ"), f"{self.ZNAK} XX ЛЕТ")
        self.assertIn("срок не распознан", self.award_of(self.ZNAK, "СЛЕТ"))

    def test_header_continues_on_next_line(self):
        text = ('МЕДАЛЬЮ "ЗА ОТЛИЧИЕ В ОХРАНЕ\nОБЩЕСТВЕННОГО ПОРЯДКА"\n'
                "ЯЛУНИНА Алексея Владимировича - руководителя аппарата, город Москва\n")
        (rec,) = g.parse_awardees(text, {"number": "1", "date": "01.01.2026", "eo": "x"})
        self.assertEqual(rec["award"], 'МЕДАЛЬЮ "ЗА ОТЛИЧИЕ В ОХРАНЕ ОБЩЕСТВЕННОГО ПОРЯДКА"')

    def test_split_word_and_cosmonaut(self):
        text = ('"ЗАСЛУЖЕННЫЙ ВРАЧ РОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
                "ПЕТРОВУ Петру Петровичу - врачу, город Москва\n"
                '"ЗАСЛУ ЖЕННЫЙ ДЕЯТЕЛЬ НАУКИ\nРОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
                "ЗАЛЕТАЕВУ Дмитрию Владимировичу - доктору биологических наук, город Москва\n"
                "Присвоить почетное звание\n"
                '"ЛЕТЧИК-КОСМОНАВТ РОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
                "ПЕСКОВУ Кириллу Александровичу - космонавту-испытателю, Московская область\n")
        recs = {r["fio"].split()[0]: r["award"] for r in
                g.parse_awardees(text, {"number": "1", "date": "01.01.2026", "eo": "x"})}
        self.assertEqual(recs["Залетаеву"], "ЗАСЛУЖЕННЫЙ ДЕЯТЕЛЬ НАУКИ РОССИЙСКОЙ ФЕДЕРАЦИИ")
        self.assertEqual(recs["Пескову"], "ЛЕТЧИК-КОСМОНАВТ РОССИЙСКОЙ ФЕДЕРАЦИИ")


# ═══════════════════════════════════════════════════════════════════════
# Матчер регионов
# ═══════════════════════════════════════════════════════════════════════
class TestRegionMatcher(unittest.TestCase):
    CASES = [
        # Ложные срабатывания — не СЗФО
        ('главному врачу "Новосибирская психиатрическая больница с интенсивным наблюдением"', None),
        ("работник интернет-провайдера в Москве", None),
        ("сотрудник интерната, Оренбургская область", None),
        ("Новосибирская область.", None),
        ("Волгоградская область.", None),
        ("Карасунского района города Краснодара.", None),
        ("Чрезвычайного и Полномочного Посла Российской Федерации в Монголии.", None),
        ("Кировский областной перинатальный центр", None),
        ("работал в сосновом бору", None),
        ("на заливных лугах", None),
        # Совпадения внутри слова (аудит архива 20.10.2026)
        ("монастыря в городе Малоярославце Калужской епархии", None),
        ('"Калужский областной радиотелевизионный передающий центр"', None),
        ("оказание услуги населению, город Москва", None),
        ("заведующей отделением, Ахмед-Гаджиевне", None),
        ('АО "Балтийская Стивидорная Компания", город Москва', None),
        ("Балтийский государственный технический университет, город Москва", None),
        # …и настоящие города продолжают ловиться
        ("работник Невельского района", PSKOV),
        ("житель Вельска", ARKH),
        ("житель г. Луга", "Ленинградская область"),
        ("работник Лужского района", "Ленинградская область"),
        ("военнослужащий, город Балтийск", KALININGRAD),
        ("администрация Балтийского городского округа", KALININGRAD),
        ("ЗАТО Гаджиево", "Мурманская область"),
        ("сотрудник Тихвинского района", "Ленинградская область"),
        ("работник г. Сосновый Бор", "Ленинградская область"),
        # СЗФО
        ("врач ГБУЗ Республики Коми", KOMI),
        ("работник Сыктывкарской больницы", KOMI),
        ("житель Инты", KOMI),
        ("сотрудник Интинского района", KOMI),
        ("врач Ухтинской городской больницы", KOMI),
        ("шахтёр Воркуты", KOMI),
        ("судостроитель Северодвинска", ARKH),
        ("оленевод Нарьян-Мара", ARKH),
        ("металлург Череповца", VOLOGDA),
        ("работник г. Сосновый Бор Ленинградской области", "Ленинградская область"),
        ("врач Великолукской больницы", PSKOV),
        ("педагог Петрозаводска", "Республика Карелия"),
        ("работник Кронштадта", SPB),
        ("фельдшер Новгородской подстанции скорой помощи", NOVGOROD),
        ("сотрудник Мурманского морского порта", "Мурманская область"),
        ("работник ГОУ г. Кировск Мурманской области", "Мурманская область"),
    ]

    def test_cases(self):
        for text, expected in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(g.match_region(text), expected)


# ═══════════════════════════════════════════════════════════════════════
# Ссылка на первоисточник и рендер
# ═══════════════════════════════════════════════════════════════════════
class TestSourceLinks(unittest.TestCase):
    def test_source_url_with_page(self):
        url = g.source_url({"eo": "0001202608240015"}, 16)
        self.assertEqual(url, "http://publication.pravo.gov.ru/file/pdf"
                              "?eoNumber=0001202608240015#page=16")

    def test_source_url_without_page_or_eo(self):
        self.assertTrue(g.source_url({"eo": "0001"}).endswith("eoNumber=0001"))
        self.assertIsNone(g.source_url({}))
        self.assertIsNone(g.source_url({"eo": "?"}))

    def test_decree_kind(self):
        self.assertEqual(g.decree_kind("316-рп"), "Распоряжение")
        self.assertEqual(g.decree_kind("597"), "Указ")

    def test_decree_line_html(self):
        html = g.render_decree_line({"decree": {"number": "316-рп", "date": "24.08.2026",
                                                "eo": "0001202608240015"}, "page": 16})
        self.assertIn("Распоряжение № 316-рп от 24.08.2026", html)
        self.assertIn("#page=16", html)
        self.assertIn("стр. 16", html)


class TestEndToEnd(unittest.TestCase):
    """Пересборка из raw_texts (как делает --rebuild) и рендер HTML."""

    def test_rebuild_and_render(self):
        text = load_fixture("rp_316_2026-08-24.txt")
        data = {
            "date": "2026-08-24",
            "stats": {"documents": 20, "awarding": 1, "awardees": 0, "szfo": 0},
            "raw_texts": {"0001202608240015": {"number": "316-рп", "date": "24.08.2026",
                                               "text": text}},
        }
        result = g.rebuild_report_from_json(data)
        spb = next(r for r in result["regions"] if r["name"] == SPB)
        people = [p for a in spb["awards"] for p in a["people"]]
        self.assertTrue(any(p.get("kind") == "collective" and "ЛЭТИ" in p["position_org"]
                            for p in people), "ЛЭТИ нет в Санкт-Петербурге")

        html = g.render_report_html(result)
        self.assertIn("PDF-оригинал", html)
        self.assertIn("организация", html)
        self.assertIn("Распоряжение № 316-рп", html)
        self.assertIn("eoNumber=0001202608240015#page=", html)


# ═══════════════════════════════════════════════════════════════════════
# Обрезка «мусора» в конце должности и автодогон пропусков
# ═══════════════════════════════════════════════════════════════════════
class TestTailCleanup(unittest.TestCase):
    def test_barcode_noise_removed(self):
        # Регресс 24.08: «Архангельская область ИИ 088 70500» (штрих-код стр. 1)
        self.assertEqual(g.trim_by_markers("Архангельская область ИИ 088 70500"),
                         "Архангельская область")
        self.assertEqual(g.trim_by_markers("Омская область 2 100088 70500 7"),
                         "Омская область")

    def test_signature_removed(self):
        # Регресс 24.08: подпись «В.Путин 24 августа 2026 года № 316-рп» у Храброй
        s = ("учителю муниципального общеобразовательного учреждения средней "
             "общеобразовательной школы № 2 имени Н.И.Ковалева города Невеля "
             "Псковской области. В.Путин 24 августа 2026 года № 316-рп")
        out = g.trim_by_markers(s)
        self.assertNotIn("Путин", out)
        self.assertTrue(out.endswith("Псковской области."), out)

    def test_barcode_noise_variants(self):
        # Регресс 29.09 (Указ № 705): «Республика Карелия. О 2 100088 ПЕЙ,» у Фокиной
        self.assertEqual(g.trim_by_markers("Республика Карелия. О 2 100088 ПЕЙ,"),
                         "Республика Карелия.")
        self.assertEqual(g.trim_by_markers("Псковская область 2 1ОО088 70500"),
                         "Псковская область")
        self.assertEqual(g.trim_by_markers("Республика Коми. 2 100088 70500 7 |"),
                         "Республика Коми.")

    def test_single_letter_tail_removed(self):
        # Регресс: «…"Петербург-концерт" И», «…Калининградская область И»
        self.assertEqual(g.trim_by_markers('учреждения культуры "Петербург-концерт" И'),
                         'учреждения культуры "Петербург-концерт"')
        self.assertEqual(g.trim_by_markers("база\", Калининградская область И"),
                         "база\", Калининградская область")
        s = "музей имени А.С. Пушкина"
        self.assertEqual(g.trim_by_markers(s), s)

    def test_roman_numerals_in_org_names(self):
        # Регресс 09.11: «Санкт-Петербургский горный университет императрицы Екатерины П»
        self.assertEqual(g.fix_ocr_roman('университет императрицы Екатерины П"'),
                         'университет императрицы Екатерины II"')
        self.assertEqual(g.fix_ocr_roman("лицей имени Петра Ш, город Москва"),
                         "лицей имени Петра III, город Москва")
        for s in ("школа имени П.М.Спирихина", "имени Г.В.Плеханова", "больница № 1",
                  "станции Карталы Г Южно-Уральской", "ПАО \"Сбербанк\""):
            self.assertEqual(g.fix_ocr_roman(s), s)
        text = ('"ЗАСЛУЖЕННЫЙ РАБОТНИК ФИЗИЧЕСКОЙ КУЛЬТУРЫ РОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
                "РУДЕНКО Геннадию Викторовичу - заведующему кафедрой физического\n"
                "воспитания федерального государственного бюджетного образовательного\n"
                "учреждения высшего образования \"Санкт-Петербургский горный\n"
                "университет императрицы Екатерины П\"\n")
        (rec,) = g.parse_awardees(text, {"number": "1", "date": "09.11.2026", "eo": "x"})
        self.assertTrue(rec["position_org"].endswith('Екатерины II"'), rec["position_org"])
        self.assertEqual(g.match_region(rec["position_org"]), SPB)

    def test_numbers_that_are_not_barcode_kept(self):
        for s in ["учителю муниципального учреждения \"Гимназия № 3\", Новгородская область",
                  "врачу \"Городская поликлиника № 115\"",
                  "директору школы № 10520",
                  "Республика Коми."]:
            self.assertEqual(g.trim_by_markers(s), s)

    def test_school_number_kept(self):
        s = "учителю муниципального учреждения \"Средняя школа № 10\", Смоленская область"
        self.assertEqual(g.trim_by_markers(s), s)


class TestMissingDates(unittest.TestCase):
    def setUp(self):
        import json, tempfile
        from datetime import date, timedelta
        self.json, self.date, self.td = json, date, timedelta
        self.tmp = tempfile.TemporaryDirectory()
        self._orig = g.INDEX_JSON
        g.INDEX_JSON = Path(self.tmp.name) / "index.json"
        self.yest = g.msk_today() - timedelta(days=1)

    def tearDown(self):
        g.INDEX_JSON = self._orig
        self.tmp.cleanup()

    def make_index(self, isos):
        rep = [{"date": d, "stats": {"documents": 0, "awarding": 0, "awardees": 0, "szfo": 0}}
               for d in isos]
        g.INDEX_JSON.write_text(self.json.dumps({"reports": rep}), encoding="utf-8")

    def day(self, n):
        return (self.yest - self.td(days=n)).isoformat()

    def test_gap_in_the_middle_is_found(self):
        # Регресс: 26.08 пропущен, 25.08 и 27.08+ есть — автодогон дыру не видел
        self.make_index([self.day(n) for n in range(0, 10) if n != 5])
        self.assertEqual(g.compute_missing_dates(), [self.day(5)])

    def test_tail_gap(self):
        self.make_index([self.day(3)])
        self.assertEqual(g.compute_missing_dates(), [self.day(2), self.day(1), self.day(0)])

    def test_nothing_missing(self):
        self.make_index([self.day(n) for n in range(0, 5)])
        self.assertEqual(g.compute_missing_dates(), [])

    def test_limit(self):
        self.make_index([self.day(30)])
        self.assertEqual(len(g.compute_missing_dates(max_dates=14)), 14)

    def test_needs_run_flag_for_actions(self):
        import io, os, contextlib
        from unittest import mock
        out_file = Path(self.tmp.name) / "gh_output"
        for days, expected in ((range(0, 5), "needed=false"), ([3], "needed=true")):
            self.make_index([self.day(n) for n in days])
            out_file.write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(out_file)}), \
                 mock.patch("sys.argv", ["generate.py", "--needs-run"]), \
                 contextlib.redirect_stdout(io.StringIO()):
                g.main()
            self.assertEqual(out_file.read_text(encoding="utf-8").strip(), expected)

    def test_yesterday_is_moscow_time(self):
        from datetime import datetime as dt
        from unittest import mock
        # 22:30 UTC 4 ноября = 01:30 МСК 5 ноября → «вчера» = 4 ноября
        with mock.patch.object(g, "datetime") as fake:
            fake.utcnow.return_value = dt(2026, 11, 4, 22, 30)
            self.assertEqual(g.msk_today().isoformat(), "2026-11-05")
            g.INDEX_JSON.write_text(self.json.dumps({"reports": [
                {"date": "2026-11-03", "stats": {"documents": 0, "awarding": 0, "awardees": 0, "szfo": 0}}]}),
                encoding="utf-8")
            self.assertEqual(g.compute_missing_dates(), ["2026-11-04"])

    def test_evening_run_waits_for_midnight(self):
        from datetime import datetime as dt
        from unittest import mock
        self.make_index(["2026-11-03"])
        slept = []
        # 19:30 МСК 4 ноября: 4 ноября ещё идёт → ждём до 00:12, потом обрабатываем 4 ноября
        times = [dt(2026, 11, 4, 16, 30)] + [dt(2026, 11, 4, 21, 12)] * 5
        with mock.patch.object(g, "datetime", wraps=dt) as fake:
            fake.utcnow.side_effect = times
            fake.combine = dt.combine; fake.min = dt.min
            self.assertTrue(g.wait_for_midnight(sleep=slept.append))
        self.assertEqual(slept, [4 * 3600 + 42 * 60])

    def test_daytime_run_does_not_wait(self):
        from datetime import datetime as dt
        from unittest import mock
        slept = []
        with mock.patch.object(g, "datetime", wraps=dt) as fake:
            fake.utcnow.return_value = dt(2026, 11, 4, 10, 0)     # 13:00 МСК
            self.assertFalse(g.wait_for_midnight(sleep=slept.append))
        self.assertEqual(slept, [])

    def test_empty_or_broken_index(self):
        g.INDEX_JSON.write_text("не json", encoding="utf-8")
        self.assertEqual(g.compute_missing_dates(), [self.yest.isoformat()])


class TestMonthGroups(unittest.TestCase):
    def test_grouping_and_summary(self):
        mk = lambda d, aw, sz: {"date": d, "stats": {"documents": 1, "awarding": aw,
                                                     "awardees": sz, "szfo": sz}}
        entries = [mk("2026-10-02", 1, 5), mk("2026-10-01", 0, 0),
                   mk("2026-09-30", 0, 0), mk("2026-09-29", 1, 0)]
        html = g.render_month_groups(entries)
        self.assertEqual(html.count('<details class="month"'), 2)
        self.assertIn('data-month="2026-10" open', html)       # свежий месяц раскрыт
        self.assertNotIn('data-month="2026-09" open', html)
        self.assertIn("Октябрь 2026", html)
        self.assertIn("<b>2</b> дня", html)
        self.assertIn("<b>5</b> из СЗФО", html)
        self.assertIn('class="szfo"', html)                     # точка дня с СЗФО
        self.assertIn('class="award"', html)                    # указ без СЗФО
        self.assertEqual(html.count('<a class="entry'), 4)

    def test_plural(self):
        self.assertEqual([g._plural(n, "день", "дня", "дней") for n in (1, 2, 5, 11, 21, 22)],
                         ["день", "дня", "дней", "дней", "день", "дня"])


class TestSubscribeButton(unittest.TestCase):
    def html(self, url):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"SUBSCRIBE_URL": url}):
            return g.render_index_html({"reports": [], "updated_at": ""}, {})

    def test_button_shown_with_channel_link(self):
        for url in ("https://t.me/szfo_nagrady", "@szfo_nagrady", "https://t.me/+AbC-123_x"):
            html = self.html(url)
            self.assertIn("Подписаться на уведомления", html, url)
            self.assertIn('href="https://t.me/', html)

    def test_no_button_without_or_with_bad_link(self):
        for url in ("", "https://evil.example.com/x", 'https://t.me/x" onclick="alert(1)'):
            self.assertNotIn("subscribe-btn\" href", self.html(url), url)
            self.assertNotIn("Подписаться на уведомления", self.html(url), url)


# ═══════════════════════════════════════════════════════════════════════
# Чек-ревью 17.11.2026: мусор OCR перед отчеством, организации в кавычках,
# звание Героя в одной строке с «присвоить»
# ═══════════════════════════════════════════════════════════════════════
class TestReview1117(Base):
    REF = {"number": "1", "date": "2026-11-17", "eo": "0000000000000000"}

    def parse(self, text):
        return g.parse_awardees(text, self.REF)

    def test_noisy_patronymic(self):
        recs = self.parse(
            'Присвоить почетное звание\n"ЗАСЛУЖЕННЫЙ АРТИСТ РОССИЙСКОЙ ФЕДЕРАЦИИ"\n'
            'РОМАНОВУ Олегу’ — Юрьевичу  - художественному руководителю оркестра\n\n'
            'МАЛАЯНУ Рубену ОЭдуардовичу - начальнику отдела\n\n'
            'ЗАНИНОЙ Елене Г еннадьевне - учителю школы\n\n'
            'НАЗАРОВУ Дмитрию ФОлеговичу - инженеру\n')
        fios = [r["fio"] for r in recs]
        for fio in ("Романову Олегу Юрьевичу", "Малаяну Рубену Эдуардовичу",
                    "Заниной Елене Геннадьевне", "Назарову Дмитрию Олеговичу"):
            self.assertIn(fio, fios)
        self.assertEqual(len(recs), 4, fios)

    def test_org_name_in_quotes_is_not_a_person(self):
        recs = self.parse(
            'наградить медалью ордена "ЗА ЗАСЛУГИ ПЕРЕД ОТЕЧЕСТВОМ" II степени\n'
            'ДМИТРИЕВУ Ирину Алексеевну - руководителю выставочных\n'
            'проектов общества с ограниченной ответственностью "НЕГУС\n'
            'ЭКСПО Интернэшнл", город Москва\n\n'
            'ЗЕМЛЯКОВА Андрея Николаевича - мастера участка\n')
        self.assertEqual([r["fio"] for r in recs],
                         ["Дмитриеву Ирину Алексеевну", "Землякова Андрея Николаевича"])
        self.assertIn("ЭКСПО Интернэшнл", recs[0]["position_org"])

    def test_two_word_name_after_odd_quotes_is_kept(self):
        # «Никулину Денису» без отчества, а у предыдущей записи нечётное число кавычек
        recs = self.parse(
            'объявить благодарность Президента Российской Федерации\n'
            'НЕКРАСОВУ Алексею Александровичу - главному инженеру\n'
            'общества с ограниченной ответственностью "“Дорстройинвест",\n'
            'Иркутская область\n\n'
            'НИКУЛИНУ Денису - заместителю начальника участка\n'
            'акционерного общества "Многовершинное", Хабаровский край\n')
        self.assertEqual([r["fio"] for r in recs],
                         ["Некрасову Алексею Александровичу", "Никулину Денису"])

    def test_inline_hero_title(self):
        recs = self.parse(
            'За особые заслуги перед государством\n'
            'присвоить звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ\n'
            'ГИНЦБУРГУ Александру Леонидовичу - научному руководителю\n'
            'центра, город Москва.\n')
        rec = find(recs, "Гинцбургу")
        self.assertEqual(rec["award"], "Звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ")


class TestPositionOcrDash(unittest.TestCase):
    # Actual OCR excerpt from Decree 981, dated 22.12.2026, page 6.
    RAW = ('\f\n' * 5 +
           '"ЗАСЛУЖЕННЫЙ РАБОТНИК ЗДРАВООХРАНЕНИЯ\n'
           'РОССИЙСКОЙ ФЕДЕРАЦИИ"\n\n'
           'ЛЮБОВОЙ — Оксане Юрьевне - главному — врачу\n'
           'государственного автономного учреждения здравоохранения\n'
           'Архангельской области "Архангельская областная клиническая\n\n'
           'стоматологическая поликлиника".\n')
    DECREE = {"number":"981", "date":"22.12.2026", "eo":"0001202612220004"}
    POSITION = ('главному врачу государственного автономного учреждения здравоохранения '
                'Архангельской области "Архангельская областная клиническая стоматологическая поликлиника".')

    def test_actual_decree_981_position(self):
        recs = g.parse_awardees(self.RAW, self.DECREE)
        self.assertEqual(len(recs), 1)
        rec = recs[0]
        self.assertEqual(rec["fio"], "Любовой Оксане Юрьевне")
        self.assertEqual(rec["position_org"], self.POSITION)
        self.assertIn("главному — врачу", rec["raw"])
        self.assertEqual(rec["page"], 6)
        self.assertEqual(region_of(rec), ARKH)

    def test_ocr_dash_in_role_phrases(self):
        for input_text, expected in (
            ("главному — врачу", "главному врачу"),
            ("главного – врача", "главного врача"),
            ("главный - врач", "главный врач"),
            ("Главным—врачом", "Главным врачом"),
            ("главному-врачу", "главному врачу"),
            ("генерального — директора", "генерального директора"),
            ("первому — заместителю", "первому заместителю"),
            ("главному — инженеру", "главному инженеру"),
            ("исполнительному – директору", "исполнительному директору"),
            ("ведущему — специалисту", "ведущему специалисту"),
            ("научному — руководителю", "научному руководителю"),
            ("старшему — научному — сотруднику", "старшему научному сотруднику"),
        ):
            with self.subTest(input_text=input_text):
                self.assertEqual(g.normalize_position_org(input_text), expected)
                self.assertEqual(g.normalize_position_org(expected), expected)

    def test_meaningful_punctuation_and_organization_names_preserved(self):
        for text in (
            "генеральному директору — художественному руководителю театра",
            "заместителя директора - начальника управления",
            "главному врачу — заместителю министра",
            "врачу-терапевту, Санкт-Петербург",
            "вице-губернатору — руководителю аппарата",
            'редактору журнала "Главный — врач"',
            'директору издания «Главный — врач»',
            "заместителя — директора департамента",
            "сотруднику научно-исследовательского института",
        ):
            with self.subTest(text=text):
                self.assertEqual(g.normalize_position_org(text), text)

    def test_saved_ocr_rebuild_and_both_renderers(self):
        data = {"date":"2026-12-22", "generated_at":"2026-12-23T00:30:00Z",
                "stats":{"documents":1,"awarding":1},
                "raw_texts":{self.DECREE["eo"]:{**self.DECREE,"text":self.RAW}}}
        output = g.rebuild_report_from_json(data)
        self.assertEqual(output["raw_texts"], data["raw_texts"])
        person = output["regions"][0]["awards"][0]["people"][0]
        self.assertEqual(person["position_org"], self.POSITION)
        daily = g.render_report_html(output)
        regional = g.render_region_html(ARKH, [{**person,"iso_date":"2026-12-22"}], {ARKH:1})
        for rendered in (daily, regional):
            self.assertIn("главному врачу государственного автономного", rendered)
            self.assertNotIn("главному — врачу", rendered)

    def test_legacy_without_raw_ocr_and_nonmutating_normalization(self):
        rec = {"fio":"Любовой Оксане Юрьевне","position_org":self.POSITION.replace("главному врачу","главному — врачу"),
               "raw":"ЛЮБОВОЙ — Оксане Юрьевне - главному — врачу","award":"Звание","decree":self.DECREE,
               "page":6,"kind":"person"}
        data = {"date":"2026-12-22","stats":{"documents":1,"awarding":1},"all_awardees":[rec]}
        output = g.rebuild_report_from_json(data)
        self.assertEqual(output["stats"]["szfo"], 1)
        self.assertEqual(output["all_awardees"][0]["position_org"], self.POSITION)
        self.assertIn("главному — врачу", rec["position_org"])
        self.assertEqual(output["all_awardees"][0]["raw"], rec["raw"])

    def test_inline_parser_normalizes_position(self):
        text = ('наградить орденом МУЖЕСТВА главного — врача больницы Архангельской области '
                'ИВАНОВА Ивана Ивановича.')
        recs = g.parse_inline_single(text,self.DECREE)
        self.assertEqual(len(recs), 1)
        self.assertIn("главного врача", recs[0]["position_org"])
        self.assertIn("главного — врача", recs[0]["raw"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
