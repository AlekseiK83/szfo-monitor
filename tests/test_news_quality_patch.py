"""Focused regressions for December 2026 SZFO second-stream quality fix."""
from datetime import date, timedelta

import news_monitor as news


EXHIBITION = ('В аэропорту Пулково открылась фотовыставка "КомиЗима" '
              'о зимнем отдыхе и туризме в Коми')
NIBARAKOV = ('Михаил Нибараков официально возглавил '
             'Следственное управление СКР по Коми')


def _appointment(title, region='Республика Коми', when='2026-12-10'):
    return {'type': 'appointment', 'level': 'head', 'region': region,
            'title': title, 'summary': '', 'date': when, 'person': 'Михаил Нибараков',
            'orgs': []}


def test_photo_exhibition_is_not_significant_launch():
    assert news.routine_exhibition_opening(EXHIBITION)
    accepted, reason = news.event_relevance(
        EXHIBITION, '', {'type': 'launch', 'level': 'head', 'orgs': []},
        {'region': 'Республика Коми'}, {})
    assert not accepted
    assert reason == 'temporary_exhibition_not_significant_facility_launch'


def test_actual_exhibition_facility_is_not_rejected():
    assert not news.routine_exhibition_opening(
        'В Петербурге открылся новый выставочный центр')
    assert not news.routine_exhibition_opening(
        'В Санкт-Петербурге открыли новый музейный корпус')


def test_skr_appointment_republication_is_one_event_despite_source_region():
    yesterday = _appointment(NIBARAKOV, region='Республика Коми', when='2026-12-09')
    today = _appointment(NIBARAKOV, region='Архангельская область', when='2026-12-10')
    assert news.regional_skr_chief_identity(today)
    assert news.event_keys(yesterday) == news.event_keys(today)
    assert news.similar(yesterday, today)


def test_same_skr_person_but_another_office_is_not_merged():
    komi = _appointment(NIBARAKOV)
    other = _appointment('Михаил Нибараков возглавил Следственное управление СКР по Карелии',
                         region='Республика Карелия')
    assert not news.similar(komi, other)


def test_different_people_are_not_merged():
    original = _appointment(NIBARAKOV)
    second = _appointment('Александр Иванов возглавил Следственное управление СКР по Коми')
    second['person'] = 'Александр Иванов'
    assert not news.similar(original, second)


def test_deputy_and_chief_are_distinct():
    original = _appointment(NIBARAKOV)
    deputy = _appointment('Михаил Нибараков назначен заместителем руководителя '
                          'Следственного управления СКР по Коми')
    deputy['level'] = 'deputy'
    assert news.regional_skr_chief_identity(deputy) == ''
    assert not news.similar(original, deputy)


def test_skr_repeated_publication_window_is_bounded():
    first = _appointment(NIBARAKOV, when='2026-11-01')
    later = _appointment(NIBARAKOV, when='2026-12-10')
    assert not news.similar(first, later)

# December 15: one trauma-department appointment syndicated without the name.
_PSKOV_TRAUMA_GENERIC = (
    'Травматологию Псковской областной больницы возглавил хирург из Сызрани')
_PSKOV_TRAUMA_NAMED = (
    'Александр Кирмаров возглавил травматологическое отделение '
    'Псковской областной больницы')


def _pskov_trauma(title, person='', when='2026-12-14'):
    return {'type': 'appointment', 'level': 'head',
            'region': 'Псковская область', 'title': title,
            'summary': '', 'date': when, 'person': person,
            'orgs': ['Псковская областная больница']}


def test_pskov_trauma_syndication_without_named_appointee_is_duplicate():
    generic = _pskov_trauma(_PSKOV_TRAUMA_GENERIC)
    named = _pskov_trauma(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров')
    assert news.similar(generic, named)
    assert news.similar(named, generic)


def test_pskov_trauma_two_different_named_people_do_not_merge():
    a = _pskov_trauma(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров')
    b = _pskov_trauma(
        'Иван Петров возглавил травматологическое отделение Псковской областной больницы',
        'Иван Петров')
    assert not news.similar(a, b)


def test_pskov_trauma_other_department_does_not_merge():
    a = _pskov_trauma(_PSKOV_TRAUMA_GENERIC)
    b = _pskov_trauma(
        'Александр Кирмаров возглавил кардиологическое отделение Псковской областной больницы',
        'Александр Кирмаров')
    assert not news.same_institution_appointment(a, b)


def test_pskov_trauma_long_gap_is_not_auto_merged():
    a = _pskov_trauma(_PSKOV_TRAUMA_GENERIC, when='2026-12-01')
    b = _pskov_trauma(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров', when='2026-12-15')
    assert not news.same_institution_appointment(a, b)


# December 15: institution-wide deduplication and official TG title boundary.
def _inst(title, person='', org='Псковская областная больница',
          region='Псковская область', when='2026-12-14', level='head'):
    return {'type': 'appointment', 'level': level, 'region': region,
            'title': title, 'summary': '', 'date': when,
            'person': person, 'orgs': [org]}


def test_institution_university_subunit_unnamed_named():
    a = _inst('Кафедру физики Новгородского государственного университета возглавил преподаватель',
              org='Новгородский государственный университет')
    b = _inst('Андрей Петров возглавил кафедру физики Новгородского государственного университета',
              'Андрей Петров', 'Новгородский государственный университет')
    assert news.same_institution_appointment(a, b)


def test_institution_other_department_must_not_merge():
    a = _inst(_PSKOV_TRAUMA_GENERIC)
    b = _inst('Александр Кирмаров возглавил кардиологическое отделение Псковской областной больницы',
              'Александр Кирмаров')
    assert not news.same_institution_appointment(a, b)


def test_institution_different_named_people_must_not_merge():
    a = _inst(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров')
    b = _inst('Иван Петров возглавил травматологическое отделение Псковской областной больницы',
              'Иван Петров')
    assert not news.similar(a, b)


def test_institution_different_facilities_same_type_must_not_merge():
    a = _inst(_PSKOV_TRAUMA_GENERIC)
    b = _inst('Александр Кирмаров возглавил травматологическое отделение Новгородской областной больницы',
              'Александр Кирмаров')
    assert not news.same_institution_appointment(a, b)


def test_institution_without_person_both_is_not_enough():
    a = _inst(_PSKOV_TRAUMA_GENERIC)
    b = _inst('В Псковской областной больнице назначили нового руководителя травматологии')
    assert not news.same_institution_appointment(a, b)


def test_institution_different_level_must_not_merge():
    a = _inst(_PSKOV_TRAUMA_GENERIC)
    b = _inst(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров', level='deputy')
    assert not news.same_institution_appointment(a, b)


def test_official_telegram_investigative_press_release_boundary():
    lead = ('В Калининградской области в отношении директора национального парка '
            '«Куршская коса» возбуждено уголовное дело о незаконной вырубке '
            'лесных насаждений')
    post = (lead + ' Следственными органами Следственного комитета '
            'Российской Федерации по Калининградской области возбуждено '
            'уголовное дело о незаконной рубке леса.')
    assert news.telegram_post_title(post) == lead
    assert news.telegram_implicit_lead(post) == lead


def test_telegram_does_not_split_single_proceeding_headline():
    title = ('Следственными органами Следственного комитета по Калининградской '
             'области возбуждено уголовное дело о незаконной вырубке леса')
    assert news.telegram_post_title(title) == title


def test_telegram_does_not_cut_at_official_agency_without_repeat_case_action():
    text = ('В Калининградской области возбуждено уголовное дело. '
            'Следственными органами Следственного комитета '
            'проводятся следственные действия')
    assert news.telegram_implicit_lead(text) == text
