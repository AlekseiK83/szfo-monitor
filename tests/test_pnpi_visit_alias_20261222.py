"""Site aliases for one presidential visit, without merging different venues.
Install in tests/test_pnpi_visit_alias_20261222.py.
"""
import copy
import unittest
from unittest.mock import patch

import news_monitor as news

LO = 'Ленинградская область'


def card(title, *, summary='', when='2026-12-21', region=LO,
         actor='Владимир Путин', link='https://example.test/article'):
    return {
        'title':title,'summary':summary,'type':'visit','level':'head',
        'org_class':'podved','region':region,'date':when,'person':actor,
        'orgs': [],'link':link,'rank':2,'source':'Example','source_id':'ex'
    }


GOOGLE = card('Путин посетил филиал Курчатовского института в Ленинградской области',
              link='https://news.google.com/rss/articles/example')
KREMLIN = card('Посещение Петербургского института ядерной физики',
               summary='Владимир Путин посетил расположенный в Гатчине Петербургский институт ядерной физики имени Б. П. Константинова.',
               link='http://kremlin.ru/events/president/news/81591')


class PnpiVisitAliasRegression(unittest.TestCase):
    def test_aliases_identify_single_site(self):
        self.assertEqual(news.visit_canonical_site(GOOGLE), 'pnpi:gatchina')
        self.assertEqual(news.visit_canonical_site(KREMLIN), 'pnpi:gatchina')

    def test_real_cards_duplicate(self):
        self.assertTrue(news.same_named_institution_visit(GOOGLE, KREMLIN))
        self.assertTrue(news.similar(GOOGLE, KREMLIN))
        self.assertTrue(news.similar(KREMLIN, GOOGLE))

    def test_next_day_reprint_duplicate(self):
        later=card(GOOGLE['title'],when='2026-12-22')
        self.assertTrue(news.similar(later,KREMLIN))

    def test_other_actor_not_duplicate(self):
        other=copy.deepcopy(GOOGLE)
        other['title']='Мишустин посетил филиал Курчатовского института в Ленинградской области'
        other['person']='Михаил Мишустин'
        self.assertFalse(news.similar(other,KREMLIN))

    def test_four_days_gap_not_duplicate(self):
        later=card(GOOGLE['title'],when='2026-12-26')
        self.assertFalse(news.similar(later,KREMLIN))

    def test_parent_in_moscow_not_same_branch(self):
        moscow=card('Путин посетил филиал Курчатовского института в Москве',region='Москва')
        self.assertFalse(news.visit_canonical_site(moscow))
        self.assertFalse(news.similar(moscow,KREMLIN))

    def test_parent_meeting_not_site_visit(self):
        meeting=card('Путин встретился с президентом Курчатовского института Михаилом Ковальчуком')
        self.assertFalse(news.visit_canonical_site(meeting))
        self.assertFalse(news.similar(meeting,KREMLIN))

    def test_not_parent_global_alias(self):
        parent=card('Путин посетил Курчатовский институт в Москве',region='Москва')
        self.assertEqual(news.visit_canonical_site(parent),'')

    def test_wrong_event_type_not_duplicate(self):
        launch=copy.deepcopy(GOOGLE);launch['type']='launch'
        self.assertFalse(news.similar(launch,KREMLIN))

    def test_different_region_not_duplicate(self):
        wrong=copy.deepcopy(GOOGLE);wrong['region']='Архангельская область'
        self.assertFalse(news.same_named_institution_visit(wrong,KREMLIN))

    def test_gatchina_title_without_parent_matches(self):
        local=card('Путин посетил Институт ядерной физики в Гатчине')
        self.assertEqual(news.visit_canonical_site(local),'pnpi:gatchina')
        self.assertTrue(news.similar(local,KREMLIN))

    def test_reconcile_two_articles_one_card(self):
        det={'type':'visit','level':'head','org_class':'podved','orgs':[]}
        cfg={'organizations':{},'sources':[{'id':'ex','region':LO,'rank':2}]}
        with (patch.object(news,'detect_all',return_value=det),
              patch.object(news,'event_relevance',return_value=(True,'ok')),
              patch.object(news,'event_region',return_value=LO)):
            kept, _seen=news.reconcile(copy.deepcopy([GOOGLE,KREMLIN]),cfg)
        self.assertEqual(len(kept),1)
        self.assertEqual(kept[0]['region'],LO)


if __name__=='__main__':unittest.main()
