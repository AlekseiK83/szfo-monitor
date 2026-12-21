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



# Release 2026-12-16 consolidated: keep all previously fixed behaviors.
def test_general_institution_match_is_integrated_into_similar():
    unnamed = _pskov_trauma(_PSKOV_TRAUMA_GENERIC)
    named = _pskov_trauma(_PSKOV_TRAUMA_NAMED, 'Александр Кирмаров')
    assert news.similar(unnamed, named)
    assert news.similar(named, unnamed)


def test_university_two_named_different_departments_not_merged():
    first = _inst('Андрей Петров возглавил кафедру физики Новгородского государственного университета',
                  'Андрей Петров', 'Новгородский государственный университет')
    second = _inst('Андрей Петров возглавил кафедру химии Новгородского государственного университета',
                   'Андрей Петров', 'Новгородский государственный университет')
    assert not news.same_institution_appointment(first, second)


def test_rebuild_preview_cli_available():
    import ast
    from pathlib import Path
    source = Path(news.__file__).read_text(encoding='utf-8')
    assert '--preview-rebuild' in source
    ast.parse(source)


def test_election_board_inverted_chair_syntax_merges_cross_source():
    government = _election_event(
        'Председателем избирательной комиссии Новгородской области стал Евгений Шаваев')
    google = _election_event(NOVGOROD_ELECTION_NAMED)
    assert news.regional_election_board_chair(government)
    assert news.regional_election_board_chair(google)
    assert news.regional_election_board_appointee(government) == ('евгений', 'шаваев')
    assert news.similar(government, google) and news.similar(google, government)

def test_election_board_inverted_chair_distinct_people_remain_separate():
    a = _election_event('Председателем избирательной комиссии Новгородской области стал Евгений Шаваев')
    b = _election_event('Председателем избирательной комиссии Новгородской области стал Иван Петров')
    assert news.regional_election_board_appointee(a) != news.regional_election_board_appointee(b)
    assert not news.similar(a, b)

def test_election_board_inverted_chair_cross_region_not_merged():
    a = _election_event('Председателем избирательной комиссии Новгородской области стал Евгений Шаваев')
    b = _election_event('Председателем избирательной комиссии Псковской области стал Евгений Шаваев', region='Псковская область')
    assert not news.similar(a, b)

def test_election_board_inverted_chair_deputy_not_merged():
    a = _election_event('Председателем избирательной комиссии Новгородской области стал Евгений Шаваев')
    b = _election_event('Заместителем председателя избирательной комиссии Новгородской области стал Евгений Шаваев', level='deputy')
    assert not news.regional_election_board_chair(b)
    assert not news.similar(a, b)


# Cross-source transit openings: the stage and named line, not the official
# attending the ceremony, determine whether the news is a duplicate.
def _tram(title, kind='launch', when='2026-12-16', region='Санкт-Петербург'):
    return {'type': kind, 'level': 'head', 'region': region, 'title': title,
            'summary': '', 'date': when, 'person': '', 'orgs': []}


def test_tram_slavyanka_phase_two_cross_source_is_one_event():
    dp = _tram('В Петербурге запустили движение трамваев на втором этапе линии "Славянка", сообщили в Смольном.')
    kommersant = _tram('Беглов открыл второй этап скоростной трамвайной линии до Славянки')
    assert news.transport_stage_identity(dp) == news.transport_stage_identity(kommersant)
    assert news.similar(dp, kommersant)
    assert news.similar(kommersant, dp)


def test_tram_slavyanka_launch_and_ceremonial_visit_are_same_event():
    dp = _tram('В Петербурге запустили движение трамваев на втором этапе линии "Славянка"')
    gov = _tram('Беглов открыл второй этап скоростной трамвайной линии до Славянки', kind='visit')
    assert news.similar(dp, gov)


def test_tram_distinct_stages_not_merged():
    first = _tram('В Петербурге открыли первый этап трамвайной линии до Славянки')
    second = _tram('В Петербурге открыли второй этап трамвайной линии до Славянки')
    assert news.transport_stage_identity(first) != news.transport_stage_identity(second)
    assert not news.similar(first, second)


def test_tram_distinct_lines_not_merged():
    a = _tram('В Петербурге открыли второй этап трамвайной линии до Славянки')
    b = _tram('В Петербурге открыли второй этап трамвайной линии до Колпино')
    assert news.transport_stage_identity(a) != news.transport_stage_identity(b)
    assert not news.similar(a, b)


def test_tram_launch_more_than_week_apart_not_merged():
    a = _tram('В Петербурге открыли второй этап трамвайной линии до Славянки', when='2026-12-01')
    b = _tram('В Петербурге открыли второй этап трамвайной линии до Славянки', when='2026-12-16')
    assert not news.similar(a, b)


def test_tram_project_planning_not_merged_with_opening():
    planned = _tram('В Петербурге обсудили второй этап трамвайной линии до Славянки')
    done = _tram('В Петербурге открыли второй этап трамвайной линии до Славянки')
    assert news.transport_stage_identity(planned) == ''
    assert not news.similar(planned, done)

# Novgorod government listing: day/month + section label are NOT a title.
def test_listing_date_and_rubric_removed_for_novgorod_appointment():
    raw = ('15 Декабря Общество Светлана Щукина назначена исполняющей '
           'обязанности председателя комитета по внутренней политике Новгородской области')
    assert news.clean_listing_headline(raw) == (
        'Светлана Щукина назначена исполняющей обязанности председателя '
        'комитета по внутренней политике Новгородской области')


def test_listing_date_rubric_variants():
    assert news.clean_listing_headline('15 декабря 2026 Политика Назначен новый руководитель') == 'Назначен новый руководитель'
    assert news.clean_listing_headline('Общество Регион Назначен новый руководитель') == 'Назначен новый руководитель'
    assert news.clean_listing_headline('15 ДЕКАБРЯ Общество Назначен новый руководитель') == 'Назначен новый руководитель'


def test_meaningful_date_in_real_headline_not_removed():
    raw = '15 декабря открыли новый мост через реку'
    assert news.clean_listing_headline(raw) == raw
    raw = '15 декабря Общество обсудило кадровые решения'
    assert news.clean_listing_headline(raw) == raw  # rubric match requires capital next word


def test_listing_prefix_does_not_strip_middle_of_title():
    raw = 'Светлана Щукина 15 декабря назначена председателем комитета'
    assert news.clean_listing_headline(raw) == raw

# 20 December: a political demand is not an actual resignation.
def test_demand_to_dismiss_governor_is_not_personnel_event():
    title = ('В Северодвинске потребовали заморозить тарифы ЖКХ и '
             'отправить в отставку губернатора Александра Цибульского')
    assert news.unfulfilled_dismissal_demand(title)
    assert news.detect_all(title, '', {}) is None


def test_call_for_dismissal_is_not_resignation():
    assert news.detect_all('Общественники призвали отправить в отставку губернатора '
                           'Архангельской области', '', {}) is None
    assert news.detect_all('Депутаты предложили снять губернатора с поста', '', {}) is None


def test_completed_governor_dismissal_not_suppressed():
    assert not news.unfulfilled_dismissal_demand(
        'Губернатора Архангельской области отправили в отставку')
    assert not news.unfulfilled_dismissal_demand(
        'Президент снял с поста губернатора Архангельской области')


def _kerzhakov_event(title, region='Ленинградская область', when='2026-12-17', level='head'):
    return {'type': 'appointment', 'level': level, 'region': region,
            'title': title, 'summary': '', 'date': when,
            'person': '', 'orgs': [], 'org_class': 'gov'}


def test_sports_committee_same_person_full_name_and_surname():
    a = _kerzhakov_event('Комитет по физической культуре и спорту Ленинградской области '
                         'возглавил Александр Кержаков')
    b = _kerzhakov_event('Кержаков вступил в должность председателя комитета '
                         'по физической культуре и спорту Ленинградской области')
    assert news.regional_sports_chair_surname(a) == 'кержаков'
    assert news.regional_sports_chair_surname(b) == 'кержаков'
    assert news.same_regional_sports_chair(a, b)
    assert news.similar(a, b) and news.similar(b, a)


def test_sports_committee_different_people_do_not_merge():
    a = _kerzhakov_event('Комитет по спорту Ленинградской области возглавил Александр Кержаков')
    b = _kerzhakov_event('Петров вступил в должность председателя комитета по спорту '
                         'Ленинградской области')
    assert not news.similar(a, b)


def test_sports_committee_deputy_is_a_separate_appointment():
    a = _kerzhakov_event('Комитет по спорту Ленинградской области возглавил Александр Кержаков')
    b = _kerzhakov_event('Кержаков вступил в должность заместителя председателя '
                         'комитета по спорту Ленинградской области', level='deputy')
    assert not news.similar(a, b)


def test_sports_committee_region_and_time_protection():
    a = _kerzhakov_event('Комитет по спорту Ленинградской области возглавил Александр Кержаков')
    b = _kerzhakov_event('Кержаков вступил в должность председателя комитета по спорту '
                         'Ленинградской области', region='Вологодская область')
    assert not news.similar(a, b)
    c = _kerzhakov_event(b['title'], when='2026-12-01')
    assert not news.similar(a, c)


# GitHub uses `python -m unittest discover -s tests` rather than pytest.
# Register all accumulated function-style regressions with unittest so they
# actually execute in CI (not merely import successfully).
import unittest as _unittest


class AccumulatedQualityRegressions(_unittest.TestCase):
    """Run every test_* scenario above through the repository's unittest CI."""


for _quality_name, _quality_fn in list(globals().items()):
    if (_quality_name.startswith('test_') and callable(_quality_fn)):
        setattr(AccumulatedQualityRegressions, _quality_name,
                lambda self, fn=_quality_fn: fn())
