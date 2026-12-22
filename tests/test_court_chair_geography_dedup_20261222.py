"""Regression: chair of a regional arbitration court, from decree to taking office.

A named appointment can be republished weeks later and by former-office media.
Neither the publication region nor former employer defines the target region.
Run: python -m unittest discover -s tests -q
"""
import copy
import unittest
from datetime import date
from unittest.mock import patch

import news_monitor as news

TARGET = 'Республика Карелия'
OLD = 'Вологодская область'
DECREE_TITLE = 'Судья из Вологодской области Игорь Чапаев возглавил Арбитражный суд Карелии'
REPOST_TITLE = 'В Арбитражном суде Карелии впервые за два года назначили нового председателя'
REPOST_SUMMARY = '18 декабря к исполнению обязанностей приступил Игорь Чапаев, бывший глава Арбитражного суда Вологодской области.'


def card(title, when='2026-12-21', region=TARGET, summary='', person='Игорь Чапаев'):
    return {'type':'appointment','level':'head','org_class':'force',
            'title':title,'summary':summary,'person':person,
            'date':when,'region':region,'orgs':[],
            'source':'Региональные новости','source_id':'local',
            'rank':3,'link':'https://example.org/court/' + when + '/' + str(len(title))}


class CourtChairTransferTests(unittest.TestCase):
    def test_target_region_from_title_not_biographical_old_court(self):
        src={'id':'local','region':OLD,'rank':3}
        det={'type':'appointment','level':'head','orgs':[]}
        self.assertEqual(news.event_region(src, REPOST_TITLE, REPOST_SUMMARY, det), TARGET)

    def test_origin_before_target_in_headline_is_not_region(self):
        src={'id':'local','region':OLD,'rank':3}
        det={'type':'appointment','level':'head','orgs':[]}
        self.assertEqual(news.event_region(src, DECREE_TITLE, '', det), TARGET)

    def test_explicit_former_court_not_target(self):
        title = ('Бывший председатель Арбитражного суда Вологодской области '
                 'Игорь Чапаев назначен председателем Арбитражного суда Карелии')
        self.assertEqual(news.arbitration_chair_target_region(title), TARGET)

    def test_decree_and_joining_office_same_event_26_days_apart(self):
        a=card(DECREE_TITLE,when='2026-11-26')
        b=card(REPOST_TITLE,when='2026-12-22',region=OLD,summary=REPOST_SUMMARY,person='')
        self.assertTrue(news.same_arbitration_chair_appointment(a,b))
        self.assertTrue(news.similar(a,b))
        self.assertEqual(news.event_keys(a),news.event_keys(b))

    def test_one_day_renewed_story_same_event(self):
        a=card('Игорь Чапаев вступил в должность председателя Арбитражного суда Карелии')
        b=card(REPOST_TITLE,when='2026-12-22',summary=REPOST_SUMMARY,person='')
        self.assertTrue(news.similar(a,b))

    def test_same_person_different_regional_court_not_duplicate(self):
        a=card('Игорь Чапаев назначен председателем Арбитражного суда Вологодской области', region=OLD)
        b=card('Игорь Чапаев назначен председателем Арбитражного суда Карелии')
        self.assertFalse(news.similar(a,b))
        self.assertNotEqual(news.event_keys(a),news.event_keys(b))

    def test_same_court_different_people_not_duplicate(self):
        a=card('Игорь Чапаев назначен председателем Арбитражного суда Карелии')
        b=card('Алексей Смирников назначен председателем Арбитражного суда Карелии',person='Алексей Смирников')
        self.assertFalse(news.similar(a,b))
        self.assertNotEqual(news.event_keys(a),news.event_keys(b))

    def test_deputy_not_chair(self):
        a=card('Игорь Чапаев назначен председателем Арбитражного суда Карелии')
        b=card('Игорь Чапаев назначен заместителем председателя Арбитражного суда Карелии')
        b['level']='deputy'
        self.assertFalse(news.similar(a,b))
        self.assertNotEqual(news.event_keys(a),news.event_keys(b))

    def test_after_forty_five_days_not_unconditionally_same_event(self):
        a=card(DECREE_TITLE,when='2026-11-01')
        b=card(REPOST_TITLE,when='2026-12-22',summary=REPOST_SUMMARY,person='')
        self.assertFalse(news.similar(a,b))

    def test_seen_memory_blocks_later_duplicate(self):
        a=card(DECREE_TITLE,when='2026-11-26')
        b=card(REPOST_TITLE,when='2026-12-22',summary=REPOST_SUMMARY,person='')
        oldkeys=news.event_keys(a)
        self.assertTrue(oldkeys[0].startswith('courtchair:'))
        self.assertTrue(news.blocked_by_seen(news.event_keys(b), {oldkeys[0]:'2026-11-26'}, date(2026,12,22)))

    def test_seen_memory_expires_after_forty_five_days(self):
        a=card(DECREE_TITLE,when='2026-11-01')
        k=news.event_keys(a)[0]
        self.assertFalse(news.blocked_by_seen([k], {k:'2026-11-01'}, date(2026,12,22)))

    def test_deputy_with_wrong_metadata_still_not_chair(self):
        a=card('Игорь Чапаев назначен председателем Арбитражного суда Карелии')
        b=card('Игорь Чапаев назначен заместителем председателя Арбитражного суда Карелии')
        # An upstream detector can mislabel the role, but text remains decisive.
        b['level']='head'
        self.assertFalse(news.same_arbitration_chair_appointment(a,b))
        self.assertFalse(news.similar(a,b))

    def test_archive_rebuild_corrects_region_and_merges(self):
        a=card(DECREE_TITLE,when='2026-11-26',region=OLD)
        b=card(REPOST_TITLE,when='2026-12-22',region=OLD,summary=REPOST_SUMMARY,person='')
        a['link']='https://example.org/a'
        b['link']='https://example.org/b'
        det={'type':'appointment','level':'head','org_class':'force','orgs':[]}
        cfg={'organizations':{},'sources':[{'id':'local','region':OLD,'rank':3}]}
        with (patch.object(news,'detect_all',return_value=det),
              patch.object(news,'event_relevance',return_value=(True,'ok'))):
            result,seen=news.reconcile(copy.deepcopy([a,b]),cfg)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['region'],TARGET)
        self.assertEqual(result[0]['person'],'Игорь Чапаев')
        self.assertTrue(any(k.startswith('courtchair:') for k in seen))

    def test_unrelated_appointment_stays_separate_in_rebuild(self):
        a=card('Игорь Чапаев назначен председателем Арбитражного суда Карелии',when='2026-12-21')
        b=card('Алексей Смирников назначен председателем Арбитражного суда Мурманской области',when='2026-12-22',person='Алексей Смирников')
        self.assertFalse(news.similar(a,b))

if __name__ == '__main__':
    unittest.main()
