"""Regression tests for 22 Dec 2026 editorial/visit/false-positive fixes.

Run in the repository with: python -m unittest discover -s tests -q
These are ordinary unittest cases (unlike pytest-only top-level functions).
"""
from datetime import date, timedelta
from unittest.mock import patch
import copy
import unittest
import news_monitor as news

PUTIN_VISIT_A = {
    'type': 'visit', 'level': 'head', 'region': 'Ленинградская область',
    'title': 'Путин посетил Институт ядерной физики в Гатчине',
    'summary': '', 'date': '2026-12-21', 'orgs': ['Петербургский институт ядерной физики'],
    'person': 'Владимир Путин',
}
PUTIN_VISIT_B = {
    'type': 'visit', 'level': 'head', 'region': 'Санкт-Петербург',
    'title': 'Посещение Петербургского института ядерной физики',
    'summary': 'Владимир Путин посетил расположенный в Гатчине Петербургский институт ядерной физики имени Б. П. Константинова.',
    'date': '2026-12-21', 'orgs': ['Петербургский институт ядерной физики'],
    'person': 'Владимир Путин',
}
COURT = 'Рассмотрение апелляционной жалобы экс-губернатора Чибиса назначено на 23 декабря'
PROTOCOL = ('Вице-губернатор Ленинградской области по безопасности Ярослав Серов встретил '
            'в аэропорту Пулково Премьер-министра Республики Армения Никола Пашиняна.')
ANIMAL = 'Умер легендарный макак Министр'
RUBRIC = '21 Декабря Промышленность Продукция новгородского предприятия «Трансвит» признана лучшей в России'


class Dec22NewsQualityTests(unittest.TestCase):
    def test_president_institute_cross_source_duplicates(self):
        self.assertTrue(news.same_named_institution_visit(PUTIN_VISIT_A, PUTIN_VISIT_B))
        self.assertTrue(news.similar(PUTIN_VISIT_A, PUTIN_VISIT_B))

    def test_venue_city_overrides_named_institution_city(self):
        # A Petersburg-named institute is physically in Gatchina.
        source = {'region': None}
        title = PUTIN_VISIT_B['title']
        summary = PUTIN_VISIT_B['summary']
        self.assertEqual(news.event_region(source, title, summary,
                                           {'type': 'visit', 'orgs': []}),
                         'Ленинградская область')

    def test_visit_same_city_same_person_different_institute_is_distinct(self):
        b = dict(PUTIN_VISIT_A, title='Путин посетил Институт физики атмосферы в Гатчине')
        self.assertFalse(news.similar(PUTIN_VISIT_A, b))

    def test_visit_same_place_different_person_is_distinct(self):
        b = dict(PUTIN_VISIT_A, title='Мишустин посетил Институт ядерной физики в Гатчине',
                 summary='Михаил Мишустин посетил институт')
        self.assertFalse(news.similar(PUTIN_VISIT_A, b))

    def test_visit_same_person_different_region_without_common_locality_not_merged(self):
        b = dict(PUTIN_VISIT_B, summary='Владимир Путин посетил Петербургский институт ядерной физики.')
        self.assertFalse(news.similar(PUTIN_VISIT_A, b))

    def test_visit_after_three_days_not_duplicate(self):
        b = dict(PUTIN_VISIT_B, date='2026-12-26')
        self.assertFalse(news.similar(PUTIN_VISIT_A, b))

    def test_visit_no_org_month_key(self):
        other = dict(PUTIN_VISIT_A, date='2026-12-28')
        self.assertNotEqual(news.event_key(PUTIN_VISIT_A), news.event_key(other))

    def test_different_visit_titles_have_distinct_keys_but_semantic_match(self):
        self.assertNotEqual(news.event_key(PUTIN_VISIT_A), news.event_key(PUTIN_VISIT_B))
        self.assertTrue(news.similar(PUTIN_VISIT_A, PUTIN_VISIT_B))

    def test_new_novgorod_rubric_removed(self):
        self.assertEqual(news.clean_listing_headline(RUBRIC),
                         'Продукция новгородского предприятия «Трансвит» признана лучшей в России')

    def test_existing_novgorod_rubric_still_removed(self):
        text = '15 Декабря Общество Светлана Щукина назначена председателем комитета'
        self.assertEqual(news.clean_listing_headline(text),
                         'Светлана Щукина назначена председателем комитета')

    def test_genuine_industry_first_word_kept(self):
        text = 'Промышленность Новгородской области увеличила выпуск продукции'
        self.assertEqual(news.clean_listing_headline(text), text)

    def test_genuine_date_headline_preserved(self):
        text = '21 декабря назначили председателя комитета по промышленности Новгородской области'
        self.assertEqual(news.clean_listing_headline(text), text)

    def test_court_hearing_with_date_not_office_appointment(self):
        self.assertTrue(news.scheduled_court_hearing_only(COURT))
        self.assertIsNone(news.detect_all(COURT, 'Мещанский суд Москвы рассмотрит жалобу.', {}))

    def test_truncated_hearing_rejected(self):
        incomplete = COURT.rsplit(' ', 2)[0] + ' на'
        self.assertTrue(news.visibly_truncated_headline(incomplete))
        self.assertIsNone(news.detect_all(incomplete, '', {}))

    def test_hearing_appointment_reversed_words_rejected(self):
        title = 'В Мурманской области назначено судебное заседание по апелляционной жалобе'
        self.assertTrue(news.scheduled_court_hearing_only(title))
        self.assertIsNone(news.detect_all(title, '', {}))

    def test_appointment_of_real_person_survives(self):
        title = 'Иван Петров назначен министром экономики Новгородской области'
        det = news.detect_all(title, '', {})
        self.assertIsNotNone(det)
        self.assertEqual(det['type'], 'appointment')

    def test_court_reference_cannot_veto_separate_office_appointment(self):
        title = 'Назначен новый председатель суда, рассмотрение жалобы назначено на 23 декабря'
        self.assertFalse(news.scheduled_court_hearing_only(title))

    def test_appeal_court_date_not_processual_stage(self):
        self.assertIsNone(news.detect_all(COURT, 'Жалоба зарегистрирована в суде.', {}))

    def test_airport_greeting_without_visit_filtered(self):
        self.assertTrue(news.routine_protocol_arrival(PROTOCOL))
        self.assertIsNone(news.detect_all(PROTOCOL,
                          'Он прибыл для участия в мероприятиях с главами государств СНГ.', {}))

    def test_working_visit_not_filtered(self):
        headline = 'Путин посетил крупный промышленный комплекс в Санкт-Петербурге'
        self.assertFalse(news.routine_protocol_arrival(headline))

    def test_airport_meeting_plus_substantive_action_in_headline_kept(self):
        headline = ('В аэропорту Пулково встретили президента делегации, '
                    'подписали соглашение о строительстве завода')
        self.assertFalse(news.routine_protocol_arrival(headline))

    def test_animal_with_official_nickname_is_excluded(self):
        self.assertTrue(news.routine_animal_obituary(ANIMAL))
        self.assertIsNone(news.detect_all(ANIMAL,
                          'Ушёл из жизни макак по кличке Министр из Тульского экзотариума.', {}))

    def test_generic_animal_death_is_not_executive_death(self):
        self.assertTrue(news.routine_animal_obituary('Скончался знаменитый тигр в зоопарке'))

    def test_actual_minister_obituary_not_animal_due_to_background(self):
        title = 'Умер министр экономики, известный защитой макак'
        self.assertFalse(news.routine_animal_obituary(title))

    def test_not_filter_actual_leader_as_animals(self):
        self.assertFalse(news.routine_animal_obituary('Умер министр экономики Республики Коми'))

    def test_energy_launch_regression(self):
        title = ('В преддверии Дня энергетика запустили четвёртый водогрейный '
                 'котёл на Юго-Западной ТЭЦ. Проект развития станции завершён.')
        self.assertFalse(news.routine_energy_equipment_start(title, 'Вышла на проектную мощность 710 Гкал/ч.'))

    def test_old_false_governor_demand_still_rejected(self):
        title = 'В Северодвинске потребовали отправить в отставку губернатора Александра Цибульского'
        self.assertIsNone(news.detect_all(title, '', {}))

    def test_existing_tram_stage_distinction(self):
        a = {'type': 'launch', 'title': 'В Петербурге запустили второй этап трамвайной линии «Славянка»',
             'region': 'Санкт-Петербург', 'date': '2026-12-16', 'orgs': []}
        b = dict(a, title='В Петербурге запустили первый этап трамвайной линии «Славянка»')
        self.assertFalse(news.similar(a, b))

    def test_rebuild_reconciliation_removes_three_false_positive_cards_and_merges_visit(self):
        originals = [copy.deepcopy(PUTIN_VISIT_A), copy.deepcopy(PUTIN_VISIT_B)]
        originals += [
            {'type': 'status', 'region': 'Новгородская область', 'title': RUBRIC,
             'date': '2026-12-21', 'summary': '', 'orgs': ['Трансвит'],
             'source_id': 'novreg', 'link': 'https://www.novreg.ru/medianews/news/99492/'},
            {'type': 'appointment', 'region': 'Мурманская область', 'title': COURT,
             'date': '2026-12-21', 'summary': '', 'orgs': [], 'source_id': 'bport',
             'link': 'https://b-port.com/news/371107'},
            {'type': 'visit', 'region': 'Ленинградская область', 'title': PROTOCOL,
             'date': '2026-12-21', 'summary': 'Он прибыл на мероприятие глав государств СНГ.',
             'orgs': [], 'source_id': 'lenobl', 'link': 'https://t.me/lenobladminka/31739'},
            {'type': 'obituary', 'region': 'Псковская область', 'title': ANIMAL,
             'date': '2026-12-21', 'summary': 'Ушёл из жизни макак Тульского экзотариума.',
             'orgs': [], 'source_id': 'pskov', 'link': 'https://informpskov.ru/news/525825.html'},
        ]
        for i, ev in enumerate(originals):
            ev.setdefault('source_id', 'visitor' if i == 0 else 'president')
            ev.setdefault('link', 'https://example.org/article/' + str(i))
            ev.setdefault('person', '')
            ev.setdefault('level', 'head')
            ev.setdefault('rank', 3)
        cfg = {'organizations': {'Новгородская область': ['Трансвит'],
                                 'Ленинградская область': ['Петербургский институт ядерной физики']},
               'sources': [{'id': ev['source_id'], 'region': ev['region'], 'rank': 3,
                            'type': 'telegram' if ev['source_id'] == 'lenobl' else 'rss'}
                           for ev in originals]}
        with (patch.object(news, 'check_relevance', return_value=(True, 'test_ok')),
              patch.object(news, 'event_region', side_effect=lambda source, title, summary, det: source.get('region'))):
            kept, _ = news.reconcile(originals, cfg)
        self.assertEqual(len(kept), 2)
        self.assertEqual(sum(e['type'] == 'visit' for e in kept), 1)
        self.assertEqual(sum(e['type'] == 'status' for e in kept), 1)
        self.assertTrue(any(e['title'] == 'Продукция новгородского предприятия «Трансвит» признана лучшей в России' for e in kept))

    def test_relevance_reason_for_court_animal_protocol(self):
        det = {'type': 'appointment', 'level': 'head', 'orgs': []}
        source = {'region': 'Мурманская область'}
        cases = [(COURT, 'court_hearing_schedule_not_office_appointment'),
                 (ANIMAL, 'animal_obituary_not_public_official'),
                 (PROTOCOL, 'routine_airport_protocol_arrival')]
        for title, expected in cases:
            with self.subTest(title=title):
                ok, reason = news.event_relevance(title, '', det, source, {})
                self.assertFalse(ok)
                self.assertEqual(reason, expected)


if __name__ == '__main__':
    unittest.main()
