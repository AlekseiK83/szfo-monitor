"""Regression of the five 26 December reports, with live/archive/digest parity.
All feeds and Telegram delivery are mocked. No production files are written.
"""
import os
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

MUR = "Мурманская область"
DAY = date(2026, 12, 26)
ROWS = [{'title': 'Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области',
  'summary': 'Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».',
  'source': 'Президент России',
  'source_id': 'kremlin',
  'rank': 1,
  'type': 'appointment',
  'region': 'Мурманская область',
  'date': '2026-12-26',
  'level': 'head',
  'org_class': 'gov',
  'person': 'Семён Машкауцан',
  'orgs': [],
  'link': 'https://example.test/mur/0'},
 {'title': 'Путин назначил Машкауцана врио главы Мурманской области',
  'summary': '',
  'source': 'РИА Новости',
  'source_id': 'ria',
  'rank': 2,
  'type': 'appointment',
  'region': 'Мурманская область',
  'date': '2026-12-26',
  'level': 'head',
  'org_class': 'gov',
  'person': '',
  'orgs': [],
  'link': 'https://example.test/mur/1'},
 {'title': 'Губернатор под ёлочку: В Мурманской области новый глава',
  'summary': 'Президент РФ Владимир Путин подписал Указ «Об исполняющем обязанности Губернатора '
             'Мурманской области». «Назначить Машкауцана Семена Алексеевича временно исполняющим...',
  'source': 'СеверПост',
  'source_id': 'severpost',
  'rank': 3,
  'type': 'appointment',
  'region': 'Мурманская область',
  'date': '2026-12-26',
  'level': 'head',
  'org_class': 'gov',
  'person': '',
  'orgs': [],
  'link': 'https://example.test/mur/2'},
 {'title': 'Новым губернатором Мурманской области назначен Семён Машкауцан кто он такой, где родился и '
           'работал',
  'summary': '',
  'source': 'Google Новости · Мурманская область',
  'source_id': 'gnews_mur',
  'rank': 4,
  'type': 'appointment',
  'region': 'Мурманская область',
  'date': '2026-12-26',
  'level': 'head',
  'org_class': 'gov',
  'person': 'Семён Машкауцан',
  'orgs': [],
  'link': 'https://example.test/mur/3'},
 {'title': 'Путин назначил главой Мурманской области чиновника из оккупационной администрации '
           'Херсонской области. Ранее на этот пост прочили бывшего сотрудника ФСБ',
  'summary': '',
  'source': 'Google Новости · Мурманская область',
  'source_id': 'gnews_mur',
  'rank': 4,
  'type': 'appointment',
  'region': 'Мурманская область',
  'date': '2026-12-26',
  'level': 'head',
  'org_class': 'force',
  'person': '',
  'orgs': [],
  'link': 'https://example.test/mur/4'}]
SOURCES = [{'id': 'kremlin', 'name': 'Президент России', 'region': None, 'type': 'rss', 'rank': 1},
 {'id': 'ria', 'name': 'РИА Новости', 'region': None, 'type': 'rss', 'rank': 2},
 {'id': 'severpost', 'name': 'СеверПост', 'region': 'Мурманская область', 'type': 'site', 'rank': 3},
 {'id': 'gnews_mur',
  'name': 'Google Новости · Мурманская область',
  'region': 'Мурманская область',
  'type': 'rss',
  'rank': 4}]

def record(title, *, date="2026-12-26", region=MUR, typ="appointment", summary="", rank=3):
    return dict(ROWS[0], title=title, date=date, region=region, type=typ, summary=summary,
                rank=rank, person="", link="https://example.test/" + str(abs(hash(title))))

class GovernorDecision20261226(unittest.TestCase):
    def test_all_five_variants_pairs_and_keys(self):
        for row in ROWS:
            with self.subTest(title=row["title"]):
                self.assertEqual(n.governor_stage(row), "acting_governor")
                self.assertTrue(n.governor_key(row).startswith("govdecision:"))
                self.assertEqual(n.event_keys(row), [n.governor_key(row)])
        for a,b in combinations(ROWS,2):
            with self.subTest(a=a["title"], b=b["title"]):
                for x,y in ((a,b),(b,a)):
                    self.assertTrue(n.same_governor_event(x,y))
                    self.assertTrue(n.similar(x,y))
                    self.assertTrue(n.publication_match(x,y,legacy_keys=False))

    def test_named_identity_and_windows(self):
        a=ROWS[0]
        b=record("Путин назначил Семёна Машкауцана врио губернатора Мурманской области",date="2027-01-06")
        self.assertTrue(n.publication_match(a,b,legacy_keys=False))
        self.assertFalse(n.publication_match(a,dict(b,date="2027-01-12")))
        self.assertFalse(n.publication_match(a,dict(ROWS[-1],date="2026-12-30")))
        self.assertTrue(n.publication_match(a,dict(ROWS[-1],date="2026-12-28")))
        for t in ("Иван Петров назначен врио губернатора Мурманской области",
                  "Семён Машкауцанов назначен врио губернатора Мурманской области",
                  "Алексей Машкауцан назначен врио губернатора Мурманской области"):
            with self.subTest(t=t):
                self.assertFalse(n.publication_match(a,record(t)))
        self.assertFalse(n.publication_match(a,dict(a,region="Псковская область",link="https://example.test/other")))
        for t,typ in (
            ("Андрей Чибис ушёл в отставку с поста губернатора Мурманской области","leave"),
            ("Семён Машкауцан избран губернатором Мурманской области","appointment"),
            ("Семён Машкауцан вступил в должность губернатора Мурманской области","appointment"),
            ("Семён Машкауцан назначен заместителем губернатора Мурманской области","appointment"),
            ("Семён Машкауцан назначен министром Мурманской области","appointment")):
            with self.subTest(t=t):
                self.assertFalse(n.publication_match(a,record(t,typ=typ)))

    def test_destination_not_mention(self):
        for title in (
            "Губернатор Мурманской области назначил Ивана Петрова министром",
            "Иван Петров назначен губернатором Мурманской области министром",
            "Иван Петров назначен заместителем губернатора Мурманской области",
            "Екатерина Демянчук из Вологодской области возглавила пресс-службу правительства Карелии",
            "Иван Петров возглавил областное управление ФСБ",
            "Врио губернатора Мурманской области назначил нового главу комитета"):
            with self.subTest(title=title):
                self.assertEqual(n.governor_stage(record(title)), "")
        self.assertEqual(n.governor_stage(record("В Мурманской области новый глава",summary="Губернатор представил главу комитета")), "")
        for title in (
            "Путин назначил Ивана Петрова врио главы региона",
            "Иван Петров назначен временно исполняющим обязанности губернатора",
            "Мурманскую область возглавил Иван Петров",
            "Иван Петров возглавил Мурманскую область",
            "Новым губернатором Мурманской области стал Иван Петров",
            "Иван Петров стал и. о. губернатора Мурманской области",
            "Мурманскую область временно возглавил Иван Петров",
            "Врио губернатора Мурманской области назначили Ивана Петрова",
            "Путин подписал указ о назначении Ивана Петрова врио губернатора Мурманской области"):
            with self.subTest(title=title):
                self.assertEqual(n.governor_stage(record(title)), "acting_governor")

    def test_unnamed_better_rank_cannot_bridge_different_people(self):
        a=record("Иван Петров назначен врио губернатора Мурманской области")
        b=record("Семён Машкауцан назначен врио губернатора Мурманской области")
        c=dict(ROWS[-1],rank=1)
        self.assertFalse(n.publication_match(a,b))
        self.assertEqual(set(r["title"] for r in sorted([c,a,b],key=n.priority)[:2]),{a["title"],b["title"]})
        kept,_=n.reconcile(deepcopy([c,a,b]),{"sources":[],"organizations":{}})
        self.assertEqual({r["title"] for r in kept},{a["title"],b["title"]})
        # A surname alone is also an ambiguous bridging identity.
        d=record("Алексей Петров назначен врио губернатора Мурманской области")
        e=record("Путин назначил Петрова врио губернатора Мурманской области",rank=1)
        self.assertEqual({r["title"] for r in sorted([a,e,d],key=n.priority)[:2]}, {a["title"],d["title"]})
        self.assertFalse(n.publication_match(a,d))

    def test_real_feed_archive_and_telegram_repeat(self):
        config={"sources":SOURCES,"organizations":{}}
        with TemporaryDirectory() as td, ExitStack() as st:
            root=Path(td)
            for attr,filename in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json",
                        "SEEN_FILE":"seen.json","FEEDS_CACHE":"feeds.json","RUN_SUMMARY":"summary.json",
                        "PAGE_FILE":"news.html","TRACE_FILE":"trace.json"}.items():
                st.enter_context(patch.object(n,attr,root/filename))
            st.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
            n.save_json(n.SOURCES_FILE,config)
            n.save_json(n.EVENTS_FILE,[])
            n.save_json(n.SEEN_FILE,{})
            feeds={}
            for row in ROWS:
                feeds.setdefault(row["source_id"],[]).append({k:row[k] for k in ("title","summary","link","date")})
            st.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(feeds.get(src["id"],[]),"ok")))
            fresh,_=n.run(DAY,verbose=False)
            self.assertEqual([r["title"] for r in fresh],[ROWS[0]["title"]])
            self.assertEqual(fresh[0]["source_id"],"kremlin")
            archive=n.load_json(n.EVENTS_FILE,[])
            self.assertEqual(len(archive),1)
            self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["new"],fresh)
            rebuilt,_=n.reconcile(deepcopy(ROWS),config)
            self.assertEqual([r["title"] for r in rebuilt],[ROWS[0]["title"]])
            self.assertIn(ROWS[0]["title"],n.PAGE_FILE.read_text())
            st.enter_context(patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test","TELEGRAM_CHAT_ID":"42"}))
            send=st.enter_context(patch("notify_telegram.send",return_value=True))
            self.assertEqual(n.notify(),0)
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            for entries in feeds.values():
                for raw in entries:
                    raw["date"]="2026-12-27"
                    raw["link"] += "/repeat"
            fresh,_=n.run(date(2026,12,27),verbose=False)
            self.assertEqual(fresh,[])
            self.assertEqual(len(n.load_json(n.EVENTS_FILE,[])),1)
            self.assertEqual(n.notify(),0)
            self.assertEqual(send.call_count,1)
            # Independently prove that the last notification gate blocks a
            # corrupt digest even if every duplicate exists in the archive.
            n.save_json(n.EVENTS_FILE,ROWS)
            n.save_json(n.RUN_SUMMARY,{"new":ROWS,"diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(),1)
            self.assertEqual(send.call_count,1)

if __name__ == "__main__":
    unittest.main()
