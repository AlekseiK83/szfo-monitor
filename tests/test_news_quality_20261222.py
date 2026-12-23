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


class Dec23HeadlineScopeTests(unittest.TestCase):
    # Exact RSS title from the reported run; test links below are synthetic.
    BROKEN = ('Кадры задержания первого зампреда правительства республики Коми '
              'Антона Виноградова в купе поезда опубликовали после вынесения ему '
              'приговора. Виноградову назначили 12... 2026')
    SOURCE = {'id': 'gnews_komi', 'name': 'Google Новости · Республика Коми',
              'type': 'rss', 'region': 'Республика Коми', 'rank': 4}

    def test_exact_incident_rejected_by_all_publication_entrypoints(self):
        self.assertTrue(news.visibly_truncated_headline(self.BROKEN))
        self.assertIsNone(news.detect(self.BROKEN, '', {}))
        self.assertIsNone(news.detect_all(self.BROKEN, '', {}))
        self.assertEqual(news.event_relevance(
            self.BROKEN, '', {'type': 'appointment'}, self.SOURCE, {}),
            (False, 'detention_footage_not_new_procedural_event'))

    def test_ellipsis_and_google_year_are_incomplete(self):
        # Synthetic variants isolate the incomplete-title guard.
        for end in ('...', '…', '... 2026', '… 2026'):
            title = 'В Коми председателем правительства назначили' + end
            with self.subTest(end=end):
                self.assertTrue(news.visibly_truncated_headline(title))
                self.assertIsNone(news.detect_all(title, '', {}))

    def test_internal_ellipsis_and_year_are_not_automatic_rejections(self):
        for title in ('В 2026 году министром Коми назначен Иван Петров',
                      'В Коми назначили... нового министра транспорта Ивана Петрова'):
            self.assertFalse(news.visibly_truncated_headline(title))

    def test_completed_event_with_clipped_annotation_is_preserved(self):
        for title in (
            'Министром транспорта Коми назначен Иван Петров Подробности решения правительства…',
            'В Псковской области открыли новый завод по производству оборудования…'):
            self.assertFalse(news.visibly_truncated_headline(title))

    def test_complete_footage_post_is_not_a_new_event(self):
        for title in (
            self.BROKEN.replace('12... 2026', '12 лет колонии'),
            'ФСБ показала кадры задержания губернатора Мурманской области',
            'Опубликовано видео задержания первого зампреда правительства Коми',
            'Кадры ареста министра Коми появились в интернете'):
            with self.subTest(title=title):
                self.assertEqual(news.headline_scope_rejection(title),
                                 'detention_footage_not_new_procedural_event')
                self.assertIsNone(news.detect_all(title, 'МВД подтвердило задержание.', {}))

    def test_appointed_prison_term_is_not_an_office(self):
        # Synthetic wording with different order, units and numeric spelling.
        for title in (
            'Первому зампреду правительства Коми назначили 12 лет колонии',
            'Министру Коми назначили двенадцать лет лишения свободы',
            'Губернатору Мурманской области назначили 18 месяцев заключения'):
            with self.subTest(title=title):
                self.assertTrue(news.nonpersonnel_penalty_appointment(title))
                self.assertIsNone(news.detect_all(title, '', {}))

    def test_independent_appointment_after_penalty_still_detected(self):
        title = ('После приговора прежнему министру в Коми назначили '
                 'нового министра транспорта Ивана Петрова')
        self.assertFalse(news.nonpersonnel_penalty_appointment(title))
        self.assertEqual(news.detect_all(title, '', {})['type'], 'appointment')

    def test_real_decision_before_supporting_footage_is_not_blocked(self):
        for title in (
            'МВД задержало губернатора Мурманской области: опубликованы кадры задержания',
            'Суд арестовал губернатора Мурманской области: ФСБ показала кадры задержания'):
            self.assertFalse(news.headline_scope_rejection(title))
            self.assertEqual(news.detect_all(title, '', {})['type'], 'proceeding')

    def test_footage_in_annotation_does_not_override_primary_appointment(self):
        title = 'Министром транспорта Коми назначен Иван Петров'
        summary = 'ФСБ показала кадры задержания прежнего министра.'
        self.assertFalse(news.headline_scope_rejection(title, summary))
        self.assertEqual(news.detect_all(title, summary, {})['type'], 'appointment')

    def test_exact_rss_parse_preserves_evidence_but_classifier_rejects(self):
        xml = ('<rss><channel><link>https://news.google.com/</link><item><title>'
               + self.BROKEN + ' - ВКонтакте</title><link>https://example.test/post</link>'
               '</item></channel></rss>')
        item = news.parse_feed(xml)[0]
        self.assertEqual(item['title'], self.BROKEN)
        self.assertIsNone(news.detect_all(item['title'], item['summary'], {}))

    def test_archived_card_removed_and_next_two_runs_send_no_alert(self):
        from contextlib import ExitStack, redirect_stdout
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import notify_telegram as nt
        record = {**self.SOURCE, 'source_id': self.SOURCE['id'],
                  'source': self.SOURCE['name'], 'title': self.BROKEN, 'summary': '',
                  'link': 'https://example.test/footage', 'date': '2026-12-22',
                  'type': 'appointment', 'level': 'deputy', 'org_class': 'gov',
                  'person': 'Антона Виноградова', 'orgs': []}
        cfg = {'sources': [self.SOURCE], 'organizations': {}}
        with TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            for attr, filename in {'SOURCES_FILE': 'sources.json', 'EVENTS_FILE': 'events.json',
                    'SEEN_FILE': 'seen.json', 'FEEDS_CACHE': 'feeds.json',
                    'RUN_SUMMARY': 'summary.json', 'PAGE_FILE': 'news.html',
                    'TRACE_FILE': 'trace.json'}.items():
                stack.enter_context(patch.object(news, attr, root / filename))
            stack.enter_context(patch('news_diagnostics.TRACE_FILE', root / 'trace.json'))
            stack.enter_context(patch.object(news, 'fetch_source', return_value=([record], 'ok')))
            stack.enter_context(patch.dict('os.environ', {
                'TELEGRAM_BOT_TOKEN': 'test-token', 'TELEGRAM_CHAT_ID': '123'}))
            sender = stack.enter_context(patch.object(nt, 'send'))
            stack.enter_context(redirect_stdout(StringIO()))
            news.save_json(news.SOURCES_FILE, cfg)
            news.save_json(news.EVENTS_FILE, [record])
            for _ in range(2):
                fresh, _statuses = news.run(date(2026, 12, 23), verbose=False)
                self.assertEqual(fresh, [])
                self.assertEqual(news.load_json(news.EVENTS_FILE, []), [])
                summary = news.load_json(news.RUN_SUMMARY, {})
                self.assertEqual(summary['new'], [])
                self.assertEqual(summary['diagnostics']['rejection_reasons'].get(
                    'detention_footage_not_new_procedural_event'), 1)
                self.assertNotIn('Виноградов', news.PAGE_FILE.read_text('utf-8'))
                self.assertEqual(news.notify(), 0)
            sender.assert_not_called()


if __name__ == '__main__':
    unittest.main()
