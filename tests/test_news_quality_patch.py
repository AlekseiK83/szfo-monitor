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

# 16 December: media aliases "облизбирком" and full regional commission name.
NOVGOROD_ELECTION_ANON = (
    'Кадровая смена после десятилетия работы: новгородский облизбирком '
    'возглавил бывший глава комитета по внутренней политике')
NOVGOROD_ELECTION_NAMED = (
    'Избирательную комиссию Новгородской области возглавил Евгений Шаваев')


def _election_event(title, region='Новгородская область', when='2026-12-15',
                    person='', level='head'):
    return {'type': 'appointment', 'level': level, 'region': region,
            'title': title, 'summary': '', 'date': when, 'person': person,
            'orgs': []}


def test_election_board_alias_without_name_is_one_appointment():
    a = _election_event(NOVGOROD_ELECTION_ANON, person='Кадровая смена')
    b = _election_event(NOVGOROD_ELECTION_NAMED, person='Евгений Шаваев')
    assert news.regional_election_board_chair(a)
    assert news.regional_election_board_chair(b)
    assert news.similar(a, b)
    assert news.similar(b, a)


def test_election_board_different_named_chair_not_merged():
    a = _election_event(NOVGOROD_ELECTION_NAMED)
    b = _election_event('Избирательную комиссию Новгородской области возглавил Иван Петров')
    assert not news.similar(a, b)


def test_election_board_different_region_not_merged():
    a = _election_event(NOVGOROD_ELECTION_NAMED)
    b = _election_event('Избирательную комиссию Псковской области возглавил Евгений Шаваев',
                        region='Псковская область')
    assert not news.similar(a, b)


def test_election_board_cross_day_bounded():
    a = _election_event(NOVGOROD_ELECTION_ANON)
    b = _election_event(NOVGOROD_ELECTION_NAMED, when='2026-12-20')
    assert not news.similar(a, b)


def test_election_board_city_and_regional_not_equivalent():
    regional = _election_event(NOVGOROD_ELECTION_NAMED)
    municipal = _election_event('Избирательную комиссию Великого Новгорода возглавил Евгений Шаваев')
    assert not news.regional_election_board_chair(municipal)
    assert not news.same_regional_election_board_chair(regional, municipal, 0)


def test_election_board_deputy_not_chair():
    deputy = _election_event('Заместителем председателя Избирательной комиссии '
                             'Новгородской области назначен Евгений Шаваев', level='deputy')
    assert not news.regional_election_board_chair(deputy)


def test_election_board_old_employer_not_target():
    former = _election_event('Комитет по внутренней политике Новгородской области '
                             'возглавил Евгений Шаваев')
    assert not news.regional_election_board_chair(former)


def test_election_board_does_not_add_generic_position_key():
    ev = _election_event(NOVGOROD_ELECTION_NAMED, person='Евгений Шаваев')
    assert not any(k.startswith('pos:') for k in news.event_keys(ev))


# 16 December: technical/gradual commissioning of water-treatment equipment.
PSKOV_WATER_TITLE = 'Станцию умягчения воды в Пскове поэтапно вводят в эксплуатацию'
PSKOV_WATER_LEAD = ('Комплексные испытания станции умягчения воды в Пскове '
                    'завершились. 72-часовые испытания и пусконаладочные работы проведены.')


def test_pskov_water_station_not_significant_launch():
    assert news.routine_water_treatment_technical_start(PSKOV_WATER_TITLE, PSKOV_WATER_LEAD)
    accepted, reason = news.event_relevance(
        PSKOV_WATER_TITLE, PSKOV_WATER_LEAD,
        {'type': 'launch', 'level': 'head', 'orgs': []},
        {'region': 'Псковская область'}, {})
    assert not accepted
    assert reason == 'water_treatment_technical_start_not_major_opening'


def test_other_water_treatment_technical_starts_filtered():
    assert news.routine_water_treatment_technical_start(
        'В районе завершились испытания новой станции очистки воды')
    assert news.routine_water_treatment_technical_start(
        'Установку водоподготовки поэтапно запускают на городских сетях')


def test_major_completed_water_facility_not_blocked():
    assert not news.routine_water_treatment_technical_start(
        'В регионе официально открыта станция очистки воды после испытаний')
    assert not news.routine_water_treatment_technical_start(
        'Поэтапно введен стратегический комплекс водоподготовки',
        'Инвестиции составили 2 млрд рублей.')
    assert not news.routine_water_treatment_technical_start(
        'В регионе введен в эксплуатацию водоочистной комплекс')


def test_ordinary_other_launches_not_blocked_by_water_filter():
    assert not news.routine_water_treatment_technical_start(
        'Поэтапно открыли новый цех предприятия')
