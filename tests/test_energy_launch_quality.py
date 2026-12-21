"""Regressions for significant energy commissioning and Telegram headlines."""
import unittest
import news_monitor as news

SOURCE_TITLE = (
    'В преддверии Дня энергетика сделали ещё один важный шаг для обеспечения '
    'теплом новых жилых кварталов и социальных объектов на юго-западе Петербурга '
    '– запустили четвёртый водогрейный котёл на Юго-Западной ТЭЦ. '
    'Масштабный проект по развитию станции завершён.')
SOURCE_SUMMARY = 'Она вышла на проектную тепловую мощность – 710 Гкал/ч.'
EXPECTED = ('На Юго-Западной ТЭЦ запустили четвёртый водогрейный котёл '
            '— завершён проект расширения станции')


class EnergyLaunchQualityTests(unittest.TestCase):
    def test_telegram_title_removes_intro_without_inventing_scale(self):
        self.assertEqual(news.energy_launch_headline(SOURCE_TITLE, SOURCE_SUMMARY), EXPECTED)
        self.assertEqual(news.energy_launch_headline(EXPECTED, SOURCE_SUMMARY), EXPECTED)

    def test_source_is_significant_completed_project(self):
        self.assertTrue(news.energy_project_milestone(SOURCE_TITLE, SOURCE_SUMMARY))
        self.assertFalse(news.routine_energy_equipment_start(SOURCE_TITLE, SOURCE_SUMMARY))

    def test_parsed_telegram_title_is_short(self):
        self.assertEqual(news.energy_launch_headline(news.telegram_post_title(SOURCE_TITLE), SOURCE_TITLE), EXPECTED)

    def test_routine_boiler_after_repair_is_rejected(self):
        self.assertTrue(news.routine_energy_equipment_start(
            'На районной ТЭЦ запустили новый котёл после ремонта',
            'Провели очередную проверку оборудования'))

    def test_capacity_alone_does_not_invent_project_completion(self):
        title = ('В Петербурге сообщили, что запустили новый водогрейный котёл '
                 'на Южной ТЭЦ. Установленная мощность достигла 200 Гкал/ч.')
        self.assertNotIn('завершён проект', news.energy_launch_headline(title, ''))

    def test_unrelated_headline_is_preserved(self):
        title = 'В Ленинградской области запущен новый производственный цех'
        self.assertEqual(news.energy_launch_headline(title), title)

    def test_real_large_energy_launch_is_not_excluded(self):
        title = 'На Северной ТЭЦ запустили новый котёл'
        summary = 'После запуска станция вышла на проектную тепловую мощность.'
        self.assertFalse(news.routine_energy_equipment_start(title, summary))

    def test_routine_unit_launch_is_rejected_in_relevance(self):
        title = 'На районной ТЭЦ запустили новый котёл после ремонта'
        result, reason = news.event_relevance(
            title, 'Проверка оборудования прошла штатно',
            {'type':'launch','level':'head','orgs':[]},
            {'region':'Санкт-Петербург'}, {})
        self.assertFalse(result)
        self.assertEqual(reason, 'energy_unit_without_significant_project_milestone')


if __name__ == '__main__':
    unittest.main()
