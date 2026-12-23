"""Генератор дайджеста наградных указов СЗФО за один день.

Использование:
    python generate.py                    # за вчера
    python generate.py --date 2026-08-12  # за конкретную дату
    python generate.py --rebuild          # пересобрать всё из reports/*.json без OCR
                                          # (после правки паттернов регионов)

Выход:
    reports/YYYY-MM-DD.html               # отчёт за день (с JS-фильтром по региону)
    reports/YYYY-MM-DD.json               # сырые данные + all_awardees для реюза
    reports/index.json                    # список обработанных дат
    regions/<slug>.html                   # лента награждённых по каждому региону
    index.html                            # главная страница
"""
import argparse
import json
import os
import re
import io
import sys
import time
import html as html_module
import traceback
from datetime import date, timedelta, datetime
from pathlib import Path

import requests
import pdfplumber
from pdf2image import convert_from_bytes
import pytesseract

API_BASE = "http://publication.pravo.gov.ru"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "SZFO-Monitor/1.0 (public monitoring)"})

REPORTS_DIR = Path("reports")
REGIONS_DIR = Path("regions")
INDEX_JSON = REPORTS_DIR / "index.json"
# Итог прогона для шага уведомлений (не коммитится — см. .gitignore)
RUN_SUMMARY = Path("run_summary.json")


def write_run_summary(processed_dates, failed_dates):
    try:
        RUN_SUMMARY.write_text(json.dumps({"processed": processed_dates, "failed": failed_dates},
                                          ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"  ⚠ run_summary.json не записан: {e}", flush=True)


# ═══════════════════════════════════════════════════════════════════════
# КЛАССИФИКАЦИЯ + API
# ═══════════════════════════════════════════════════════════════════════
AWARDING_PATTERNS = [
    re.compile(r"о\s+награждении", re.IGNORECASE),
    # «О присвоении почетного звания…» и «О присвоении звания Героя…»
    re.compile(r"о\s+присвоении\s+(?:поч[её]тн\w+\s+)?звани", re.IGNORECASE),
    re.compile(r"об\s+объявлении\s+благодарности", re.IGNORECASE),
    re.compile(r"о\s+поощрении", re.IGNORECASE),
]


# Не наградные, хотя содержат «о поощрении»: законы о ратификации соглашений
# «о поощрении и взаимной защите инвестиций» (№ 191-ФЗ от 26.06.2026)
NOT_AWARDING = re.compile(r"федеральн\w*\s+закон|ратификац|защит\w*\s+инвестиц", re.IGNORECASE)


def is_awarding(doc):
    name = doc.get("complexName") or doc.get("name") or doc.get("title") or ""
    if NOT_AWARDING.search(name):
        return False
    return any(p.search(name) for p in AWARDING_PATTERNS)


def fetch_documents(date_str):
    all_items, index, total_pages = [], 1, 1
    while index <= total_pages:
        r = SESSION.get(f"{API_BASE}/api/Documents", params={
            "block": "president", "PeriodType": "day", "Date": date_str,
            "PageSize": 100, "Index": index,
        }, timeout=30)
        r.raise_for_status()
        data = r.json()
        items = data.get("items") or data.get("Items") or data.get("documents") or []
        all_items.extend(items)
        total_pages = data.get("pagesTotalCount") or data.get("PagesTotalCount") or 1
        print(f"  стр. {index}/{total_pages}: {len(items)} документов", flush=True)
        index += 1
        if index <= total_pages:
            time.sleep(0.4)
    return all_items


def download_pdf(eo_number):
    r = SESSION.get(f"{API_BASE}/file/pdf", params={"eoNumber": eo_number}, timeout=90)
    r.raise_for_status()
    return r.content


# ═══════════════════════════════════════════════════════════════════════
# OCR
# ═══════════════════════════════════════════════════════════════════════
def ocr_pdf(pdf_bytes):
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            text = "\n\f\n".join(p.extract_text() or "" for p in pdf.pages)
    except Exception:
        text = ""
    if len(text.replace("\f", "").strip()) >= 100:
        print(f"  текстовый слой: {len(text)} симв.", flush=True)
        return text
    print("  OCR (текстового слоя нет)…", flush=True)
    images = convert_from_bytes(pdf_bytes, dpi=250)
    parts = []
    for i, img in enumerate(images, 1):
        t = pytesseract.image_to_string(img, lang="rus")
        parts.append(t)
        print(f"  стр. {i}/{len(images)}: OCR {len(t)} симв.", flush=True)
    # \f между страницами — парсер по нему определяет номер страницы записи
    return "\n\f\n".join(parts)


# ═══════════════════════════════════════════════════════════════════════
# ПАРСЕР НАГРАЖДЁННЫХ
# ═══════════════════════════════════════════════════════════════════════
AWARD_KW = re.compile(
    r'^\s*(ОРДЕНОМ|МЕДАЛЬЮ|ЗНАКОМ|ЗВАНИЕМ|ПОЧЁТНЫМ\s+ЗВАНИЕМ|ПОЧЕТНЫМ\s+ЗВАНИЕМ|БЛАГОДАРНОСТЬ'
    # Высшие звания печатаются без кавычек: «ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ»
    r'|ГЕРОЯ\s+(?:ТРУДА\s+)?РОССИЙСКОЙ\s+ФЕДЕРАЦИИ)'
    r'[А-ЯЁ\s"«»,\-.№()]{0,200}\s*$'
)
AWARD_QT = re.compile(r'^\s*[«"„][А-ЯЁ ,\-.№()IVX]{5,}[»"“]\s*$')

# Whitelist ключевых слов, отличающих заголовок звания от названий
# организаций/партий («ЕДИНАЯ РОССИЯ», «ПОБЕДА», «СИБИРЬ» и т.п.).
# Если содержимое кавычек НЕ содержит ни одного из этих слов — считаем,
# что это не заголовок награды.
AWARD_KEYWORDS_QUOTED = re.compile(
    r'ЗАСЛУЖЕНН|НАРОДН|ПОЧ[ЁЕ]ТН|МАТЬ-ГЕРОИНЯ|РОДИТЕЛЬСК'
    r'|ЗА\s+ЗАСЛУГИ|ЗА\s+СПАСЕНИЕ|ЗА\s+ОТВАГУ|ЗА\s+ТРУДЫ'
    r'|ЗА\s+БЕЗУПРЕЧНУЮ|ЗА\s+БЛАГОДЕЯНИЕ|ЗА\s+НАСТАВНИЧЕСТВО'
    r'|ЗА\s+РАЗВИТИЕ|ЗА\s+ВЕРНОСТЬ|ЗА\s+БОЕВЫЕ'
    r'|ПУШКИНА|ЛУКИ\s+КРЫМСКОГО|ПИРОГОВА|АЛЕКСАНДРА\s+НЕВСКОГО|ДРУЖБЫ'
    r'|СЛАВА|ОТЕЧЕСТВОМ|Л[ЕЁ]ТЧИК-КОСМОНАВТ'
)


def has_award_keyword(text):
    """Есть ли признак звания; OCR рвёт слова пробелом: «ЗАСЛУ ЖЕННЫЙ»."""
    return bool(AWARD_KEYWORDS_QUOTED.search(text) or
                AWARD_KEYWORDS_QUOTED.search(re.sub(r"\s+", "", text)))

# Splitter общего вида (для указов): «Присвоить …:», «Наградить …:»,
# «За [что-то] наградить/присвоить/объявить [что-то]». Просто сбрасывает
# текущую награду — далее ожидается заголовок звания или ордена.
SPLITTER = re.compile(
    r'^\s*('
    r'Присвоить(?:\s+поч[её]тн[а-я]+)?\s+звани[ея]\s*:?'
    r'|Наградить(?:\s+[^\n]{0,300})?'
    r'|За\s+[^\n]{5,500}(?:наградить|присвоить)(?:\s+[^\n]{0,300})?'
    r')\s*$',
    re.IGNORECASE
)

# Specialized splitters для распоряжений — не только сбрасывают cur_award,
# но и УСТАНАВЛИВАЮТ его, потому что после них нет заголовка звания —
# сразу идут ФИО награждаемых.
GRAMOTA_MARKER = re.compile(
    r'^\s*(?:За\s+[^\n]{5,500}\s+)?наградить\s+Поч[её]тной\s+грамотой'
    r'(?:\s+[^\n]{0,300})?\s*$',
    re.IGNORECASE
)
BLAGODARNOST_MARKER = re.compile(
    r'^\s*(?:За\s+[^\n]{5,500}\s+)?объявить\s+благодарность'
    r'(?:\s+[^\n]{0,300})?\s*$',
    re.IGNORECASE
)
GRAMOTA_AWARD = "Почётная грамота Президента Российской Федерации"
BLAGODARNOST_AWARD = "Благодарность Президента Российской Федерации"
FIO_START = re.compile(
    r'^([А-ЯЁ]{2,}(?:-[А-ЯЁ]{2,})?)\s+'
    r'([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)'
    r'(\s+[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)?'
)
# Отчество (все падежи): Хайдарович-а/-у, Ивановн-а/-е/-у, Ильинична …
PATRONYMIC = r'[А-ЯЁ][а-яё]+(?:вич|ич)(?:а|у|ем|е)?|[А-ЯЁ][а-яё]+(?:вн|чн)(?:а|ы|е|у|ой)|[А-ЯЁ][а-яё]+\s+(?:оглы|кызы)'
# OCR вставляет тире или скобку перед отчеством: «ЗИННУРОВА Ирека — Хайдаровича», «ПАРХОМУК Татьяне (Сергеевне»
FIO_DASHED = re.compile(
    r'^([А-ЯЁ]{2,}(?:-[А-ЯЁ]{2,})?)\s+([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)'
    r'\s+(?:[—–]\s+|[(\[{|«"]\s*)(' + PATRONYMIC + r')\b'
)
# OCR вставляет тире между фамилией и именем: «МИНАЕВА — Александра Григорьевича - …».
# Без этого запись приклеивалась к предыдущей. Требуем отчество — для надёжности.
FIO_DASHED_SURNAME = re.compile(
    r'^([А-ЯЁ]{2,}(?:-[А-ЯЁ]{2,})?)\s*[—–]\s*([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)?)'
    r'\s+(?:[—–]\s+|[(\[{|«"]\s*)?(' + PATRONYMIC + r')\b'
)
# …и без отчества, но тогда сразу за именем обязателен разделитель « - »
FIO_DASHED_NO_PATR = re.compile(
    r'^([А-ЯЁ]{2,}(?:-[А-ЯЁ]{2,})?)\s*[—–]\s*([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)?)(?=\s+[-—–]\s)'
)
# «МГИМО Одинцовского филиала…» — аббревиатура + прилагательное, а не Фамилия Имя
ADJECTIVE_WORD = re.compile(r'(?:ого|его|ский|ской|ская|ское|ских|цкий|цкой|цкая|ного|ной|ный|ная|ное|ных|ых|их)$')


# Мусор OCR перед отчеством: «Олегу’ — Юрьевичу», «Елене Г еннадьевне» (пробел внутри),
# «Дмитрия ФОлеговича», «Рубену ОЭдуардовичу» (лишняя буква в начале).
FIO_NOISY_PATR = re.compile(
    r'^([А-ЯЁ]{2,}(?:-[А-ЯЁ]{2,})?)\s+([А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё][а-яё]+)?)'
    r'[\s’\'`´"“”—–(\[{|]+[А-ЯЁ]?([А-ЯЁ])\s?'
    r'([а-яё]+(?:вич|ич)(?:а|у|ем|е)?|[а-яё]+(?:вн|чн)(?:а|ы|е|у|ой))\b'
)


def match_fio(line):
    """(fio_raw, остаток строки) или None."""
    m = FIO_DASHED.match(line) or FIO_DASHED_SURNAME.match(line)
    if m:
        return f"{m.group(1)} {m.group(2)} {m.group(3)}", line[m.end():]
    m = FIO_NOISY_PATR.match(line)
    if m:
        return f"{m.group(1)} {m.group(2)} {m.group(3)}{m.group(4)}", line[m.end():]
    m = FIO_DASHED_NO_PATR.match(line)
    if m:
        return f"{m.group(1)} {m.group(2)}", line[m.end():]
    m = FIO_START.match(line)
    if not m:
        return None
    if not m.group(3) and ADJECTIVE_WORD.search(m.group(2)):
        return None
    return m.group(0), line[m.end():]
TRIM_MARKERS = [
    re.compile(r"(?:^|\s)За\s+заслуги\s+в", re.IGNORECASE),
    re.compile(r"(?:^|\s)Присвоить\s+", re.IGNORECASE),
    re.compile(r"(?:^|\s)Наградить\s+", re.IGNORECASE),
    re.compile(r"(?:^|\s)Объявить\s+благодарность", re.IGNORECASE),
    re.compile(r"(?:^|\s)Президент\s+Российской\s+Федерации", re.IGNORECASE),
    # Подпись в конце документа (штамп часто «съедает» слово «Президент»)
    re.compile(r"(?:^|\s)В\.\s?Путин\b"),
    re.compile(r"(?:^|\s)Москва,\s+Кремль"),
]
# Текст штрих-кода внизу первой страницы указа: «2 100088 70500 7».
# OCR искажает его по-разному: «ИИ 088 70500», «О 2 100088 ПЕЙ,» и т.п.
# Поэтому хвост разбирается по токенам (см. strip_barcode_tail).
_JUNK_TOKEN = re.compile(r"^(?:\d{1,7}|[A-ZА-ЯЁ]{1,4}|[^\w\s]{1,3})$")
# Буквы, которые OCR выдаёт вместо цифр внутри числа: «1ОО088»
_OCR_DIGIT = str.maketrans({"О": "0", "O": "0", "о": "0", "o": "0",
                            "З": "3", "I": "1", "l": "1", "|": "1"})


def _as_number(tok):
    """«1ОО088» → «100088», если токен — число с OCR-заменами (≥2 настоящих цифр)."""
    if sum(c.isdigit() for c in tok) < 2:
        return tok
    norm = tok.translate(_OCR_DIGIT)
    return norm if norm.isdigit() else tok


def strip_barcode_tail(s):
    """Отрезает «мусорный» хвост из коротких токенов (цифры, 1–4 заглавные буквы,
    знаки), если в нём есть группа из 5+ цифр — признак штрих-кода.
    Номера после «№» («школа № 115») не трогаются."""
    tokens = s.rstrip().split()
    i = len(tokens)
    has_barcode = False
    while i > 0:
        tok = _as_number(tokens[i - 1].strip(".,;:"))
        if not tok or not _JUNK_TOKEN.match(tok):
            break
        if tok.isdigit() and len(tok) >= 5 and not (i >= 2 and tokens[i - 2] == "№"):
            has_barcode = True
        i -= 1
    if not has_barcode:
        return s
    return " ".join(tokens[:i])


def normalize_fio(raw):
    parts = raw.strip().split()
    if len(parts) < 2:
        return raw
    s = parts[0]
    return " ".join([s[0] + s[1:].lower()] + parts[1:])


def trim_by_markers(s):
    cut = len(s)
    for rx in TRIM_MARKERS:
        m = rx.search(s)
        if m and 20 < m.start() < cut:
            cut = m.start()
    s = strip_barcode_tail(s[:cut])
    s = re.sub(r"[\s.,]+[0-9A-Za-z]{1,3}\s*$", "", s)
    # Одиночная заглавная буква без точки в конце — OCR-мусор (инициалы всегда с точкой)
    return re.sub(r"\s+[А-ЯЁ]\s*$", "", s).strip()


def preprocess_multiline_award_headers(text):
    """Заголовок звания в кавычках может быть напечатан в PDF на 2+ строках,
    например:
        "ЗАСЛУЖЕННЫЙ РАБОТНИК ЗДРАВООХРАНЕНИЯ
        РОССИЙСКОЙ ФЕДЕРАЦИИ"
    Склеиваем такие блоки в одну строку — до парсинга. AWARD_QT сработает как
    для обычного однострочного заголовка."""
    # Открывающая кавычка — в начале строки, сразу за ней заглавная буква.
    # Иначе склейка «ловит» кусок между закрывающей кавычкой одной записи
    # («…передающий центр".») и открывающей следующего заголовка
    # («МЕДАЛЬЮ ОРДЕНА "…») — так было с Петькиной 15.10.2026.
    pattern = re.compile(
        r'^([ \t]*[«"„])([А-ЯЁ][А-ЯЁ \-,.\d\t]*(?:\n[ \t]*[А-ЯЁ \-,.\d\t]+){1,4}?)([»"“])',
        re.MULTILINE
    )
    def collapse(m):
        content = re.sub(r'\s+', ' ', m.group(2)).strip()
        if not has_award_keyword(content):
            return m.group(0)
        return m.group(1) + content + m.group(3)
    return pattern.sub(collapse, text)


# ── Заголовки разделов («За заслуги … наградить:», «объявить благодарность …»,
#    «наградить Почетной грамотой …», «Присвоить почетные звания:») ──
# Заголовок может занимать несколько строк; ключевой глагол бывает не в начале
# строки («Федерации объявить благодарность Президента Российской»). Поэтому
# строки заголовка копятся в буфер и разбираются целиком, когда начинается
# первая запись раздела.
HEADING_START = re.compile(
    r'^(?:За\s+[а-яё«"]|наградить\b|объявить\s+благодарност|присвоить\b)',
    re.IGNORECASE
)
# Для «За …» — только с заглавной З (строка-продолжение «за рубежом» — не заголовок)
HEADING_ZA = re.compile(r'^За\s')
HEADING_VERB = re.compile(r'наградить|присвоить|объявить', re.IGNORECASE)
HEADING_DONE = re.compile(
    r'(?:Федерации|коллектив(?:у|ам)|звани[ея]|наградить|посмертно)\s*:?\s*$|:\s*$',
    re.IGNORECASE
)
HEADING_GRAMOTA = re.compile(r'поч[её]тн\w*\s+грамот', re.IGNORECASE)
HEADING_BLAGODARNOST = re.compile(r'объявить\s+благодарност', re.IGNORECASE)
INLINE_TITLE = re.compile(
    r'(ГЕРОЯ\s+(?:ТРУДА\s+)?РОССИЙСКОЙ\s+ФЕДЕРАЦИИ)|[«"„]([А-ЯЁ][А-ЯЁ \-,.]{5,120})[»"“]')
HEADING_COLLECTIVE = re.compile(r'\bколлектив(?:у|ам)\b', re.IGNORECASE)

# ── Коллективы ──
# «коллектив федерального государственного …» — начало записи-коллектива
COLLECTIVE_START = re.compile(r'^коллектив\s+\S', re.IGNORECASE)
# В разделе «… коллективам:» записи идут без слова «коллектив»; новая запись
# начинается со слова-«головы» организации, если предыдущая строка закончилась
# концом наименования (кавычка, точка, город/регион).
COLLECTIVE_HEAD = re.compile(
    r'^(?:федеральн|государственн|муниципальн|публичн|акционерн|обществ[ао]\b|'
    r'общественн|Общероссийск|автономн|некоммерческ|областн|краев|регионал|'
    r'бюджетн|казенн|казённ|открыт|закрыт|частн|религиозн|'
    r'филиал|обособленн|представительств)',  # «филиала федерального …» — отдельная организация
    re.IGNORECASE
)
COLLECTIVE_TERMINAL = re.compile(
    r'(?:["»)]|\.|город\s+[А-ЯЁ][а-яё\-]+|област[ьи]|кра[йя]|Кузбасс|'
    r'округ[аe]?|Федерации)\s*[.,;:]?\s*$'
)
# «II СТЕПЕНИ», «XXX ЛЕТ» — вторая строка заголовка ордена/знака
# OCR-искажения римских цифр степени: «Г»=I, «П»=II, «Ш»=III, «ГУ»/«1У»=IV, «У»=V
DEGREE_FIX = {"Г": "I", "П": "II", "Ш": "III", "1": "I", "11": "II", "111": "III",
              "І": "I", "ІІ": "II", "ІІІ": "III", "ГУ": "IV", "1У": "IV", "ІУ": "IV",
              "IУ": "IV", "У": "V"}
AWARD_DEGREE = re.compile(r'^(?:[IVXLІ1]{1,5}|Г|П|Ш|ГУ|1У|ІУ|IУ|У)\s+(?:СТЕПЕНИ|ЛЕТ)\s*$')


# OCR читает римские цифры как буквы и в названиях организаций:
# «университет императрицы Екатерины П» → «Екатерины II». Только одиночные «П»/«Ш»
# без точки после слова: инициалы («имени П.М.Спирихина») всегда с точкой.
_ROMAN_IN_TEXT = re.compile(r'(?<=[А-Яа-яЁё][\s])([ПШ])(?=[\s"»“”,;:)]|$)')


def fix_ocr_roman(text):
    return _ROMAN_IN_TEXT.sub(lambda m: {"П": "II", "Ш": "III"}[m.group(1)], text)


# OCR may insert a long dash between grammatically linked words in a job
# title: "главному — врачу", "генерального — директора". Restrict cleanup
# to explicit adjective + office collocations, never remove all dashes.
_ROLE_ADJ_END = r"(?:ый|ий|ой|ая|яя|ое|ее|ые|ие|ого|его|ому|ему|ую|юю|ым|им|ом|ем|ых|их|ыми|ими|ей)"
_ROLE_NOUN_END = r"(?:а|у|ом|ем|е|ы|и|ей|ов|ам|ям|ами|ями|ах|ях)?"
_ROLE_DASH = r"\s*[-—–]\s*"
_ROLE_PAIRS = (
    (r"главн", r"(?:врач|инженер|бухгалтер|конструктор|технолог|редактор|механик|экономист|архитектор|агроном)" + _ROLE_NOUN_END),
    (r"(?:генеральн|исполнительн|техническ|коммерческ|финансов|управляющ)", r"директор" + _ROLE_NOUN_END),
    (r"(?:перв|втор)", r"заместител(?:ь|я|ю|ем|е|и|ей|ям|ями|ях)"),
    (r"(?:научн|художественн|техническ)", r"руководител(?:ь|я|ю|ем|е|и|ей|ям|ями|ях)"),
    (r"(?:старш|ведущ|младш|научн)", r"(?:специалист|сотрудник|инженер)" + _ROLE_NOUN_END),
)
_ROLE_DASH_PATTERNS = tuple(
    re.compile(r"(?<![\w-])(" + adj + _ROLE_ADJ_END + r")" + _ROLE_DASH
               + r"(" + noun + r")\b", re.I)
    for adj, noun in _ROLE_PAIRS
)
# "старшему — научному — сотруднику": repair the first pair only if the
# next word is the explicit job noun, not an organization adjective.
_ROLE_RESEARCH_DASH = re.compile(
    r"(?<![\w-])((?:старш|ведущ|младш)" + _ROLE_ADJ_END + r")" + _ROLE_DASH
    + r"(научн" + _ROLE_ADJ_END + r")(?=\s*(?:[-—–]\s*)?сотрудник" + _ROLE_NOUN_END + r"\b)",
    re.I)
# Keep the literal spelling of quoted organization and publication names.
_POSITION_QUOTED = re.compile(r'("[^"]*"|«[^»]*»|„[^“]*“|“[^”]*”)')


def normalize_position_org(text):
    """Repair only known OCR-split role phrases; keep raw OCR and other dashes."""
    if not text or not any(dash in text for dash in "-—–"):
        return text
    parts = _POSITION_QUOTED.split(text)
    for i in range(0, len(parts), 2):
        part = _ROLE_RESEARCH_DASH.sub(r"\1 \2", parts[i])
        for pattern in _ROLE_DASH_PATTERNS:
            part = pattern.sub(r"\1 \2", part)
        parts[i] = part
    return "".join(parts)


# Строка степени/срока под заголовком награды, в том числе искажённая OCR:
# «П СТЕПЕНИ», «ГСТЕПЕНИ», «ПП СТЕПЕНИ», «П СТЕНЕНИ», «{Г СТЕПЕНИ», «ХХХ ЛЕТ», «СЛЕТ»
DEGREE_LINE = re.compile(r'^[{(\[|]?\s*([A-Za-zА-ЯЁ0-9]{1,4})\s*(СТЕ[ПН]ЕНИ|ЛЕТ)\.?$')
SERVICE_YEARS = {"X", "XV", "XX", "XXV", "XXX"}       # знак «За безупречную службу»
TWO_DEGREE_AWARDS = re.compile(r'МЕДАЛЬЮ\s+ОРДЕНА|МЕДАЛЬЮ\s+"?ЗА\s+ХРАБРОСТЬ')


def resolve_degree(award, token, word):
    """Текст степени/срока для заголовка награды. Где искажение OCR нельзя
    расшифровать однозначно — честная пометка вместо догадки."""
    if word == "ЛЕТ":
        years = token.translate(str.maketrans("ХхУуІ1Г", "XXVVIII"))
        return f"{years} ЛЕТ" if years in SERVICE_YEARS else "(срок не распознан — см. PDF)"
    if token in DEGREE_FIX:
        return f"{DEGREE_FIX[token]} СТЕПЕНИ"
    if token in ("I", "II", "III", "IV"):
        return f"{token} СТЕПЕНИ"
    # У медали ордена «За заслуги перед Отечеством» и медали «За храбрость»
    # только I и II степени: «ПП», «ИП», «И» — II; «Т», «ТГ», «Г» — I
    if TWO_DEGREE_AWARDS.search(award):
        if re.search(r"[ПИ]", token):
            return "II СТЕПЕНИ"
        if re.fullmatch(r"[ТГIl1]+", token):
            return "I СТЕПЕНИ"
    return "(степень не распознана — см. PDF)"


def normalize_award(title):
    """Единое написание награды: пробел перед кавычкой, римские цифры степени."""
    t = re.sub(r'\s+', ' ', title).strip()
    if re.match(r'^ГЕРОЯ\s', t):
        t = "Звание " + t   # «Звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ»
    t = re.sub(r'ЗАСЛУ\s+ЖЕНН', 'ЗАСЛУЖЕНН', t)
    # только открывающая кавычка, прилипшая к слову: ОРДЕНА"ЗА → ОРДЕНА "ЗА
    t = re.sub(r'([А-ЯЁ])(["«„])(?=[А-ЯЁ])', r'\1 \2', t)
    return re.sub(r'(?<![А-ЯЁIVX])(ГУ|1У|ІУ|IУ|[ГПШУ]|11?1?|І{1,3})\s+(СТЕПЕНИ)\b',
                  lambda m: DEGREE_FIX.get(m.group(1), m.group(1)) + " " + m.group(2), t)


def parse_awardees(raw_text, decree_ref):
    """Разбирает текст указа/распоряжения на записи.

    Каждая запись: {fio, position_org, raw, award, decree, page, kind}
      kind = "person" | "collective"
      page = номер страницы PDF (None для старых raw_texts без меток страниц)
    """
    # Склеиваем OCR-переносы слов: "Санкт-\nПетербург"
    text = re.sub(r"(\S)-[ \t]*\n[ \t]*(?:\f[ \t]*\n[ \t]*)?(\S)", r"\1-\2", raw_text)
    # Склеиваем многострочные заголовки званий в кавычках
    text = preprocess_multiline_award_headers(text)

    has_pages = "\f" in text
    lines = []  # (page, line)
    for page_no, page_text in enumerate(text.split("\f"), 1):
        for l in page_text.split("\n"):
            l = l.strip()
            if l:
                lines.append((page_no if has_pages else None, l))

    results, seen = [], set()
    cur_award, cur_rec = None, None
    heading = None            # буфер строк заголовка раздела (list) или None
    collective_mode = False   # раздел «… коллективу/коллективам:»

    def flush():
        nonlocal cur_rec
        if not cur_rec or not cur_award:
            cur_rec = None
            return
        cur_rec["position_org"] = fix_ocr_roman(re.sub(r"^[\s\-—–,]+", "",
                                         trim_by_markers(cur_rec["position_org"])))
        if cur_rec["kind"] == "person":
            cur_rec["position_org"] = normalize_position_org(cur_rec["position_org"])
        key = (cur_rec["fio"].lower(), cur_award.lower())
        if cur_rec["kind"] == "collective":
            key = key + (cur_rec["position_org"][:120].lower(),)
        if key in seen:
            cur_rec = None
            return
        seen.add(key)
        results.append({**cur_rec, "award": normalize_award(cur_award), "decree": decree_ref})
        cur_rec = None

    def resolve_heading():
        """Разобрать накопленный заголовок: какая награда и режим коллективов."""
        nonlocal heading, cur_award, collective_mode
        buf = " ".join(heading)
        heading = None
        inline = INLINE_TITLE.search(buf)
        if HEADING_GRAMOTA.search(buf):
            cur_award = GRAMOTA_AWARD
        elif HEADING_BLAGODARNOST.search(buf):
            cur_award = BLAGODARNOST_AWARD
        elif inline and (inline.group(1) or has_award_keyword(inline.group(2))):
            # «…присвоить звание ГЕРОЯ ТРУДА РОССИЙСКОЙ ФЕДЕРАЦИИ» в одной строке
            cur_award = inline.group(1) or inline.group(2)
        else:
            cur_award = None   # дальше будет заголовок ордена/звания
        collective_mode = bool(HEADING_COLLECTIVE.search(buf))

    def start_collective(page, line):
        nonlocal cur_rec
        body = re.sub(r'^коллектив\s+', '', line, flags=re.IGNORECASE)
        cur_rec = {"fio": "Коллектив", "position_org": body, "raw": line,
                   "page": page, "kind": "collective"}

    def is_award_header(line):
        if AWARD_QT.match(line):
            content = re.sub(r'^[«"„]|[»"“]$', "", line).strip()
            return has_award_keyword(content)
        return bool(AWARD_KW.match(line))

    for page, line in lines:
        fio_m = match_fio(line)
        header = is_award_header(line)

        # ── Начало нового заголовка раздела ──
        starts_heading = (HEADING_ZA.match(line) and HEADING_START.match(line)) or \
                         (not line.startswith(("За ", "за ")) and HEADING_START.match(line))
        if starts_heading and not header and not fio_m:
            flush()
            if heading is None:
                heading = []
                collective_mode = False
            heading.append(line)
            continue

        # ── Мы внутри заголовка: копим, пока не начнутся записи ──
        if heading is not None:
            buf = " ".join(heading)
            ends = bool(fio_m) or header or COLLECTIVE_START.match(line)
            collective_entry = (HEADING_COLLECTIVE.search(buf)
                                and HEADING_VERB.search(buf)
                                and HEADING_DONE.search(buf))
            if not ends and not collective_entry:
                heading.append(line)
                continue
            resolve_heading()
            # и обрабатываем текущую строку как обычную (ниже)

        # ── Заголовок ордена/звания ──
        if header:
            flush()
            collective_mode = False
            if AWARD_QT.match(line):
                cur_award = re.sub(r'^[«"„]|[»"“]$', "", line).strip()
            else:
                cur_award = line.strip()
            continue

        # ── «II СТЕПЕНИ» / «XXX ЛЕТ» — продолжение заголовка награды ──
        if cur_rec is None and cur_award and DEGREE_LINE.match(line):
            dm = DEGREE_LINE.match(line)
            cur_award = f"{cur_award} {resolve_degree(cur_award, dm.group(1), dm.group(2))}"
            continue

        # ── Вторая строка заголовка с незакрытой кавычкой:
        #    МЕДАЛЬЮ "ЗА ОТЛИЧИЕ В ОХРАНЕ / ОБЩЕСТВЕННОГО ПОРЯДКА" ──
        if (cur_rec is None and cur_award and len(re.findall(r'["«»„“]', cur_award)) % 2 == 1
                and re.fullmatch(r'[А-ЯЁ\s\-,.()№"«»„“]+', line)):
            cur_award = f"{cur_award} {line.strip()}"
            continue

        # ── Строка внутри незакрытых кавычек («…общества "НЕГУС / ЭКСПО Интернэшнл"…»)
        #    — продолжение названия организации, а не новое ФИО ──
        if (fio_m and cur_rec and len(re.findall(r'["«»„“”]', cur_rec["raw"])) % 2 == 1
                and not re.search(r'(?:' + PATRONYMIC + r')$', fio_m[0])
                and not re.match(r'\s*[-—–]\s', fio_m[1])):
            # у людей есть отчество или « - должность», у «ЭКСПО Интернэшнл", город…» — нет
            fio_m = None

        # ── Физическое лицо ──
        if fio_m:
            flush()
            collective_mode = False
            fio_raw, rest = fio_m
            rest = re.sub(r"^\s*[-—,]\s*", "", rest).strip()
            cur_rec = {"fio": normalize_fio(fio_raw), "position_org": rest,
                       "raw": line, "page": page, "kind": "person"}
            continue

        # ── «коллектив …» (в указах — под заголовком ордена) ──
        if COLLECTIVE_START.match(line):
            flush()
            start_collective(page, line)
            continue

        # ── Раздел «… коллективам:» — записи без слова «коллектив» ──
        if collective_mode and cur_award:
            if cur_rec is None:
                start_collective(page, line)
                continue
            if COLLECTIVE_HEAD.match(line) and COLLECTIVE_TERMINAL.search(cur_rec["raw"]):
                flush()
                start_collective(page, line)
                continue

        # ── Продолжение текущей записи ──
        if cur_rec:
            cur_rec["raw"] += " " + line
            cur_rec["position_org"] += " " + line

    if heading is not None:
        heading = None
    flush()
    results += parse_city_titles(text, decree_ref, seen)
    if not results:
        results += parse_inline_single(text, decree_ref)
    return results


# ── Почётные звания городов: «присвоить почетное звание Российской Федерации
#    "Город трудовой доблести" г. Березники, г.Бийску, … г. Ухте …» ──
CITY_TITLE = re.compile(
    r'присвоить\s+поч[её]тное\s+звание\s+Российской\s+Федерации\s*'
    r'[«"„]\s*((?:Город|Населенный|Населённый)[^»"“\n]{3,60})[»"“]\s*(.+?)(?:\.\s*\n|\n\s*\n|В\.\s?Путин)',
    re.IGNORECASE | re.DOTALL
)
CITY_ITEM = re.compile(
    r'\b((?:г|пгт|пос|с|рп)\.\s?[А-ЯЁ][а-яё]+(?:[\s-][А-ЯЁ][а-яё]+)?)')


def parse_city_titles(text, decree_ref, seen):
    out = []
    for m in CITY_TITLE.finditer(text):
        award = f'Почётное звание "{re.sub(chr(32) + "+", " ", m.group(1).strip())}"'
        for c in CITY_ITEM.finditer(m.group(2).replace("\n", " ")):
            name = re.sub(r"\.\s?", ". ", c.group(1), count=1)
            key = (name.lower(), award.lower())
            if key in seen:
                continue
            seen.add(key)
            page = text[:m.start()].count("\f") + 1 if "\f" in text else None
            out.append({"fio": name, "position_org": "", "raw": name, "page": page,
                        "kind": "city", "award": award, "decree": decree_ref})
    return out


# ── Указ об одном человеке, записанный абзацем: «… наградить орденом МУЖЕСТВА
#    председателя … Запорожской области АСТАНИНУ Елену Викторовну (посмертно).» ──
INLINE_AWARD = re.compile(
    r'(?:наградить|присвоить(?:\s+поч[её]тное)?\s+звание)\s+'
    r'((?:орден\w*|медал\w*|знак\w*(?:\s+отличия)?)?\s*[«"„]?[А-ЯЁ][А-ЯЁ\s\-«»"„“]{2,80}?[»"“]?)'
    r'(?=\s+[а-яё])', re.IGNORECASE)
INLINE_FIO = re.compile(
    r'(?<![А-ЯЁа-яё])([А-ЯЁ]{3,}(?:-[А-ЯЁ]{2,})?)\s+([А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?)\s+(' + PATRONYMIC + r')\b')


def parse_inline_single(text, decree_ref):
    flat = re.sub(r"\s+", " ", text.replace("\f", " "))
    am = INLINE_AWARD.search(flat)
    if not am:
        return []
    fm = INLINE_FIO.search(flat, am.end())
    if not fm:
        return []
    award = re.sub(r"\s+", " ", am.group(1)).strip()
    tail = flat[fm.end():fm.end() + 200].split(".")[0].strip()
    position = (flat[am.end():fm.start()].strip(" ,") + (" " + tail if tail else "")).strip()
    fio = f"{fm.group(1)} {fm.group(2)} {fm.group(3)}"
    return [{"fio": normalize_fio(fio), "position_org": normalize_position_org(position), "raw": flat[am.start():fm.end() + 200],
             "page": 1 if "\f" in text else None, "kind": "person",
             "award": normalize_award(award.upper()),
             "decree": decree_ref}]


# ═══════════════════════════════════════════════════════════════════════
# РЕГИОНЫ СЗФО — РАСШИРЕННЫЕ ПАТТЕРНЫ
# ═══════════════════════════════════════════════════════════════════════
# Философия матчинга:
# 1. Название региона (все падежи) — уверенно
# 2. Уникальные крупные города (все падежи + прилагательные) — уверенно
# 3. Города-омонимы (Кировск, Мирный, Остров, Сокол и т.д.) — не ловим
#    без явного контекста региона, чтобы не приписать чужих
#
# Формат: каждый паттерн должен матчить фразу как слово (границы \b),
# но с учётом русской морфологии — все падежные окончания.

SZFO_REGIONS = [
    # ── Санкт-Петербург (нет городов-спутников в границах субъекта) ──
    ("Санкт-Петербург", "sankt-peterburg", [
        r"санкт[-\s]петербург[а-я]*",
        r"г\.?\s*с[.\-]\s*петербург[а-я]*",
        r"\bспб\b",
        # Кронштадт входит в состав Санкт-Петербурга
        r"кронштадт(?:а|у|е|ом|ский|ская|ского|ской|ские)?",
        # Колпино, Пушкин, Петергоф — районы СПб, но «Пушкин» слишком коллизионен (поэт, город
        # в Тверской обл., улицы), «Петергоф» — обычно с уточнением; ловим осторожно
        r"колпин(?:о|а|у|е|ом)",
        r"петергоф(?:а|у|е|ом|ский|ская)?",
        r"сестрорецк(?:а|у|е|ом|ий|ая)?",
    ]),

    # ── Ленинградская область ──
    ("Ленинградская область", "leningradskaya-oblast", [
        r"ленинградск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bленинградск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        # Гатчина — административный центр
        r"гатчин(?:а|ы|у|е|ой|ский|ская|ского|ской)",
        r"выборг(?:а|у|е|ом|ский|ская|ского|ской)?",
        r"г(?:\.|ород|орода|ороду|ороде|ородом)\s*тихвин(?:а|у|е|ом)?\b",
        r"тихвинск(?:ий|ая|ого|ой|ому|им|ом)\s+(?:райо|мест|поселе|окру|мун)",
        r"г(?:\.|ород|орода|ороду|ороде|ородом)\s*соснов(?:ый|ого|ому|ым|ом)\s+бор(?:а|у|ом|е)?\b",  # ЛАЭС, только с «г./город»
        r"сосновоборск(?:ий|ого|ому|ом)\s+(?:городск|муниципальн)",
        r"всеволожск(?:а|у|е|ом|ий|ая|ого|ой)?",
        r"кингисепп(?:а|у|е|ом|ский|ская)?",
        r"кириши(?:ей|ах|ями)?",
        # «г. Луга» — только с «г./город» («луги» есть внутри «услуги»); Лужский р-н — целым словом
        r"г(?:\.|ород|орода|ороду|ороде|ородом)\s*луг(?:а|и|у|е|ой)\b",
        r"лужск(?:ий|ая|ое|ого|ой|ому|им|ом)\b",
        # «Волхов» ловим только с уточнением "город" или в связке с областью, иначе река
        r"город\s+волхов(?:а|у|е|ом)?",
        r"волхов(?:а|у|е|ом|ский|ская)\s+(?:област|район|муниципа|город|бор)",
        r"приозерск(?:а|у|е|ом|ий|ая)?",
        r"подпорожь(?:е|я|ю|ем|и)",
        r"лодейно(?:е|го|му|м)\s+пол(?:е|я|ю|ем)",
    ]),

    # ── Архангельская область ──
    ("Архангельская область", "arhangelskaya-oblast", [
        r"архангельск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bархангельск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"\bархангельск(?:а|у|е|ом|ий|ого|ому|им)?\b",
        r"северодвинск(?:а|у|е|ом|ий|ая|ого|ой)?",
        r"котлас(?:а|у|е|ом|ский|ская|ского|ской)?",
        r"новодвинск(?:а|у|е|ом|ий|ая)?",
        r"коряжм(?:а|ы|у|е|ой|ский|ская)",
        r"онег(?:а|и|у|е|ой|ский|ская)\s+(?:город|район|област|мест)",  # осторожно, чтоб не спутать
        r"город\s+онег(?:а|и|у|е|ой)",
        r"мирн(?:ый|ого|ому|ым|ом)\s+архангельск",  # ЗАТО Мирный только с уточнением
        r"плесецк(?:а|у|е|ом|ий|ая)?",
        r"каргопол(?:ь|я|ю|ем|е|ьский|ьская)",
        r"вельск(?:а|у|е|ом|ий|ая|ого|ой)?",
        # Ненецкий АО — часть Архангельской области (сложный статус, но по прописке — да)
        r"нарьян[-\s]мар(?:а|у|е|ом|ский|ская)?",
        r"ненецк(?:ий|ого|ому|им|ом|ая|ой)\s+(?:автономн|округ|нац)",
    ]),

    # ── Вологодская область ──
    ("Вологодская область", "vologodskaya-oblast", [
        r"вологодск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bвологодск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"\bвологд(?:а|ы|у|е|ой)\b",
        r"вологодск(?:ий|ого|ому|им|ом)\b",  # прилагательное
        r"череповц(?:а|у|е|ом)|череповец(?:кий|кая|кого|кой|ким|ким)?",
        # Соколу нужен уточнитель — слишком коллизионный
        r"город\s+сокол(?:а|у|е|ом)?",
        r"великий\s+устюг|велик(?:ого|ому|им)\s+устюг(?:а|у|е|ом)",
        r"тотьм(?:а|ы|у|е|ой|ский|ская)",
        r"кириллов(?:а|у|е|ом|ский|ская)\s+(?:вологод|мест|город|район|монаст)",
        r"город\s+кириллов",
        r"белозерск(?:а|у|е|ом|ий|ая)?",
        r"грязовец(?:а|у|е|ом|кий|кая)?",
        r"устюжн(?:а|ы|у|е|ой|ский|ская)",
        r"вытегр(?:а|ы|у|е|ой|ский|ская)",
    ]),

    # ── Калининградская область ──
    ("Калининградская область", "kaliningradskaya-oblast", [
        r"калининградск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bкалининградск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"\bкалининград(?:а|у|е|ом|ский|ская|ского|ской)?\b",
        r"советск(?:а|у|е|ом|ий|ая)\s+(?:калининград|област)",  # Советск в Калининградской, но омоним!
        r"город\s+советск(?:а|у|е|ом)?\b",
        r"черняховск(?:а|у|е|ом|ий|ая)?",
        # Город Балтийск — только существительное; прилагательное «балтийский» слишком общее
        # («Балтийский государственный технический университет» — это СПб)
        r"балтийск(?:а|у|е|ом)?\b(?!\s+(?:морск|флот|государств|завод))",
        r"балтийск(?:ий|ого|ому|ом)\s+(?:городск|муниципальн|район)",
        r"гусев(?:а|у|е|ом|ский|ская)\s+(?:калининград|област|город|район)",
        r"город\s+гусев(?:а|у|е|ом)?",
        r"светлогорск(?:а|у|е|ом|ий|ая)?",
        r"пионерск(?:а|у|е|ом|ий|ая)\s+(?:калининград|област|город)",
        r"зеленоградск(?:а|у|е|ом|ий|ая)?",
        r"неман(?:а|у|е|ом|ский|ская)\s+(?:город|калининград|област|район)",
        r"город\s+неман(?:а|у|е|ом)?\b",
        r"багратионовск(?:а|у|е|ом|ий|ая)?",
        r"гвардейск(?:а|у|е|ом|ий|ая)\s+(?:калининград|област|город|район)",
        r"город\s+гвардейск(?:а|у|е|ом)?",
    ]),

    # ── Мурманская область ──
    ("Мурманская область", "murmanskaya-oblast", [
        r"мурманск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bмурманск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"\bмурманск(?:а|у|е|ом|ий|ая|ого|ой)?\b",
        r"апатит(?:ы|ов|ам|ах|ами|ский|ская)",
        r"кировск(?:а|у|е|ом|ий|ая|ому|им)\s+(?:мурман|заполярн)",  # только с явным Мурманском/Заполярьем
        r"город\s+кировск(?:а|у|е|ом)?\s+мурман",
        r"мончегорск(?:а|у|е|ом|ий|ая)?",
        r"североморск(?:а|у|е|ом|ий|ая|ого|ой)?",
        r"кандалакш(?:а|и|у|е|ей|ский|ская)",
        r"полярн(?:ый|ого|ому|ом|ым|ые)\s+(?:зор|мурман|город)",
        r"полярные\s+зори",
        r"оленегорск(?:а|у|е|ом|ий|ая)?",
        r"заполярн(?:ый|ого|ому|ом|ым)",
        r"снежногорск(?:а|у|е|ом|ий|ая)?",
        r"гаджиево\b",  # ЗАТО Гаджиево; «Гаджиев/Гаджиевне» — фамилия/отчество
        r"североморск|заозёрск|островной\s+мурман",
        r"печенг(?:а|и|у|е|ой|ский|ская)",
        r"ковдор(?:а|у|е|ом|ский|ская)?",
    ]),

    # ── Республика Карелия ──
    ("Республика Карелия", "respublika-kareliya", [
        r"республик[аеиу]\s+карели[яеию]",
        r"\bкарели[яеию]\b",
        r"карельск(?:ий|ая|ого|ой|ому|ой|им|ой|ом)",
        r"петрозаводск(?:а|у|е|ом|ий|ая|ого|ой)?",
        r"кондопог(?:а|и|у|е|ой|ский|ская)",
        r"сегеж(?:а|и|у|е|ой|ский|ская)",
        r"костомукш(?:а|и|у|е|ой|ский|ская)",
        r"сортавал(?:а|ы|у|е|ой|ский|ская)",
        r"беломорск(?:а|у|е|ом|ий|ая)?",
        r"кем(?:ь|и|ью|ский|ская)\s+(?:карели|карельск|город|район)",
        r"город\s+кем(?:ь|и|ью)",
        r"олонец(?:а|у|е|ом|кий|кая)?",
        r"питкярант(?:а|ы|у|е|ой|ский|ская)",
        r"пудож(?:а|у|е|ом|ский|ская)?",
        r"суоярви",
        r"медвежьегорск(?:а|у|е|ом|ий|ая)?",
        r"лахденпохь(?:я|и|е|ей|ский|ская)",
    ]),

    # ── Псковская область ──
    ("Псковская область", "pskovskaya-oblast", [
        r"псковск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bпсковск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"\bпсков(?:а|у|е|ом|ский|ская|ского|ской)?\b",
        r"велик(?:ие|их|им|ими)\s+лук(?:и|ах|ами|)\b",
        r"великолукск(?:ий|ая|ого|ой|ому|им|ом|ое|ими)",
        r"остров(?:а|у|е|ом|ский|ская)\s+(?:псков|област|город|район)",
        r"город\s+остров(?:а|у|е|ом)?\b",
        r"опочк(?:а|и|у|е|ой|ский|ская)",
        r"порхов(?:а|у|е|ом|ский|ская)?",
        r"печор(?:ы|ам|ах|ами|ский|ская)\s+(?:псков|област)",
        r"город\s+печоры\s+псков",  # чтобы отличать от Печоры Коми
        r"невель(?:я|ю|ем|е|ский|ская)?",
        r"дн(?:о|а|у|е|ом)\s+(?:псков|област|город|район)",  # Дно — город в Псковской обл.
        r"город\s+дно",
        r"себеж(?:а|у|е|ом|ский|ская)?",
        r"новоржев(?:а|у|е|ом|ский|ская)?",
        r"пыталово",
        r"гдов(?:а|у|е|ом|ский|ская)?",
    ]),

    # ── Республика Коми ──
    ("Республика Коми", "respublika-komi", [
        r"республик[аеиу]\s+коми",
        r"\bреспублик[аеиу]?\s+коми\b",
        # "Коми" отдельно (без "республика") — слишком коллизионно, не ловим
        r"коми\-пермяцк(?:ий|ая|ого|ой|ому|ом)",  # это Пермский край, специально исключаем
        r"\bсыктывкар(?:а|у|е|ом|ский|ская|ского|ской|скому|ским|ском)?\b",
        r"\bухт(?:а|ы|у|е|ой|инский|инская|инского|инской|инскому|инским|инском)\b",
        r"\bворкут(?:а|ы|у|е|ой|инский|инская|инского|инской|инскому|инским|инском)\b",
        r"печор(?:а|ы|у|е|ой|ский|ская)\s+(?:коми|город|район|мест)",  # с уточнением
        r"город\s+печор(?:а|ы|у|е|ой)",
        # Инта — очень короткое, требуем границы слова (иначе "интенсивный", "интернет", "интерес")
        r"\bинт(?:а|ы|у|е|ой|инский|инская|инского|инской|инскому|инским|инском)\b",
        r"\bусинск(?:а|у|е|ом|ий|ая|ого|ой|ому|им)?\b",
        r"\bсосногорск(?:а|у|е|ом|ий|ая|ого|ой|ому|им)?\b",
        r"\bвуктыл(?:а|у|е|ом|ский|ская|ского|ской)?\b",
        r"\bемв(?:а|ы|у|е|ой|инский|инская|инского|инской)\b",
        r"\bмикунь(?:я|ю|ем|е|ский|ская|ского|ской)?\b",
    ]),

    # ── Новгородская область ──
    ("Новгородская область", "novgorodskaya-oblast", [
        r"новгородск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        r"\bновгородск(?:ий|ая|ое|ого|ой|ому|им|ом|ими|их|ые|ых|ым|ую)\b",
        r"велик(?:ий|ого|ому|им|ом)\s+новгород[а-я]*",
        r"г\.?\s*велик(?:ий|ого)\s+новгород",
        r"борович(?:и|ей|ах|ами|ский|ская)",
        r"стар(?:ая|ой)\s+русс(?:а|ы|у|е|ой)",
        r"чудов(?:а|у|е|ом|ский|ская)?",
        r"валда(?:й|я|ю|ем|е|йский|йская)",
        r"пестов(?:а|у|е|ом|ский|ская)?",
        r"окуловк(?:а|и|у|е|ой|ский|ская)",
        r"сольц(?:ы|ам|ах|ами|ский|ская)",
        r"холм(?:а|у|е|ом|ский|ская)\s+(?:новгород|област|город|район)",
        r"город\s+холм(?:а|у|е|ом)?",
        r"мал(?:ая|ой|ую|ой)\s+вишер(?:а|ы|е|ой)",
    ]),
]

# Каждый паттерн обязан начинаться с начала слова: иначе «Ка-лужской» ловится как
# Лужский район, «Не-вельского» — как Вельск. (?<!…) проверяет, что перед
# совпадением нет буквы.
WORD_START = r"(?<![А-Яа-яЁёA-Za-z])"
SZFO_COMPILED = [
    (name, slug, [re.compile(WORD_START + "(?:" + p + ")", re.IGNORECASE) for p in patterns])
    for name, slug, patterns in SZFO_REGIONS
]
REGION_SLUG = {name: slug for name, slug, _ in SZFO_REGIONS}
REGION_ORDER = [name for name, _, _ in SZFO_REGIONS]

def match_region(text):
    """Возвращает название региона СЗФО или None.

    Защита: если в тексте есть явное упоминание НЕ-СЗФО региона
    (Новосибирская область, Республика Татарстан, Краснодарский край,
    Москва и т.д.) — вероятно, это чужой человек, а любое СЗФО-упоминание
    в этом же тексте — залипший хвост от соседа. В этом случае матч
    отменяем.
    """
    if not text:
        return None
    if _has_foreign_region(text):
        return None
    matched = []
    for name, _slug, patterns in SZFO_COMPILED:
        if any(p.search(text) for p in patterns):
            matched.append(name)
    if not matched:
        return None
    if len(matched) == 1:
        return matched[0]
    # Несколько СЗФО-регионов сматчились — приоритет тому, у кого есть
    # явное упоминание субъекта (не только города-омонима)
    subject_hint = {
        "Санкт-Петербург": [r"санкт[-\s]петербург", r"\bспб\b"],
        "Ленинградская область": [r"ленинградск\S+\s+обл"],
        "Архангельская область": [r"архангельск\S+\s+обл", r"ненецк\S+\s+(?:авт|окр)"],
        "Вологодская область": [r"вологодск\S+\s+обл"],
        "Калининградская область": [r"калининградск\S+\s+обл"],
        "Мурманская область": [r"мурманск\S+\s+обл"],
        "Республика Карелия": [r"республик\S+\s+карели", r"\bкарели[яеию]\b"],
        "Псковская область": [r"псковск\S+\s+обл"],
        "Республика Коми": [r"республик\S+\s+коми"],
        "Новгородская область": [r"новгородск\S+\s+обл", r"велик\S+\s+новгород"],
    }
    scored = []
    for name in matched:
        score = 0
        for pat in subject_hint.get(name, []):
            if re.search(pat, text, re.IGNORECASE):
                score += 10
        scored.append((score, name))
    scored.sort(reverse=True)
    return scored[0][1]


# ═══════════════════════════════════════════════════════════════════════
# ЗАЩИТА: НЕ-СЗФО РЕГИОНЫ (отсекают ложные срабатывания на «хвостах»)
# ═══════════════════════════════════════════════════════════════════════
# Если в тексте position_org явно упомянут регион-НЕ-СЗФО, то любые
# упоминания СЗФО-регионов в этом же тексте с большой вероятностью —
# залипший фрагмент от предыдущей записи или подписной блок указа.
# В этом случае match_region возвращает None.
FOREIGN_REGION_PATTERNS = [
    # -ская область — кроме 7 областей СЗФО
    re.compile(
        r"\b(?!ленинградск|архангельск|вологодск|калининградск|мурманск|псковск|новгородск)"
        r"[а-яё]+ск(?:ая|ой|ую|ое|ими|ом)\s+(?:област[ьию]|обл\.)",
        re.IGNORECASE
    ),
    # Республики — кроме Коми и Карелии
    re.compile(
        r"\bреспублик[аеиу]\s+(?!коми\b|карели[яеию])(?:[а-яё]|-)+",
        re.IGNORECASE
    ),
    # Чувашская, Удмуртская, Кабардино-Балкарская, Карачаево-Черкесская
    # (пишутся с прилагательным, не «Республика Х»)
    re.compile(
        r"\b(?:чувашск|удмуртск|кабардино[-\s]балкарск|карачаево[-\s]черкесск)"
        r"(?:ая|ой|ую|ое|ими|ом)\s+респ",
        re.IGNORECASE
    ),
    # Края — все, у нас в СЗФО краёв нет
    re.compile(r"\b[а-яё]+ск(?:ий|ого|ому|им|ом)\s+кра[йяю]", re.IGNORECASE),
    # Автономные округа — кроме Ненецкого (входит в Архангельскую)
    re.compile(
        r"\b(?!ненецк)[а-яё]+ск(?:ий|ого|ому|им|ом)\s+автономн",
        re.IGNORECASE
    ),
    # Ямало-Ненецкий АО, Ханты-Мансийский АО — двухсоставные
    re.compile(r"\bямало[-\s]ненецк", re.IGNORECASE),
    re.compile(r"\bханты[-\s]мансийск", re.IGNORECASE),
    # Москва (город, области, «города Москвы»)
    re.compile(r"\bг(?:\.|орода?|ороду|ороде|ородом)?\s*москв[аыуеой]", re.IGNORECASE),
    re.compile(r"\bмосковск(?:ая|ой|ую|ое|ими|ом)\s+(?:област|обл\.)", re.IGNORECASE),
    # Севастополь
    re.compile(r"\bг(?:\.|орода?|ороду|ороде|ородом)?\s*севастопол", re.IGNORECASE),
    # Заграница — если в тексте «в Монголии», «во Франции» и т.п.,
    # это точно не наш награждённый по прописке
    re.compile(
        r"\bв\s+(?:монголии|китае|казахстане|беларуси|киргизии|узбекистане|"
        r"таджикистане|турк[а-я]+ии|азербайджане|армении|грузии|"
        r"украине|молдове|латвии|литве|эстонии|финляндии|швеции|норвегии|"
        r"германии|франции|италии|испании|великобритании|"
        r"сша|японии|индии|иране|турции|сирии|египте|бразилии|кубе|вьетнаме)\b",
        re.IGNORECASE
    ),
    # Явный «Краснодар», «Ростов-на-Дону», «Екатеринбург» и т.д.
    # (крупные не-СЗФО города, которые могут быть упомянуты без «область»)
    re.compile(
        r"\bг(?:\.|орода?|ороду|ороде|ородом)?\s*"
        r"(?:краснодар|ростов[-\s]на[-\s]дон|екатеринбург|новосибирск|"
        r"нижн(?:ий|его|ем)\s+новгород|казан|уф|перм|самар|"
        r"воронеж|волгоград|ставропол|барнаул|хабаровск|владивосток|"
        r"иркутск|омск|томск|тюмен|челябинск|ярославл|тверь|владимир|"
        r"кострома|тул|калуг|курск|липецк|тамбов|орёл|орл|брянск|смоленск|"
        r"грозный|махачкал|нальчик|владикавказ|астрахан|элист|"
        r"якутск|чит|биробидж|благовещенск|"
        r"симферопол|ялт|керч|"
        r"улан[-\s]удэ|горно[-\s]алтайск|"
        r"кемеров|новокузнецк|магнитогорск|тольятт|"
        r"кинешм|иванов[а-я]*)",
        re.IGNORECASE
    ),
]


def _has_foreign_region(text):
    """True, если в тексте явно указан НЕ-СЗФО регион."""
    for pat in FOREIGN_REGION_PATTERNS:
        if pat.search(text):
            return True
    return False


def _which_pattern_matched(text, patterns):
    """Диагностика: возвращает первый совпавший паттерн и подстроку."""
    for pat in patterns:
        m = pat.search(text)
        if m:
            return pat.pattern, m.group(0)
    return None, None


# ═══════════════════════════════════════════════════════════════════════
# ПАЙПЛАЙН
# ═══════════════════════════════════════════════════════════════════════
def build_result_from_awardees(all_awardees, docs_count, awarding_count):
    """Строит итоговый result dict из уже извлечённых awardees.
    Каждый awardee: {fio, award, position_org, raw, decree}"""
    # Also apply text-only corrections to old reports without raw_texts.
    # Copies preserve the caller's records and the OCR evidence in "raw".
    all_awardees = [
        {**rec, "position_org": normalize_position_org(rec["position_org"])}
        if rec.get("kind", "person") == "person" and isinstance(rec.get("position_org"), str)
        else rec
        for rec in all_awardees
    ]
    all_szfo = []
    for rec in all_awardees:
        region = match_region(rec.get("position_org", "")) or match_region(rec.get("raw", ""))
        if region:
            rec_copy = {**rec, "region": region}
            all_szfo.append(rec_copy)

    # Группировка по регионам
    by_region = {}
    for a in all_szfo:
        r = by_region.setdefault(a["region"], {"count": 0, "awards": {}})
        r["count"] += 1
        r["awards"].setdefault(a["award"], []).append(a)

    regions = []
    for name in REGION_ORDER:
        if name in by_region:
            r = by_region[name]
            regions.append({
                "name": name,
                "count": r["count"],
                "awards": [{"title": t, "people": p_} for t, p_ in r["awards"].items()],
            })

    return {
        "stats": {
            "documents": docs_count,
            "awarding": awarding_count,
            "awardees": len(all_awardees),
            "szfo": len(all_szfo),
        },
        "regions": regions,
        # Сохраняем ВСЕХ извлечённых награждённых — для быстрой пересборки
        # при изменении паттернов регионов без повторного OCR
        "all_awardees": all_awardees,
    }


def run_pipeline(date_str):
    print(f"▶ Запрос за {date_str}", flush=True)
    docs = fetch_documents(date_str)
    print(f"✓ Документов: {len(docs)}", flush=True)

    awarding = [d for d in docs if is_awarding(d)]
    print(f"✓ Наградных: {len(awarding)}", flush=True)

    all_awardees = []
    raw_texts = {}  # eo_number → полный OCR-текст указа (для будущих rebuild без OCR)

    for i, doc in enumerate(awarding, 1):
        num = doc.get("number") or doc.get("Number") or "?"
        eo = doc.get("eoNumber") or doc.get("EoNumber") or doc.get("id")
        print(f"[{i}/{len(awarding)}] Указ № {num} ({eo})", flush=True)

        try:
            pdf_bytes = download_pdf(eo)
            print(f"  скачано: {len(pdf_bytes)/1024:.1f} КБ", flush=True)
            text = ocr_pdf(pdf_bytes)
        except Exception as e:
            print(f"  ✗ {e}", flush=True)
            continue

        # Сохраняем полный OCR-текст — чтобы --rebuild мог перепарсить
        # без переOCR при будущих правках парсера
        raw_texts[str(eo)] = {
            "number": num,
            "date": date_str,
            "text": text,
        }

        parsed = parse_awardees(text, {"number": num, "date": date_str, "eo": eo})
        all_awardees.extend(parsed)
        print(f"  извлечено записей: {len(parsed)}", flush=True)

    result = build_result_from_awardees(all_awardees, len(docs), len(awarding))
    result["date"] = date_str
    result["generated_at"] = datetime.utcnow().isoformat() + "Z"
    result["raw_texts"] = raw_texts  # ← новое поле
    print(f"✓ Из СЗФО: {result['stats']['szfo']}", flush=True)
    return result


def rebuild_report_from_json(json_data):
    """Пересобирает отчёт из сохранённого JSON, применяя актуальные паттерны.

    Стратегия:
    1. Если в JSON есть `raw_texts` (полный OCR-текст указа) — прогоняем через
       АКТУАЛЬНЫЙ парсер. Все правки парсера (склейка многострочных заголовков,
       новые splitter-маркеры и т.п.) применятся. Без OCR — за миллисекунды.
    2. Если raw_texts нет (старый JSON) — используем сохранённый all_awardees,
       переприменяем нормализацию должностей и матчер регионов. Правки
       структуры извлечения НЕ применятся — для этого нужен новый OCR.
    """
    raw_texts = json_data.get("raw_texts", {})
    date_str = json_data.get("date", "")

    if raw_texts:
        # Полный перепарсинг из сохранённого OCR-текста
        all_awardees = []
        for eo, entry in raw_texts.items():
            text = entry.get("text", "")
            num = entry.get("number", "?")
            decree_date = entry.get("date", date_str)
            parsed = parse_awardees(text, {"number": num, "date": decree_date, "eo": eo})
            all_awardees.extend(parsed)
    else:
        # Fallback: старый формат без raw_texts — работаем с готовыми записями
        all_awardees = json_data.get("all_awardees", [])
        if not all_awardees:
            return json_data

    docs_count = json_data.get("stats", {}).get("documents", 0)
    awarding_count = json_data.get("stats", {}).get("awarding", 0)
    new_result = build_result_from_awardees(all_awardees, docs_count, awarding_count)
    new_result["date"] = date_str
    new_result["generated_at"] = json_data.get("generated_at", "")
    if raw_texts:
        new_result["raw_texts"] = raw_texts  # сохраняем для будущих rebuild
    # Метку пересборки меняем, только если данные действительно изменились —
    # иначе каждая пересборка давала бы «пустой» коммит из одних меток времени
    def _content(d):
        return {k: v for k, v in d.items() if k not in ("rebuilt_at", "generated_at")}
    if _content(new_result) == _content(json_data) and json_data.get("rebuilt_at"):
        new_result["rebuilt_at"] = json_data["rebuilt_at"]
    else:
        new_result["rebuilt_at"] = datetime.utcnow().isoformat() + "Z"
    return new_result


# ═══════════════════════════════════════════════════════════════════════
# CSS + HTML-РЕНДЕРЫ (без изменений в стиле)
# ═══════════════════════════════════════════════════════════════════════
def decree_kind(number):
    """«Распоряжение» для номеров вида 316-рп, иначе «Указ»."""
    return "Распоряжение" if re.search(r"рп\s*$", str(number or ""), re.IGNORECASE) else "Указ"


def source_url(decree, page=None):
    """Прямая ссылка на PDF документа на pravo.gov.ru (с переходом на страницу)."""
    eo = str((decree or {}).get("eo") or "").strip()
    if not eo or eo == "?":
        return None
    url = f"{API_BASE}/file/pdf?eoNumber={eo}"
    if page:
        url += f"#page={int(page)}"
    return url


def render_decree_line(p):
    """HTML-строка с реквизитами документа и ссылкой на PDF-оригинал."""
    esc = html_module.escape
    d = p.get("decree") or {}
    number = str(d.get("number", "?"))
    label = f'{decree_kind(number)} № {esc(number)} от {esc(str(d.get("date", "")))}'
    url = source_url(d, p.get("page"))
    if not url:
        return f'<div class="decree">{label}</div>'
    page_txt = f', стр. {int(p["page"])}' if p.get("page") else ""
    return (f'<div class="decree">{label} · '
            f'<a class="source-link" href="{esc(url)}" target="_blank" rel="noopener">'
            f'PDF-оригинал{page_txt}&nbsp;↗</a></div>')


def render_fio(p):
    """ФИО или «Коллектив» с пометкой-организацией."""
    esc = html_module.escape
    if p.get("kind") == "collective":
        return ('<div class="fio">Коллектив '
                '<span class="kind-badge">организация</span></div>')
    if p.get("kind") == "city":
        return (f'<div class="fio">{esc(p.get("fio", ""))} '
                '<span class="kind-badge">населённый пункт</span></div>')
    return f'<div class="fio">{esc(p.get("fio", ""))}</div>'


BASE_CSS = """
:root {
  color-scheme: light dark;
  --bg: #f7f3ec; --card: #ffffff; --soft: #faf7f1; --line: #ebe4d6;
  --ink: #1d1a17; --muted: #6f685f; --faint: #9c9488;
  --accent: #7d1e2a; --accent-deep: #5c1620; --on-accent: #ffffff;
  --gold: #b08a3e; --gold-ink: #8a6a2a; --gold-soft: rgba(176,138,62,.14);
  --dot-empty: #ebe4d6; --dot-award: #d6b263; --btn: #7d1e2a; --btn-hover: #5c1620;
  --serif: "PT Serif", Georgia, "Times New Roman", serif;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #15120f; --card: #1d1915; --soft: #231e19; --line: #322b24;
    --ink: #ece6dc; --muted: #a8a094; --faint: #7d756a;
    --accent: #e0969a; --accent-deep: #f0c4c0; --on-accent: #1d1915;
    --gold: #c9a258; --gold-ink: #d4b06a; --gold-soft: rgba(201,162,88,.16);
    --dot-empty: #322b24; --dot-award: #a8853c; --btn: #9a3040; --btn-hover: #b03a4b;
  }
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: var(--sans); background: var(--bg); color: var(--ink);
       font-size: 15px; line-height: 1.55; min-height: 100vh;
       -webkit-font-smoothing: antialiased; }
a { color: var(--accent); }
.shell { max-width: 880px; margin: 0 auto; padding: 40px 20px 72px; }
.nav { margin-bottom: 22px; font-size: 14px; }
.nav a { color: var(--muted); text-decoration: none; transition: color .15s; }
.nav a:hover { color: var(--accent); }

.report { background: var(--card); border: 1px solid var(--line); border-radius: 14px;
          padding: 52px 60px 40px; }
.report-head { text-align: center; margin-bottom: 30px; }
.eyebrow { font-size: 11.5px; font-weight: 600; letter-spacing: .14em;
           text-transform: uppercase; color: var(--gold-ink); margin-bottom: 12px; }
.report-head h1 { font-family: var(--serif); font-size: 30px; font-weight: 400;
                  line-height: 1.2; color: var(--accent-deep); }
.period { font-size: 14px; color: var(--muted); margin-top: 8px; }
.rule { position: relative; width: 64px; height: 1px; background: var(--gold);
        margin: 24px auto 0; }
.rule::after { content: ""; position: absolute; left: 50%; top: 50%; width: 7px; height: 7px;
               background: var(--card); border: 1px solid var(--gold);
               transform: translate(-50%, -50%) rotate(45deg); }

.report-stats { display: flex; margin-bottom: 34px;
                border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
.stat { flex: 1; text-align: center; padding: 18px 10px; }
.stat + .stat { border-left: 1px solid var(--line); }
.stat-value { font-family: var(--serif); font-size: 30px; line-height: 1; color: var(--accent);
              font-variant-numeric: lining-nums tabular-nums; }
.stat-label { font-size: 11px; color: var(--muted); text-transform: uppercase;
              letter-spacing: .08em; margin-top: 8px; }

.region-block { margin-bottom: 36px; }
.region-header { display: flex; align-items: baseline; gap: 12px; padding-bottom: 8px;
                 border-bottom: 1px solid var(--line); margin-bottom: 6px; }
.region-header h2,
.region-header a.region-link { font-family: var(--serif); font-size: 21px; font-weight: 400;
                               color: var(--accent-deep); text-decoration: none; flex: 1; }
.region-header a.region-link:hover { color: var(--accent); }
.region-header a.region-link::after { content: ""; display: inline-block; width: 8px; height: 8px;
      margin-left: 10px; vertical-align: 3px; border-top: 1.5px solid var(--gold);
      border-right: 1.5px solid var(--gold); transform: rotate(45deg); }
.region-header .count { font-size: 12px; color: var(--accent); background: var(--gold-soft);
                        padding: 1px 9px; border-radius: 999px;
                        font-variant-numeric: tabular-nums; }
.award-group { margin-top: 18px; }
.award-title { font-size: 11.5px; font-weight: 600; letter-spacing: .08em; line-height: 1.45;
               color: var(--gold-ink); text-transform: uppercase; margin-bottom: 2px; }
.awardee { padding: 10px 0 11px; border-bottom: 1px solid var(--line); }
.awardee:last-child { border-bottom: none; }
.fio { font-weight: 600; font-size: 15.5px; color: var(--ink); }
.position { font-size: 13.5px; color: var(--muted); margin-top: 2px; }
.decree { font-size: 12px; color: var(--faint); margin-top: 4px; }
.source-link { color: var(--accent); text-decoration: none; white-space: nowrap;
               border-bottom: 1px solid var(--gold-soft); transition: border-color .15s; }
.source-link:hover { border-bottom-color: var(--accent); }
.kind-badge { display: inline-block; margin-left: 6px; padding: 1px 8px;
              font-size: 10.5px; font-weight: 500; color: var(--gold-ink);
              background: var(--gold-soft); border-radius: 999px; vertical-align: 2px; }

.no-results { text-align: center; padding: 36px 20px 44px; color: var(--muted);
              font-family: var(--serif); font-size: 17px; }
.report-footer { margin-top: 36px; padding-top: 18px; border-top: 1px solid var(--line);
                 text-align: center; font-size: 12px; line-height: 1.7; color: var(--faint); }
.report-footer a { color: var(--muted); }

.filter-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
              margin: -8px 0 26px; }
.filter-bar .filter-label { font-size: 11px; color: var(--muted); text-transform: uppercase;
                            letter-spacing: .08em; padding-right: 4px; }
.filter-btn { font: inherit; font-size: 13px; padding: 5px 12px; cursor: pointer;
              border: 1px solid var(--line); background: var(--card); color: var(--ink);
              border-radius: 999px; transition: border-color .15s, background .15s; }
.filter-btn:hover { border-color: var(--gold); }
.filter-btn.active { background: var(--accent); color: var(--on-accent); border-color: var(--accent); }
.filter-btn .badge { margin-left: 6px; color: var(--faint); font-size: 12px;
                     font-variant-numeric: tabular-nums; }
.filter-btn.active .badge { color: var(--on-accent); opacity: .75; }

.region-nav { margin-bottom: 30px; }
.region-nav .title { font-size: 11px; color: var(--muted); text-transform: uppercase;
                     letter-spacing: .08em; margin-bottom: 8px; }
.region-nav .pills { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
                     column-gap: 28px; }
.region-pill { display: flex; align-items: baseline; gap: 10px;
               padding: 9px 4px 9px 2px; border-bottom: 1px solid var(--line);
               color: var(--ink); text-decoration: none; font-size: 14.5px;
               -webkit-tap-highlight-color: transparent;
               transition: color .15s, background .15s; }
.region-pill .name { flex: 1; }
.region-pill::after { content: ""; width: 7px; height: 7px; flex-shrink: 0; margin-right: 3px;
                      border-top: 1.5px solid var(--gold); border-right: 1.5px solid var(--gold);
                      align-self: center; transform: rotate(45deg); transition: transform .15s; }
.region-pill:hover { color: var(--accent); }
.region-pill:hover::after { transform: translateX(3px) rotate(45deg); }
.region-pill:active { background: var(--soft); }
.region-pill.active { color: var(--accent); font-weight: 600; }
.region-pill .badge { color: var(--faint); font-size: 13px; font-variant-numeric: tabular-nums; }
.region-pill:hover .badge, .region-pill.active .badge { color: var(--accent); }

.timeline-item { display: grid; grid-template-columns: 132px 1fr; column-gap: 24px;
                 padding: 16px 0; border-bottom: 1px solid var(--line); }
.timeline-item:last-of-type { border-bottom: none; }
.timeline-item > * { grid-column: 2; }
.timeline-date { grid-column: 1; grid-row: 1 / span 4; padding-top: 1px;
                 font-family: var(--serif); font-size: 15px; }
.timeline-date a { color: var(--muted); text-decoration: none; }
.timeline-date a:hover { color: var(--accent); }
.timeline-item .award-name { font-size: 11.5px; font-weight: 600; letter-spacing: .08em;
                             color: var(--gold-ink); text-transform: uppercase; margin-bottom: 3px; }

@media (max-width: 640px) {
  body { font-size: 14.5px; }
  .shell { padding: 22px 14px 48px; }
  .report { padding: 30px 20px 24px; border-radius: 12px; }
  .report-head h1 { font-size: 25px; }
  .stat { padding: 14px 4px; }
  .stat-value { font-size: 24px; }
  .stat-label { font-size: 10px; letter-spacing: .04em; }
  .region-nav .pills { grid-template-columns: 1fr; }
  .region-pill { padding: 12px 4px 12px 2px; font-size: 15px; }
  .timeline-item { grid-template-columns: 1fr; }
  .timeline-date { grid-column: 1; grid-row: auto; font-size: 14px; margin-bottom: 4px; }
  .timeline-item > * { grid-column: 1; }
}
"""


def render_report_html(d):
    esc = html_module.escape
    display_date = format_display_date(d["date"])

    stats_html = ""
    for val, lbl in [(d["stats"]["documents"], "Документов за день"),
                     (d["stats"]["awarding"], "Наградных указов"),
                     (d["stats"]["szfo"], "Награждённых СЗФО")]:
        stats_html += f'<div class="stat"><div class="stat-value">{val}</div>' \
                      f'<div class="stat-label">{lbl}</div></div>'

    filter_html = ""
    regions_html = ""
    if d["regions"]:
        filter_buttons = [
            '<button class="filter-btn active" data-region="all">Все<span class="badge">'
            + str(d["stats"]["szfo"]) + '</span></button>'
        ]
        for r in d["regions"]:
            slug = REGION_SLUG[r["name"]]
            filter_buttons.append(
                f'<button class="filter-btn" data-region="{slug}">{esc(r["name"])}'
                f'<span class="badge">{r["count"]}</span></button>'
            )
        filter_html = f'''
        <div class="filter-bar">
          <span class="filter-label">Регион:</span>
          {"".join(filter_buttons)}
        </div>'''

        for r in d["regions"]:
            slug = REGION_SLUG[r["name"]]
            regions_html += f'<div class="region-block" data-region="{slug}">' \
                            f'<div class="region-header">' \
                            f'<a class="region-link" href="../regions/{slug}.html">{esc(r["name"])}</a>' \
                            f'<span class="count">{r["count"]}</span></div>'
            for a in r["awards"]:
                regions_html += f'<div class="award-group">' \
                                f'<div class="award-title">{esc(a["title"])}</div>'
                for p_ in a["people"]:
                    pos = (p_.get("position_org") or "")
                    regions_html += f'<div class="awardee">' \
                                    f'{render_fio(p_)}' \
                                    f'<div class="position">{esc(pos)}</div>' \
                                    f'{render_decree_line(p_)}</div>'
                regions_html += '</div>'
            regions_html += '</div>'
    else:
        regions_html = '<div class="no-results">За выбранную дату награждённых ' \
                       'из регионов СЗФО не найдено</div>'

    filter_js = """
    <script>
    (function(){
      const btns = document.querySelectorAll('.filter-btn');
      const blocks = document.querySelectorAll('.region-block');
      btns.forEach(btn => btn.addEventListener('click', () => {
        const target = btn.dataset.region;
        btns.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        blocks.forEach(block => {
          block.style.display = (target === 'all' || block.dataset.region === target) ? '' : 'none';
        });
      }));
    })();
    </script>"""

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f7f3ec" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#15120f" media="(prefers-color-scheme: dark)">
<title>Дайджест СЗФО за {esc(d["date"])}</title>
<style>{BASE_CSS}</style>
</head>
<body>
<div class="shell">
  <div class="nav"><a href="../index.html">← Все дайджесты</a></div>
  <div class="report">
    <div class="report-head">
      <div class="eyebrow">Дайджест наградных указов СЗФО</div>
      <h1>{esc(display_date)}</h1>
      <div class="period">{esc(format_weekday(d["date"]))}</div>
      <div class="rule"></div>
    </div>
    <div class="report-stats">{stats_html}</div>
    {filter_html}
    {regions_html}
    <div class="report-footer">
      Источник: <a href="http://publication.pravo.gov.ru/documents/daily"
                    target="_blank" rel="noopener">publication.pravo.gov.ru</a> ·
      всего в документах награждённых: {d["stats"]["awardees"]}, из них по 10 регионам СЗФО: {d["stats"]["szfo"]}<br>
      Обновлено {esc(format_msk(d.get("generated_at", "")))}
    </div>
  </div>
</div>
{filter_js}
</body>
</html>"""


def render_region_html(region_name, people, all_region_counts):
    esc = html_module.escape

    date_from = min(p["iso_date"] for p in people) if people else "—"
    date_to = max(p["iso_date"] for p in people) if people else "—"

    nav_pills = []
    for name in REGION_ORDER:
        cnt = all_region_counts.get(name, 0)
        if cnt == 0:
            continue
        slug = REGION_SLUG[name]
        active = " active" if name == region_name else ""
        nav_pills.append(
            f'<a class="region-pill{active}" href="{esc(slug)}.html">'
            f'<span class="name">{esc(name)}</span><span class="badge">{cnt}</span></a>'
        )
    nav_html = f'''
    <div class="region-nav">
      <div class="title">Другие регионы СЗФО</div>
      <div class="pills">{"".join(nav_pills)}</div>
    </div>''' if nav_pills else ""

    items_html = ""
    for p in people:
        pos = (p.get("position_org") or "")
        iso_date = p["iso_date"]
        display = format_display_date(iso_date)
        items_html += f'''
        <div class="timeline-item">
          <div class="timeline-date">
            <a href="../reports/{esc(iso_date)}.html">{esc(display)}</a>
          </div>
          <div class="award-name">{esc(p["award"])}</div>
          {render_fio(p)}
          <div class="position">{esc(pos)}</div>
          {render_decree_line(p)}
        </div>'''

    if not items_html:
        items_html = '<div class="no-results">Награждённые из этого региона в архиве не найдены.</div>'

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f7f3ec" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#15120f" media="(prefers-color-scheme: dark)">
<title>{esc(region_name)} — Мониторинг СЗФО</title>
<style>{BASE_CSS}</style>
</head>
<body>
<div class="shell">
  <div class="nav"><a href="../index.html">← Все дайджесты</a></div>
  <div class="report">
    <div class="report-head">
      <div class="eyebrow">Регион СЗФО</div>
      <h1>{esc(region_name)}</h1>
      <div class="period">{len(people)} {_plural(len(people), "награждённый", "награждённых", "награждённых")} ·
        с {esc(format_display_date(date_from))} по {esc(format_display_date(date_to))}</div>
      <div class="rule"></div>
    </div>
    {nav_html}
    {items_html}
    <div class="report-footer">
      Источник: <a href="http://publication.pravo.gov.ru/documents/daily"
                    target="_blank" rel="noopener">publication.pravo.gov.ru</a>
    </div>
  </div>
</div>
</body>
</html>"""


MONTHS_NOM = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль",
              "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]


def _plural(n, one, few, many):
    n = abs(n) % 100
    if 11 <= n <= 14:
        return many
    return {1: one, 2: few, 3: few, 4: few}.get(n % 10, many)


def render_month_groups(entries):
    """Дни, сгруппированные по месяцам в раскрывающиеся блоки <details>.
    В заголовке месяца — итоги и мини-календарь из точек (одна на день)."""
    import calendar
    esc = html_module.escape
    by_month = {}
    for e in entries:
        by_month.setdefault(e["date"][:7], []).append(e)

    chevron = ('<svg class="month-chevron" viewBox="0 0 20 20" aria-hidden="true">'
               '<path d="M7 4l6 6-6 6" fill="none" stroke="currentColor" '
               'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    out = []
    for i, ym in enumerate(sorted(by_month, reverse=True)):
        days = sorted(by_month[ym], key=lambda x: x["date"], reverse=True)
        year, month = int(ym[:4]), int(ym[5:7])
        n_days = len(days)
        n_award = sum(1 for e in days if e["stats"]["awarding"] > 0)
        n_szfo = sum(e["stats"]["szfo"] for e in days)

        # Мини-календарь: все дни месяца по порядку
        by_day = {int(e["date"][8:10]): e for e in days}
        last = max(by_day)
        dots = []
        for d in range(1, max(last, 1) + 1):
            e = by_day.get(d)
            iso = f"{ym}-{d:02d}"
            if not e:
                cls, tip = "nodata", "нет данных"
            elif e["stats"]["szfo"] > 0:
                cls, tip = "szfo", f'из СЗФО: {e["stats"]["szfo"]}'
            elif e["stats"]["awarding"] > 0:
                cls, tip = "award", "указы без СЗФО"
            else:
                cls, tip = "", "указов нет"
            dots.append(f'<i class="{cls}" title="{d} — {tip}"></i>')

        stats = [f'<span><b>{n_days}</b> {_plural(n_days, "день", "дня", "дней")}</span>']
        if n_award:
            stats.append(f'<span><b>{n_award}</b> {_plural(n_award, "день", "дня", "дней")} с указами</span>')
            stats.append(f'<span><b>{n_szfo}</b> из СЗФО</span>')
        else:
            stats.append('<span class="muted">наградных указов нет</span>')

        rows = []
        for e in days:
            szfo, awarding = e["stats"]["szfo"], e["stats"]["awarding"]
            if szfo:
                tail = (f'<span>{awarding} {_plural(awarding, "указ", "указа", "указов")}</span>'
                        f'<span class="chip">{szfo} из СЗФО</span>')
            elif awarding:
                tail = (f'<span>{awarding} {_plural(awarding, "указ", "указа", "указов")}</span>'
                        f'<span class="nil">без СЗФО</span>')
            else:
                tail = '<span class="nil">указов нет</span>'
            cls = " empty" if szfo == 0 else ""
            cls += " nil" if awarding == 0 else ""
            rows.append(f"""
          <a class="entry{cls}" data-awarding="{1 if awarding else 0}"
             data-szfo="{1 if szfo else 0}" href="reports/{esc(e['date'])}.html">
            <div class="entry-date">{esc(format_display_date(e['date']))}</div>
            <div class="entry-stats">{tail}</div>
          </a>""")

        out.append(f"""
      <details class="month" data-month="{ym}"{' open' if i == 0 else ''}>
        <summary>
          {chevron}
          <span class="month-name">{MONTHS_NOM[month - 1]} {year}</span>
          <span class="month-stats">{''.join(stats)}</span>
          <span class="month-strip" aria-hidden="true">{''.join(dots)}</span>
        </summary>
        <div class="month-days">{''.join(rows)}
        </div>
      </details>""")

    legend = ('<div class="month-legend">'
              '<span><i class="szfo"></i>есть награждённые из СЗФО</span>'
              '<span><i class="award"></i>указы без СЗФО</span>'
              '<span><i></i>наградных указов нет</span></div>')
    return legend + "".join(out)


def subscribe_url():
    """Ссылка на Telegram-канал для кнопки «Подписаться» (переменная репозитория
    SUBSCRIBE_URL). Принимаются только ссылки Telegram; пусто — кнопки нет."""
    url = os.environ.get("SUBSCRIBE_URL", "").strip()
    if url.startswith("@"):
        url = "https://t.me/" + url[1:]
    if re.match(r"^https://(?:t\.me|telegram\.me)/[A-Za-z0-9_+/\-]+$", url):
        return url
    if url:
        print(f"  ⚠ SUBSCRIBE_URL не похож на ссылку Telegram — кнопка не показана", flush=True)
    return ""


def render_subscribe_button():
    url = subscribe_url()
    if not url:
        return ""
    esc = html_module.escape
    return f'''
    <a class="subscribe-btn" href="{esc(url)}" target="_blank" rel="noopener">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21.4 4.6 2.9 11.7c-1.3.5-1.2 1.3-.2 1.6l4.7 1.5 1.8 5.6c.2.7.4.9.9.9.4 0 .6-.2.9-.5l2.3-2.2 4.7 3.5c.9.5 1.5.2 1.7-.8l3.1-14.5c.3-1.3-.5-1.9-1.4-1.6zM9.6 14.4l-.4 4-1.5-4.6 10.6-6.7-8.7 7.3z" fill="currentColor"/></svg>
      Подписаться на уведомления
    </a>
    <div class="subscribe-note">Ежедневная сводка о награждённых из СЗФО — в Telegram</div>'''


def render_news_banner():
    """Баннер-переход ко второму потоку (news.html): три последних события перелистываются,
    справа — живые счётчики за 30 дней из data/news/events.json."""
    esc = html_module.escape
    path = Path("data/news/events.json")
    events = []
    if path.exists():
        try:
            events = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            events = []
    today = msk_today()
    month_ago = (today - timedelta(days=30)).isoformat()
    recent = [e for e in events if e.get("date", "") >= month_ago]
    appointments = sum(1 for e in recent if e.get("type") in ("appointment", "leave"))
    titles = sum(1 for e in recent if e.get("type") == "title")
    other = len(recent) - appointments - titles
    latest = sorted(events, key=lambda e: (e.get("date", ""), e.get("rank", 9) * -1), reverse=True)[:3]

    if latest:
        slides = []
        for e in latest:
            src = esc(e.get("source", ""))
            when = esc(format_display_date(e["date"])) if e.get("date") else ""
            slides.append(f'<div class="nb-slide">{esc(e.get("title", ""))}'
                          f'<small>{esc(e.get("region", ""))}{" · " + src if src else ""}{" · " + when if when else ""}</small></div>')
        n = len(slides)
        stage = f'<div class="nb-stage nb-n{n}">{"".join(slides)}</div>'
        dots = f'<div class="nb-dots nb-n{n}" aria-hidden="true">{"<i></i>" * n}</div>' if n > 1 else ""
    else:
        stage = ('<div class="nb-stage nb-static"><div class="nb-slide">Новые руководители и заместители в органах власти, '
                 'ведомствах, учреждениях и крупнейших компаниях СЗФО, региональные и генеральские звания</div></div>')
        dots = ""

    def stat(n, one, few, many):
        return (f'<div class="nb-stat"><div class="nb-num" data-count="{n}">{n}</div>'
                f'<div class="nb-cap">{_plural(n, one, few, many)} за 30 дней</div></div>')
    stats = stat(appointments, "назначение", "назначения", "назначений")
    stats += stat(titles, "звание", "звания", "званий")
    if other:
        stats += stat(other, "другое событие", "других события", "других событий")

    return f'''
  <a class="news-banner" href="news.html" aria-label="Перейти к новостям: Значимые события">
    <div class="news-banner-body">
      <div class="eyebrow">Второй поток · новости регионов</div>
      <div class="news-banner-title">Значимые события</div>
      {stage}
      {dots}
    </div>
    <div class="nb-stats">{stats}</div>
  </a>'''


def render_index_html(index_data, region_counts):
    esc = html_module.escape
    entries = sorted(index_data["reports"], key=lambda x: x["date"], reverse=True)

    nav_pills = []
    for name in REGION_ORDER:
        cnt = region_counts.get(name, 0)
        if cnt == 0:
            continue
        slug = REGION_SLUG[name]
        nav_pills.append(
            f'<a class="region-pill" href="regions/{esc(slug)}.html">'
            f'<span class="name">{esc(name)}</span><span class="badge">{cnt}</span></a>'
        )
    nav_html = f'''
    <div class="region-nav">
      <div class="title">Регионы · награждённых за всё время</div>
      <div class="pills">{"".join(nav_pills)}</div>
    </div>''' if nav_pills else ""

    # Считаем счётчики для панели фильтров
    total_all = len(entries)
    total_awarding = sum(1 for e in entries if e["stats"]["awarding"] > 0)
    total_szfo_days = sum(1 for e in entries if e["stats"]["szfo"] > 0)

    rows_html = render_month_groups(entries)
    if not entries:
        rows_html = '<div class="no-results">Дайджесты пока не сгенерированы.</div>'

    # Панель фильтров — три сегмента со счётчиками
    filters_html = f'''
    <div class="index-filter" role="tablist" aria-label="Фильтр дней">
      <button class="index-filter-btn active" data-filter="all" role="tab" aria-selected="true">
        Все<span class="badge">{total_all}</span>
      </button>
      <button class="index-filter-btn" data-filter="awarding" role="tab" aria-selected="false">
        С наградными указами<span class="badge">{total_awarding}</span>
      </button>
      <button class="index-filter-btn" data-filter="szfo" role="tab" aria-selected="false">
        С награждёнными СЗФО<span class="badge">{total_szfo_days}</span>
      </button>
    </div>
    <div class="index-filter-empty" hidden>В этом фильтре нет дней.</div>
    <div class="months-toolbar">
      <button type="button" class="months-toggle" id="months-toggle">Развернуть все месяцы</button>
    </div>
    '''

    total_szfo = sum(e["stats"]["szfo"] for e in entries)
    last_update = index_data.get("updated_at", "")

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f7f3ec" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#15120f" media="(prefers-color-scheme: dark)">
<title>Мониторинг наградных указов СЗФО</title>
<style>
{BASE_CSS}
.hero {{ text-align: center; padding: 28px 0 40px; }}
.hero h1 {{ font-family: var(--serif); font-size: 36px; font-weight: 400; line-height: 1.15;
           color: var(--accent-deep); letter-spacing: -.01em; }}
.hero .sub {{ font-size: 14px; color: var(--muted); margin-top: 10px; }}
.hero .sub a {{ color: inherit; text-decoration: none; border-bottom: 1px solid var(--line); }}
.hero .sub a:hover {{ color: var(--accent); border-bottom-color: var(--accent); }}
.hero .rule::after {{ background: var(--bg); }}
.summary {{ display: flex; justify-content: center; gap: 0; margin-top: 26px; }}
.summary .stat {{ flex: 0 1 220px; padding: 2px 16px; }}
.summary .stat-value {{ font-size: 34px; }}
.subscribe-btn {{ display: inline-flex; align-items: center; gap: 9px; margin-top: 28px;
                  padding: 11px 22px; border-radius: 999px; background: var(--btn);
                  color: #fff; font-size: 14.5px; font-weight: 500; text-decoration: none;
                  transition: background .15s, transform .15s; }}
.subscribe-btn:hover {{ background: var(--btn-hover); transform: translateY(-1px); }}
.subscribe-btn:focus-visible {{ outline: 2px solid var(--gold); outline-offset: 3px; }}
.subscribe-btn svg {{ width: 18px; height: 18px; }}
.subscribe-note {{ font-size: 12.5px; color: var(--faint); margin-top: 9px; }}
.entries {{ display: flex; flex-direction: column; gap: 10px; }}
.month {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px;
         overflow: hidden; }}
.month.hidden {{ display: none; }}
.month > summary {{ list-style: none; cursor: pointer; display: grid;
                   grid-template-columns: auto 1fr auto; align-items: center;
                   gap: 8px 14px; padding: 16px 20px; user-select: none;
                   transition: background .15s; }}
.month > summary::-webkit-details-marker {{ display: none; }}
.month > summary:hover {{ background: var(--soft); }}
.month > summary:focus-visible {{ outline: 2px solid var(--gold); outline-offset: -2px; }}
.month[open] > summary {{ border-bottom: 1px solid var(--line); }}
.month-chevron {{ width: 16px; height: 16px; color: var(--gold);
                  transition: transform .2s; flex-shrink: 0; }}
.month[open] .month-chevron {{ transform: rotate(90deg); }}
.month-name {{ font-family: var(--serif); font-size: 19px; color: var(--accent-deep); }}
.month-stats {{ display: flex; flex-wrap: wrap; justify-content: flex-end;
                gap: 4px 14px; font-size: 12.5px; color: var(--muted); }}
.month-stats b {{ color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }}
.month-stats .muted {{ color: var(--faint); }}
.month-strip {{ grid-column: 2 / 4; display: flex; flex-wrap: wrap; gap: 3px; }}
.month-strip i, .month-legend i {{ width: 8px; height: 8px; border-radius: 50%;
                                   background: var(--dot-empty); }}
.month-strip i.award, .month-legend i.award {{ background: var(--dot-award); }}
.month-strip i.szfo, .month-legend i.szfo {{ background: var(--accent); }}
.month-strip i.nodata {{ background: transparent; box-shadow: inset 0 0 0 1px var(--dot-empty); }}
.month-legend {{ display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12px;
                 color: var(--muted); margin: 0 2px 12px; }}
.month-legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
.months-toolbar {{ display: flex; justify-content: flex-end; margin: -4px 0 4px; }}
.months-toggle {{ border: none; background: none; color: var(--muted); font: inherit;
                  font-size: 13px; cursor: pointer; padding: 4px 2px; }}
.months-toggle:hover {{ color: var(--accent); }}
.entry {{ display: flex; justify-content: space-between; align-items: center; gap: 12px;
         padding: 12px 20px 12px 50px; border-bottom: 1px solid var(--line);
         color: inherit; text-decoration: none; transition: background .15s; }}
.entry:hover {{ background: var(--soft); }}
.entry:last-child {{ border-bottom: none; }}
.entry-date {{ font-family: var(--serif); font-size: 16px; color: var(--ink); }}
.entry-stats {{ display: flex; align-items: center; gap: 12px; font-size: 13px;
               color: var(--muted); white-space: nowrap; font-variant-numeric: tabular-nums; }}
.entry-stats .chip {{ color: var(--on-accent); background: var(--accent); font-weight: 600;
                      font-size: 12px; padding: 2px 10px; border-radius: 999px; }}
.entry-stats .nil {{ color: var(--faint); }}
.entry.nil {{ padding-top: 8px; padding-bottom: 8px; }}
.entry.nil .entry-date {{ font-size: 14.5px; color: var(--faint); }}
.entry.empty:not(.nil) .entry-date {{ color: var(--muted); }}
.entry.hidden {{ display: none; }}
.updated {{ text-align: center; font-size: 12px; color: var(--faint); margin-top: 26px; }}

/* Баннер второго потока */
.news-banner {{ display: grid; grid-template-columns: 1fr auto; gap: 24px; margin: 0 0 30px;
                padding: 22px 26px; background: var(--card); border: 1px solid var(--line);
                border-radius: 14px; color: inherit; text-decoration: none; position: relative; overflow: hidden;
                transition: border-color .2s, box-shadow .2s; }}
.news-banner::before {{ content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--gold);
                        transform: scaleY(.35); transform-origin: top; transition: transform .35s ease; }}
.news-banner:hover {{ border-color: var(--gold); box-shadow: 0 8px 24px -16px rgba(0,0,0,.35); }}
.news-banner:hover::before {{ transform: scaleY(1); }}
.news-banner .eyebrow {{ margin-bottom: 6px; }}
.news-banner-body {{ min-width: 0; }}
.news-banner-title {{ font-family: var(--serif); font-size: 23px; line-height: 1.2; color: var(--accent-deep); margin-bottom: 14px; }}
.nb-stage {{ position: relative; height: 50px; }}
.nb-slide {{ position: absolute; inset: 0; font-size: 14px; line-height: 1.45; color: var(--ink); opacity: 0;
             overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }}
.nb-slide small {{ display: block; color: var(--faint); font-size: 12px; margin-top: 3px; }}
.nb-static .nb-slide {{ opacity: 1; color: var(--muted); font-size: 13.5px; }}
.nb-n1 .nb-slide {{ opacity: 1; }}
.nb-n2 .nb-slide {{ animation: nb-flip 10s infinite; }}
.nb-n3 .nb-slide {{ animation: nb-flip 15s infinite; }}
.nb-n2 .nb-slide:nth-child(2), .nb-n3 .nb-slide:nth-child(2) {{ animation-delay: 5s; }}
.nb-n3 .nb-slide:nth-child(3) {{ animation-delay: 10s; }}
.nb-n2 .nb-slide {{ animation-name: nb-flip2; }}
@keyframes nb-flip {{ 0% {{ opacity: 0; transform: translateY(8px); }} 4%, 30% {{ opacity: 1; transform: none; }}
                      34%, 100% {{ opacity: 0; transform: translateY(-8px); }} }}
@keyframes nb-flip2 {{ 0% {{ opacity: 0; transform: translateY(8px); }} 6%, 45% {{ opacity: 1; transform: none; }}
                       51%, 100% {{ opacity: 0; transform: translateY(-8px); }} }}
.nb-dots {{ display: flex; gap: 6px; margin-top: 12px; }}
.nb-dots i {{ width: 18px; height: 2px; background: var(--line); border-radius: 1px; position: relative; overflow: hidden; }}
.nb-dots i::after {{ content: ""; position: absolute; inset: 0; background: var(--gold); transform: translateX(-100%); }}
.nb-n3.nb-dots i::after {{ animation: nb-bar3 15s infinite; }}
.nb-n2.nb-dots i::after {{ animation: nb-bar2 10s infinite; }}
.nb-dots i:nth-child(2)::after {{ animation-delay: 5s; }}
.nb-dots i:nth-child(3)::after {{ animation-delay: 10s; }}
@keyframes nb-bar3 {{ 0% {{ transform: translateX(-100%); }} 33.3% {{ transform: translateX(0); }} 33.4%, 100% {{ transform: translateX(100%); }} }}
@keyframes nb-bar2 {{ 0% {{ transform: translateX(-100%); }} 50% {{ transform: translateX(0); }} 50.1%, 100% {{ transform: translateX(100%); }} }}
.nb-stats {{ display: flex; flex-direction: column; justify-content: center; gap: 14px; padding-left: 24px;
             border-left: 1px solid var(--line); min-width: 128px; }}
.nb-num {{ font-family: var(--serif); font-size: 30px; line-height: 1; color: var(--accent); font-variant-numeric: tabular-nums; }}
.nb-cap {{ font-size: 11.5px; color: var(--muted); margin-top: 4px; }}
@media (prefers-reduced-motion: reduce) {{
  .nb-slide, .nb-dots i::after {{ animation: none !important; }}
  .nb-slide:first-child {{ opacity: 1; }}
  .news-banner::before {{ transition: none; }}
}}

/* Сегментированный фильтр списка дней */
.index-filter {{ display: flex; gap: 4px; margin-bottom: 12px; padding: 4px;
                 background: var(--soft); border: 1px solid var(--line); border-radius: 999px; }}
.index-filter-btn {{ flex: 1; min-width: 100px; padding: 8px 14px; border: none;
                     background: transparent; color: var(--muted); font: inherit;
                     font-size: 13.5px; border-radius: 999px; cursor: pointer;
                     transition: background .15s, color .15s; display: inline-flex;
                     align-items: center; justify-content: center; gap: 8px; white-space: nowrap; }}
.index-filter-btn:hover {{ color: var(--ink); }}
.index-filter-btn.active {{ background: var(--card); color: var(--accent-deep); font-weight: 600;
                             box-shadow: 0 1px 2px rgba(0,0,0,.08), 0 0 0 1px var(--line); }}
.index-filter-btn .badge {{ font-size: 12px; color: var(--faint); font-weight: 400;
                            font-variant-numeric: tabular-nums; }}
.index-filter-btn.active .badge {{ color: var(--accent); }}
.index-filter-empty {{ text-align: center; padding: 30px 20px; color: var(--muted); font-size: 14px;
                       background: var(--card); border: 1px dashed var(--line); border-radius: 14px; }}
@media (max-width: 640px) {{
  .hero {{ padding: 16px 0 30px; }}
  .news-banner {{ grid-template-columns: 1fr; padding: 18px 18px; gap: 14px; margin-bottom: 22px; }}
  .news-banner-title {{ font-size: 20px; }}
  .nb-stage {{ height: 60px; }}
  .nb-slide {{ -webkit-line-clamp: 3; }}
  .nb-stats {{ flex-direction: row; gap: 22px; padding-left: 0; border-left: 0; border-top: 1px solid var(--line); padding-top: 14px; }}
  .nb-num {{ font-size: 26px; }}
  .hero h1 {{ font-size: 27px; }}
  .hero .wide {{ display: none; }}
  .month-strip {{ gap: 2px; }}
  .month-strip i {{ width: 7px; height: 7px; }}
  .summary .stat-value {{ font-size: 28px; }}
  .index-filter {{ flex-direction: column; gap: 2px; border-radius: 14px; }}
  .index-filter-btn {{ min-width: 0; padding: 9px 14px; justify-content: space-between;
                       white-space: normal; border-radius: 10px; }}
  .month > summary {{ grid-template-columns: auto 1fr; padding: 14px 16px; }}
  .month-stats {{ grid-column: 2; justify-content: flex-start; }}
  .month-strip {{ grid-column: 2; }}
  .entry {{ padding: 11px 16px 11px 46px; }}
  .entry-date {{ font-size: 15px; }}
  .entry-stats {{ gap: 8px; font-size: 12px; }}
  .entry-stats > span:first-child:not(:only-child) {{ display: none; }}
}}
</style>
</head>
<body>
<div class="shell">
  <div class="hero">
    <div class="eyebrow">Северо-Западный федеральный округ<span class="wide"> · 10 регионов</span></div>
    <h1>Мониторинг наградных указов СЗФО</h1>
    <div class="sub">Указы и распоряжения Президента с
      <a href="http://publication.pravo.gov.ru/documents/daily" target="_blank"
         rel="noopener">publication.pravo.gov.ru</a></div>
    <div class="rule"></div>
    <div class="summary">
      <div class="stat"><div class="stat-value">{total_all}</div>
        <div class="stat-label">{_plural(total_all, "день", "дня", "дней")} в архиве</div></div>
      <div class="stat"><div class="stat-value">{total_szfo}</div>
        <div class="stat-label">награждённых из СЗФО</div></div>
    </div>
    {render_subscribe_button()}
  </div>
  {render_news_banner()}
  {nav_html}
  {filters_html}
  <div class="entries" id="entries-list">{rows_html}</div>
  <div class="updated">Обновлено {esc(format_msk(last_update))} · автоматически каждый день</div>
</div>
<script>
(function(){{
  // Баннер новостей: главная пересобирается только по указам, а events.json обновляется новостным прогоном
  // каждые 3 часа — поэтому при открытии страницы подтягиваем свежие события прямо из файла.
  const banner = document.querySelector('.news-banner');
  if (!banner || !window.fetch) return;
  const MONTHS = ['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря'];
  const esc = function(t){{ return String(t == null ? '' : t).replace(/[&<>"]/g, function(c){{ return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]; }}); }};
  const fmt = function(iso){{ const p = (iso || '').split('-'); return p.length === 3 ? parseInt(p[2],10) + ' ' + MONTHS[parseInt(p[1],10)-1] + ' ' + p[0] : iso; }};
  const plural = function(n, one, few, many){{ const a = n % 10, b = n % 100; return (a === 1 && b !== 11) ? one : (a >= 2 && a <= 4 && (b < 10 || b >= 20)) ? few : many; }};
  const today = new Date(Date.now() + 3 * 3600 * 1000), ago = new Date(today.getTime() - 30 * 86400 * 1000).toISOString().slice(0, 10);
  fetch('data/news/events.json?v=' + Math.floor(Date.now() / 600000), {{ cache: 'no-cache' }}).then(function(r){{ return r.ok ? r.json() : null; }}).then(function(ev){{
    if (!Array.isArray(ev)) return;
    const recent = ev.filter(function(e){{ return (e.date || '') >= ago; }});
    const app = recent.filter(function(e){{ return e.type === 'appointment' || e.type === 'leave'; }}).length;
    const ttl = recent.filter(function(e){{ return e.type === 'title'; }}).length;
    const other = recent.length - app - ttl;
    const latest = ev.slice().sort(function(a, b){{ return (b.date || '').localeCompare(a.date || '') || (a.rank || 9) - (b.rank || 9); }}).slice(0, 3);
    const body = banner.querySelector('.news-banner-body');
    const oldStage = body.querySelector('.nb-stage'), oldDots = body.querySelector('.nb-dots');
    if (latest.length) {{
      const n = latest.length;
      const stage = document.createElement('div'); stage.className = 'nb-stage nb-n' + n;
      stage.innerHTML = latest.map(function(e){{
        const meta = [e.region, e.source, e.date ? fmt(e.date) : ''].filter(Boolean).map(esc).join(' · ');
        return '<div class="nb-slide">' + esc(e.title) + '<small>' + meta + '</small></div>';
      }}).join('');
      oldStage.replaceWith(stage);
      if (oldDots) oldDots.remove();
      if (n > 1) {{ const d = document.createElement('div'); d.className = 'nb-dots nb-n' + n; d.setAttribute('aria-hidden', 'true'); d.innerHTML = '<i></i>'.repeat(n); stage.after(d); }}
    }}
    const stats = banner.querySelector('.nb-stats');
    const stat = function(n, one, few, many){{ return '<div class="nb-stat"><div class="nb-num" data-count="' + n + '">' + n + '</div><div class="nb-cap">' + plural(n, one, few, many) + ' за 30 дней</div></div>'; }};
    let h = stat(app, 'назначение', 'назначения', 'назначений') + stat(ttl, 'звание', 'звания', 'званий');
    if (other) h += stat(other, 'другое событие', 'других события', 'других событий');
    stats.innerHTML = h;
    banner.dispatchEvent(new Event('nb-refreshed'));
  }}).catch(function(){{}});
}})();
(function(){{
  // живые счётчики баннера новостей: число «отсчитывается» при появлении на экране
  const banner = document.querySelector('.news-banner');
  if (banner) banner.addEventListener('nb-refreshed', setup);
  setup();
  function setup(){{
  const nums = document.querySelectorAll('.nb-num[data-count]:not([data-done])');
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (nums.length && 'IntersectionObserver' in window && !reduce) {{
    const io = new IntersectionObserver(function(entries){{
      entries.forEach(function(en){{
        if (!en.isIntersecting) return;
        const el = en.target, target = parseInt(el.dataset.count, 10) || 0, t0 = performance.now();
        el.textContent = '0';
        (function step(t){{
          const p = Math.min(1, (t - t0) / 900), k = 1 - Math.pow(1 - p, 3);
          el.textContent = String(Math.round(target * k));
          if (p < 1) requestAnimationFrame(step);
        }})(t0);
        io.unobserve(el);
      }});
    }}, {{ threshold: .6 }});
    nums.forEach(function(el){{ el.dataset.done = '1'; io.observe(el); }});
  }}
  }}
}})();
(function(){{
  const buttons = document.querySelectorAll('.index-filter-btn');
  const entries = document.querySelectorAll('.entries .entry');
  const emptyMsg = document.querySelector('.index-filter-empty');
  const entriesList = document.getElementById('entries-list');
  const months = document.querySelectorAll('.month');
  const toggle = document.getElementById('months-toggle');
  const KEY = 'szfo-open-months';
  let current = 'all';

  // Какие месяцы раскрыты (только для фильтра «Все»), запоминаем в браузере
  function loadOpen(){{
    try {{ const v = JSON.parse(localStorage.getItem(KEY)); return Array.isArray(v) ? v : null; }}
    catch (e) {{ return null; }}
  }}
  function saveOpen(){{
    if (current !== 'all') return;
    try {{
      localStorage.setItem(KEY, JSON.stringify(
        [...months].filter(m => m.open).map(m => m.dataset.month)));
    }} catch (e) {{}}
  }}
  function updateToggle(){{
    const shown = [...months].filter(m => !m.classList.contains('hidden'));
    const allOpen = shown.length && shown.every(m => m.open);
    toggle.textContent = allOpen ? 'Свернуть все месяцы' : 'Развернуть все месяцы';
    toggle.parentElement.hidden = shown.length < 2;
  }}
  function restoreOpen(){{
    const saved = loadOpen();
    months.forEach((m, i) => {{
      m.open = saved ? saved.includes(m.dataset.month) : i === 0;
    }});
  }}

  function applyFilter(name){{
    current = name;
    let visible = 0;
    entries.forEach(el => {{
      let show = true;
      if (name === 'awarding')  show = el.dataset.awarding === '1';
      else if (name === 'szfo') show = el.dataset.szfo === '1';
      el.classList.toggle('hidden', !show);
      if (show) visible++;
    }});
    months.forEach(m => {{
      const any = m.querySelector('.entry:not(.hidden)');
      m.classList.toggle('hidden', !any);
    }});
    if (name === 'all') restoreOpen();
    else months.forEach(m => {{ m.open = !m.classList.contains('hidden'); }});
    updateToggle();
    buttons.forEach(b => {{
      const isActive = b.dataset.filter === name;
      b.classList.toggle('active', isActive);
      b.setAttribute('aria-selected', isActive ? 'true' : 'false');
    }});
    emptyMsg.hidden = visible > 0;
    entriesList.style.display = visible > 0 ? '' : 'none';
  }}

  function readFromUrl(){{
    const p = new URLSearchParams(window.location.search).get('filter');
    return (p === 'awarding' || p === 'szfo') ? p : 'all';
  }}

  function writeToUrl(name){{
    const url = new URL(window.location.href);
    if (name === 'all') url.searchParams.delete('filter');
    else url.searchParams.set('filter', name);
    history.replaceState({{}}, '', url);
  }}

  months.forEach(m => m.addEventListener('toggle', () => {{ saveOpen(); updateToggle(); }}));
  toggle.addEventListener('click', () => {{
    const shown = [...months].filter(m => !m.classList.contains('hidden'));
    const open = !shown.every(m => m.open);
    shown.forEach(m => {{ m.open = open; }});
    saveOpen(); updateToggle();
  }});

  buttons.forEach(btn => btn.addEventListener('click', () => {{
    const name = btn.dataset.filter;
    applyFilter(name);
    writeToUrl(name);
  }}));

  // Инициализация из URL при загрузке
  applyFilter(readFromUrl());
}})();
</script>
</body>
</html>"""


# ═══════════════════════════════════════════════════════════════════════
# АГРЕГАЦИЯ + СБОРКА
# ═══════════════════════════════════════════════════════════════════════
def migrate_legacy_filenames():
    """Одноразовая миграция: переименовать reports/DD.MM.YYYY.* → reports/YYYY-MM-DD.*
    и нормализовать поле date в JSON к ISO-формату.

    Такие файлы могли остаться от прогонов, где имя файла случайно писалось
    в pravo-формате. Функция чинит это, чтобы сортировка на главной странице
    работала корректно."""
    pravo_pattern = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})\.(json|html)$")
    migrated = 0
    for f in list(REPORTS_DIR.glob("*.json")) + list(REPORTS_DIR.glob("*.html")):
        m = pravo_pattern.match(f.name)
        if not m:
            continue
        d, mo, y, ext = m.groups()
        iso_date = f"{y}-{mo}-{d}"
        iso_name = f"{iso_date}.{ext}"
        target = REPORTS_DIR / iso_name

        # Если целевой ISO-файл уже есть — legacy устарел, удаляем
        if target.exists():
            print(f"  ⚠ legacy {f.name} → ISO уже есть, удаляю legacy", flush=True)
            try: f.unlink()
            except Exception: pass
            migrated += 1
            continue

        if ext == "json":
            # Нормализуем поле date внутри JSON и записываем под новым именем
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                data["date"] = iso_date
                target.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
                f.unlink()
                print(f"  → {f.name} → {iso_name} (date нормализовано)", flush=True)
            except Exception as e:
                print(f"  ⚠ {f.name}: не удалось прочитать/переписать: {e}", flush=True)
                continue
        else:
            # HTML — просто переименовать (потом при rebuild пересоздастся из JSON)
            try:
                f.rename(target)
                print(f"  → {f.name} → {iso_name}", flush=True)
            except Exception as e:
                print(f"  ⚠ {f.name}: {e}", flush=True)
                continue
        migrated += 1
    return migrated


def normalize_date_field(iso_or_pravo):
    """Приводит любую дату к ISO-формату YYYY-MM-DD."""
    if not iso_or_pravo:
        return iso_or_pravo
    s = iso_or_pravo.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return s
    m = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})$", s)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{mo}-{d}"
    return s  # если что-то ещё — возвращаем как есть


def load_all_reports():
    reports = []
    if not REPORTS_DIR.exists():
        return reports
    for json_file in sorted(REPORTS_DIR.glob("*.json")):
        if json_file.name == "index.json":
            continue
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            data["date"] = normalize_date_field(data.get("date", ""))
            reports.append(data)
        except Exception as e:
            print(f"  ⚠ Не удалось прочитать {json_file}: {e}", flush=True)
    return reports


def build_region_pages():
    print("▶ Пересборка страниц регионов…", flush=True)
    all_reports = load_all_reports()

    by_region = {}
    for report in all_reports:
        iso_date = report["date"]
        for region in report.get("regions", []):
            name = region["name"]
            if name not in REGION_SLUG:
                continue
            by_region.setdefault(name, [])
            for award in region.get("awards", []):
                for person in award.get("people", []):
                    by_region[name].append({
                        "fio": person.get("fio", ""),
                        "award": award["title"],
                        "position_org": person.get("position_org", ""),
                        "decree": person.get("decree", {"number": "?", "date": "—"}),
                        "iso_date": iso_date,
                    })

    for name in by_region:
        by_region[name].sort(key=lambda x: x["iso_date"], reverse=True)

    region_counts = {name: len(people) for name, people in by_region.items()}

    REGIONS_DIR.mkdir(exist_ok=True)
    written = 0
    for name, people in by_region.items():
        slug = REGION_SLUG[name]
        html = render_region_html(name, people, region_counts)
        (REGIONS_DIR / f"{slug}.html").write_text(html, encoding="utf-8")
        written += 1

    print(f"✓ Страниц регионов: {written}", flush=True)
    return region_counts


MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def format_msk(ts):
    """'2026-11-10T21:12:39.2Z' или '2026-11-10 21:12:39' (UTC) → '11 ноября 2026, 00:12 МСК'."""
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "").replace(" ", "T")[:19])
    except ValueError:
        return str(ts or "")
    t += timedelta(hours=3)
    return f"{t.day} {MONTHS_RU[t.month - 1]} {t.year}, {t:%H:%M} МСК"


WEEKDAYS_RU = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def format_weekday(iso_date):
    try:
        return WEEKDAYS_RU[date.fromisoformat(iso_date).weekday()]
    except ValueError:
        return ""


def format_display_date(iso_date):
    try:
        y, m, d = iso_date.split("-")
        return f"{int(d)} {MONTHS_RU[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return iso_date


def to_pravo_date(iso_date):
    y, m, d = iso_date.split("-")
    return f"{d}.{m}.{y}"


def update_index_json(iso_date, stats):
    iso_date = normalize_date_field(iso_date)
    index = {"reports": [], "updated_at": ""}
    if INDEX_JSON.exists():
        try:
            index = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Нормализуем все существующие записи к ISO
    for r in index.get("reports", []):
        r["date"] = normalize_date_field(r.get("date", ""))
    index["reports"] = [r for r in index["reports"] if r["date"] != iso_date]
    index["reports"].append({"date": iso_date, "stats": stats})
    index["updated_at"] = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    INDEX_JSON.write_text(json.dumps(index, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    return index


def rebuild_all_daily_pages():
    print("▶ Перегенерация дневных страниц…", flush=True)
    count = 0
    for json_file in sorted(REPORTS_DIR.glob("*.json")):
        if json_file.name == "index.json":
            continue
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            html_path = json_file.with_suffix(".html")
            html_path.write_text(render_report_html(data), encoding="utf-8")
            count += 1
        except Exception as e:
            print(f"  ⚠ {json_file}: {e}", flush=True)
    print(f"✓ Перегенерировано дневных страниц: {count}", flush=True)


def rebuild_all_from_json():
    """Пересобирает ВСЕ отчёты из reports/*.json — переприменяет актуальные паттерны
    к сохранённым all_awardees, обновляет JSON и HTML. Без OCR.

    Дополнительно: нормализует поле date к ISO-формату во всех JSON — это чинит
    случаи, когда файлы уже переименованы к ISO, а поле date внутри осталось
    в pravo-формате (тогда сортировка на главной ломается, ссылки уходят в 404)."""
    print("▶ Миграция legacy-имён файлов (если есть)…", flush=True)
    n = migrate_legacy_filenames()
    if n:
        print(f"✓ Перенесено {n} файл(ов) к ISO-формату", flush=True)
    else:
        print(f"  ничего мигрировать не нужно", flush=True)

    print("▶ Пересборка всех отчётов из JSON (без OCR)…", flush=True)

    fresh_index_reports = []
    reprocessed = 0
    legacy_skipped = 0
    normalized_dates = 0

    for json_file in sorted(REPORTS_DIR.glob("*.json")):
        if json_file.name == "index.json":
            continue
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  ⚠ {json_file}: {e}", flush=True)
            continue

        # Нормализуем поле date к ISO — независимо от ветки ниже
        original_date = data.get("date", "")
        iso_date = normalize_date_field(original_date)
        date_was_fixed = (iso_date != original_date)
        data["date"] = iso_date

        if "all_awardees" not in data:
            # Legacy JSON без сохранённых awardees: пересобрать содержимое не можем,
            # но поле date поправим — этого достаточно, чтобы ссылки в index.html
            # были корректными
            legacy_skipped += 1
            if date_was_fixed:
                json_file.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
                normalized_dates += 1
            fresh_index_reports.append({"date": iso_date, "stats": data["stats"]})
            continue

        # Новый JSON с all_awardees: переприменяем паттерны и пересобираем HTML
        new_data = rebuild_report_from_json(data)
        new_data["date"] = iso_date  # гарантируем ISO
        json_file.write_text(json.dumps(new_data, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        html_path = json_file.with_suffix(".html")
        html_path.write_text(render_report_html(new_data), encoding="utf-8")
        fresh_index_reports.append({"date": iso_date, "stats": new_data["stats"]})
        reprocessed += 1
        if date_was_fixed:
            normalized_dates += 1
        print(f"  {iso_date}: {new_data['stats']['szfo']} из СЗФО "
              f"(из {new_data['stats']['awardees']} всего)", flush=True)

    print(f"✓ Переобработано с новыми паттернами: {reprocessed}", flush=True)
    print(f"✓ Legacy без all_awardees (только дата нормализована): {legacy_skipped}", flush=True)
    if normalized_dates:
        print(f"✓ Поле date нормализовано в {normalized_dates} файл(ах)", flush=True)

    # Обновляем index.json (все даты уже ISO)
    prev = {}
    if INDEX_JSON.exists():
        try:
            prev = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    same = (sorted(fresh_index_reports, key=lambda r: r["date"])
            == sorted(prev.get("reports", []), key=lambda r: r.get("date", "")))
    index = {"reports": fresh_index_reports,
             "updated_at": prev.get("updated_at") if same and prev.get("updated_at")
                           else datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")}
    INDEX_JSON.write_text(json.dumps(index, ensure_ascii=False, indent=2),
                          encoding="utf-8")

    # Пересобираем страницы регионов и главную
    region_counts = build_region_pages()
    Path("index.html").write_text(
        render_index_html(index, region_counts), encoding="utf-8"
    )
    print(f"✓ Готово: {len(fresh_index_reports)} записей, {len(region_counts)} регионов",
          flush=True)


# ═══════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════
def debug_region(region_name):
    """Диагностика: печатает все записи, попавшие в указанный регион, с raw,
    position_org и указанием, какой именно паттерн сработал."""
    print(f"═══ ДИАГНОСТИКА региона: '{region_name}' ═══", flush=True)
    if region_name not in REGION_SLUG:
        print(f"⚠ Неизвестный регион. Доступные: {', '.join(REGION_SLUG)}")
        return

    # Находим паттерны для этого региона
    target_patterns = None
    for name, slug, patterns in SZFO_COMPILED:
        if name == region_name:
            target_patterns = patterns
            break

    all_reports = load_all_reports()
    total_hits = 0
    for report in all_reports:
        iso_date = report["date"]
        for reg in report.get("regions", []):
            if reg["name"] != region_name:
                continue
            for award in reg.get("awards", []):
                for person in award.get("people", []):
                    total_hits += 1
                    pos = person.get("position_org", "")
                    raw = person.get("raw", "")

                    pat_pos, hit_pos = _which_pattern_matched(pos, target_patterns)
                    pat_raw, hit_raw = _which_pattern_matched(raw, target_patterns)
                    foreign_pos = _has_foreign_region(pos)
                    foreign_raw = _has_foreign_region(raw)

                    print(f"\n── {iso_date} · {person.get('fio', '?')}")
                    print(f"   награда:      {award['title'][:80]}")
                    print(f"   position_org: {pos[:200]}")
                    if len(pos) > 200:
                        print(f"                 …{pos[200:400]}")
                    print(f"   raw:          {raw[:200]}")
                    if len(raw) > 200:
                        print(f"                 …{raw[200:400]}")
                    if pat_pos:
                        print(f"   ✓ POSITION_ORG сматчил: '{hit_pos}' (паттерн: {pat_pos[:60]})")
                    elif pat_raw:
                        print(f"   ⚠ POSITION_ORG чист, RAW сматчил: '{hit_raw}' (паттерн: {pat_raw[:60]})")
                    else:
                        print(f"   ✗ НЕ ДОЛЖЕН БЫЛ ПОПАСТЬ — паттерны {region_name} не срабатывают!")
                    if foreign_pos:
                        print(f"   ⚠ В position_org есть маркер ЧУЖОГО региона — сейчас должен отсекаться")
                    if foreign_raw:
                        print(f"   ⚠ В raw есть маркер ЧУЖОГО региона — сейчас должен отсекаться")
    print(f"\n═══ Всего записей в '{region_name}': {total_hits} ═══")


def find_person(query):
    """Ищет запись по подстроке в fio во всех reports/*.json (в поле all_awardees
    и в структуре regions). Печатает найденные и подсказывает, где парсер спотыкается."""
    print(f"═══ ПОИСК: '{query}' ═══", flush=True)
    q = query.lower()
    all_reports = load_all_reports()
    found_in_awardees = 0
    found_in_regions = 0

    for report in all_reports:
        iso_date = report["date"]
        # 1. В all_awardees (полный список всех извлечённых, включая не-СЗФО)
        for rec in report.get("all_awardees", []):
            if q in rec.get("fio", "").lower():
                found_in_awardees += 1
                region = match_region(rec.get("position_org", "")) or match_region(rec.get("raw", ""))
                foreign = _has_foreign_region(rec.get("position_org", "")) or _has_foreign_region(rec.get("raw", ""))
                print(f"\n── {iso_date} · В all_awardees ──")
                print(f"   ФИО:          {rec.get('fio')}")
                print(f"   Award:        {rec.get('award', '')[:100]}")
                print(f"   position_org: {rec.get('position_org', '')[:250]}")
                print(f"   raw:          {rec.get('raw', '')[:250]}")
                print(f"   → match_region: {region or 'None'}")
                print(f"   → foreign_region: {foreign}")
                if not region and not foreign:
                    print(f"   ⚠ Не попал в дайджест: паттерны СЗФО не сработали на её тексте")
                elif not region and foreign:
                    print(f"   ⚠ Не попал: сработал фильтр чужого региона")
        # 2. В сгруппированных regions
        for reg in report.get("regions", []):
            for award in reg.get("awards", []):
                for person in award.get("people", []):
                    if q in person.get("fio", "").lower():
                        found_in_regions += 1
                        print(f"\n── {iso_date} · В дайджесте, регион '{reg['name']}' ──")
                        print(f"   ФИО:          {person.get('fio')}")
                        print(f"   Award:        {award['title'][:100]}")
                        print(f"   position_org: {person.get('position_org', '')[:250]}")

    print(f"\n═══ Итого: в all_awardees — {found_in_awardees}, в дайджесте — {found_in_regions} ═══")
    if found_in_awardees == 0 and found_in_regions == 0:
        print("⚠ Ничего не найдено. Возможные причины:")
        print("   • ФИО OCR-нулось с ошибкой (проверьте варианты написания)")
        print("   • Записи нет в поле all_awardees — старый JSON без сохранённых данных")
        print("   • Парсер не распознал строку с ФИО как начало новой записи")


def process_one_date(iso_date):
    """Обработать одну дату полностью: OCR, парсинг, сохранение JSON/HTML,
    обновление index.json. НЕ регенерирует index.html и regions/ — это делается
    один раз в конце main() после всех дат.

    Возвращает stats. Кидает исключение при провале пайплайна."""
    pravo_date = to_pravo_date(iso_date)
    result = run_pipeline(pravo_date)
    result["date"] = iso_date

    json_path = REPORTS_DIR / f"{iso_date}.json"
    html_path = REPORTS_DIR / f"{iso_date}.html"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    html_path.write_text(render_report_html(result), encoding="utf-8")
    update_index_json(iso_date, result["stats"])
    return result["stats"]


def msk_today():
    """Сегодняшняя дата по Москве (UTC+3, без перехода на летнее время).
    Раннеры GitHub живут в UTC: в 00:30 МСК там ещё вчера, и «вчера» по UTC
    было бы позавчера по Москве."""
    return (datetime.utcnow() + timedelta(hours=3)).date()


WAIT_FROM_HOUR_MSK = 19      # вечерний запуск с этого часа ждёт полуночи
WAIT_UNTIL = (0, 12)          # …и просыпается в 00:12 МСК


def _gh_output(**values):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            for k, v in values.items():
                fh.write(f"{k}={v}\n")


def wait_for_midnight(sleep=time.sleep):
    """Вечерний запуск (после 19:00 МСК): GitHub охотнее выполняет расписание
    вечером, чем утром. Запуск ждёт 00:12 МСК и сразу обрабатывает только что
    закончившийся день. Возвращает True, если после ожидания есть что обработать."""
    now = datetime.utcnow() + timedelta(hours=3)
    if now.hour < WAIT_FROM_HOUR_MSK:
        print(f"Сейчас {now:%H:%M} МСК — ждать полуночи не нужно.", flush=True)
        _gh_output(needed="false")
        return False
    wake = datetime.combine(now.date() + timedelta(days=1), datetime.min.time()).replace(
        hour=WAIT_UNTIL[0], minute=WAIT_UNTIL[1])
    seconds = int((wake - now).total_seconds())
    print(f"Сейчас {now:%H:%M} МСК. Жду до {wake:%H:%M} МСК ({seconds // 60} мин), "
          f"чтобы сразу обработать сегодняшний день.", flush=True)
    sleep(seconds)
    missing = compute_missing_dates()
    print("После ожидания необработанные дни: " + (", ".join(missing) if missing else "нет"), flush=True)
    _gh_output(needed="true" if missing else "false")
    return bool(missing)


def compute_missing_dates(max_dates=14):
    """Возвращает список ISO-дат, которые надо обработать: все пропущенные
    от (последняя_в_index + 1) до вчерашней включительно. Пустой список,
    если всё уже обработано.

    Ограничение max_dates защищает от очень долгих прогонов, если репозиторий
    молчал недели. За 2 суток дообработается всё (по 14 в день)."""
    yesterday = msk_today() - timedelta(days=1)

    if not INDEX_JSON.exists():
        return [yesterday.isoformat()]

    try:
        index = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    except Exception:
        return [yesterday.isoformat()]

    reports = index.get("reports", [])
    if not reports:
        return [yesterday.isoformat()]

    # Все даты в ISO (нормализованные)
    dates_in_index = [normalize_date_field(r.get("date", "")) for r in reports]
    dates_in_index = [d for d in dates_in_index if re.match(r"^\d{4}-\d{2}-\d{2}$", d)]
    if not dates_in_index:
        return [yesterday.isoformat()]

    try:
        min_date = date.fromisoformat(min(dates_in_index))
    except ValueError:
        return [yesterday.isoformat()]

    # Пропуски ищем во ВСЁМ диапазоне архива: и «дыры» в середине
    # (день, который cron пропустил, а следующие обработались), и дни
    # после последней обработанной даты.
    have = set(dates_in_index)
    dates = []
    cur = min_date
    while cur <= yesterday and len(dates) < max_dates:
        iso = cur.isoformat()
        if iso not in have:
            dates.append(iso)
        cur += timedelta(days=1)
    return dates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="YYYY-MM-DD (по умолчанию — автодогон "
                                       "пропущенных дней от последней в архиве "
                                       "до вчерашней)")
    parser.add_argument("--rebuild", action="store_true",
                        help="Пересобрать все отчёты из reports/*.json без OCR "
                             "(применить актуальные паттерны регионов)")
    parser.add_argument("--debug-region", metavar="ИМЯ",
                        help="Диагностика: показать все записи в указанном регионе с "
                             "информацией о том, какой паттерн сработал")
    parser.add_argument("--find-person", metavar="СТРОКА",
                        help="Диагностика: найти по подстроке в ФИО во всех отчётах")
    parser.add_argument("--needs-run", action="store_true",
                        help="Только проверить, есть ли необработанные дни (для Actions)")
    parser.add_argument("--wait-midnight", action="store_true",
                        help="Вечерний запуск: дождаться полуночи по Москве (для Actions)")
    args = parser.parse_args()

    if args.wait_midnight:
        wait_for_midnight()
        return

    if args.needs_run:
        missing = compute_missing_dates()
        print("Необработанные дни: " + (", ".join(missing) if missing else "нет"), flush=True)
        _gh_output(needed="true" if missing else "false")
        return

    REPORTS_DIR.mkdir(exist_ok=True)

    if args.find_person:
        find_person(args.find_person)
        return

    # Одноразовая миграция файлов (безвредна, если ничего чинить не надо)
    if not args.debug_region:
        n = migrate_legacy_filenames()
        if n:
            print(f"✓ Миграция: перенесено {n} файл(ов) к ISO-формату", flush=True)

    if args.debug_region:
        debug_region(args.debug_region)
        return

    if args.rebuild:
        print("═══ REBUILD-режим: без OCR, применяем актуальные паттерны ═══", flush=True)
        rebuild_all_from_json()
        print("═══ Готово ═══", flush=True)
        return

    # ───── Определяем, какие даты обрабатывать ─────
    if args.date:
        dates_to_process = [args.date]
        print(f"═══ Явно указана дата: {args.date} ═══", flush=True)
    else:
        dates_to_process = compute_missing_dates()
        if not dates_to_process:
            print("═══ Всё догнано: пропущенных дней нет ═══", flush=True)
            write_run_summary([], [])
            # Всё равно перерендерим index/regions, чтобы отразить любые
            # ручные изменения в reports/
            region_counts = build_region_pages()
            if INDEX_JSON.exists():
                index = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
                Path("index.html").write_text(
                    render_index_html(index, region_counts), encoding="utf-8"
                )
                print(f"✓ Обновлено: index.html ({len(index['reports'])} записей)",
                      flush=True)
            return
        if len(dates_to_process) == 1:
            print(f"═══ Дайджест за {dates_to_process[0]} ═══", flush=True)
        else:
            print(f"═══ АВТОДОГОН пропущенных дней: {len(dates_to_process)} шт. "
                  f"({dates_to_process[0]} … {dates_to_process[-1]}) ═══",
                  flush=True)

    # ───── Обрабатываем каждую дату отдельно ─────
    processed = 0
    failed = []
    done_dates = []
    for i, iso_date in enumerate(dates_to_process, 1):
        if len(dates_to_process) > 1:
            print(f"\n─── [{i}/{len(dates_to_process)}] {iso_date} ───", flush=True)
        try:
            process_one_date(iso_date)
            processed += 1
            done_dates.append(iso_date)
        except Exception as e:
            print(f"✗ Ошибка при обработке {iso_date}: {e}", flush=True)
            traceback.print_exc()
            failed.append(iso_date)
            # Продолжаем со следующей датой — не падаем целиком

    write_run_summary(done_dates, failed)
    if len(dates_to_process) > 1:
        print(f"\n═══ Обработка завершена: успешно {processed}/{len(dates_to_process)} ═══",
              flush=True)
        if failed:
            print(f"⚠ Ошибки: {', '.join(failed)}", flush=True)

    # Если вообще ничего не сохранилось — не перегенеровывать пустые страницы
    if processed == 0:
        print("✗ Ни одна дата не обработана, страницы не перегенеровались", flush=True)
        sys.exit(1)

    # ───── Финальная перегенерация страниц (один раз, не в цикле) ─────
    rebuild_all_daily_pages()
    region_counts = build_region_pages()
    index = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    Path("index.html").write_text(
        render_index_html(index, region_counts), encoding="utf-8"
    )
    print(f"✓ Обновлено: index.html ({len(index['reports'])} записей, "
          f"{len(region_counts)} регионов)", flush=True)
    print(f"═══ Готово ═══", flush=True)


if __name__ == "__main__":
    main()
