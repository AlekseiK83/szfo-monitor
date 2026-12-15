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


def test_archived_skr_kaliningrad_exact_truncated_title_repairs():
    """Historical card is 254 chars long and already ends with an ellipsis."""
    headline = ('В Калининградской области в отношении директора национального парка '
                '«Куршская коса» возбуждено уголовное дело о незаконной вырубке '
                'лесных насаждений')
    archived = (headline + ' Следственными органами Следственного комитета '
                'Российской Федерации по Калининградской области возбуждено…')
    assert news.telegram_implicit_lead(archived) == headline


def test_skr_repeated_lead_must_have_second_case_action():
    title = ('В Калининградской области в отношении директора национального парка '
             '«Куршская коса» возбуждено уголовное дело о незаконной вырубке лесных насаждений')
    combined = title + ' Следственными органами Следственного комитета проводится проверка'
    assert news.telegram_implicit_lead(combined) == combined
