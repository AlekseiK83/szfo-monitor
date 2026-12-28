"""Regression for protocol presentation vs. a new appointment, 28 December.

Exact repository rows, plus cross-region and negative controls.
No production files or Telegram API calls.
"""
import os
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import news_monitor as n

ROWS = [{'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области',
  'summary': 'Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».',
  'link': 'http://kremlin.ru/events/president/news/81680',
  'date': '2026-12-26',
  'source': 'Президент России',
  'source_id': 'kremlin',
  'rank': 1,
  'person': 'Семён Машкауцан',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'Руденя представил нового врио губернатора Мурманской области',
  'summary': 'Полномочный представитель президента в Северо-Западном федеральном округе Игорь Руденя 28 '
             'декабря представил в правительстве Мурманской области временно исполняющего обязанности '
             'губернатора Семена Машкауцана. На встрече с новым врио присутствовали члены правительства '
             'региона, депутаты областной думы, главы муниципалитетов и представители силовых ведомств. '
             'Господин Руденя, обращаясь к новому руководителю Мурманской области, призвал уделить '
             'особое внимание социальной сфере и вопросам демографии, а также поддержке семей с детьми, '
             'участников СВО и их родственников.',
  'link': 'https://www.kommersant.ru/doc/9225565',
  'date': '2026-12-28',
  'source': 'Коммерсантъ Санкт-Петербург',
  'source_id': 'kommersant_spb',
  'rank': 2,
  'person': 'Игорь Руденя',
  'orgs': []},
 {'type': 'appointment',
  'level': 'head',
  'org_class': 'gov',
  'region': 'Мурманская область',
  'title': 'В Мурманске официально представили нового главу региона',
  'summary': 'В Мурманске официально представили нового главу региона Сегодня полпред президента России '
             'на Северо-Западе Игорь Руденя представил правительству Мурманской области врио '
             'губернатора Семена Машкауцана. Среди главных задач нового руководителя региона – развитие '
             'социальной сферы, улучшение демографической ситуации, поддержка семей с детьми, '
             'участников СВО и их близких. При этом Руденя подчеркнул, что все успешные начинания '
             'предыдущей команды необходимо сохранить. Напомним, указ о назначении Семена Машкауцана '
             'Владимир Путин подписал 26 декабря. Не грузятся фото и видео? Читайте нас в MAX',
  'link': 'https://t.me/tv21_life/17213',
  'date': '2026-12-28',
  'source': 'ТВ-21 (Telegram)',
  'source_id': 'tv21_tg',
  'rank': 3,
  'person': 'Северо-Западе Игорь',
  'orgs': []}]
SOURCES = [{'id': 'kremlin', 'name': 'Президент России', 'type': 'rss', 'region': None, 'rank': 1},
 {'id': 'kommersant_spb',
  'name': 'Коммерсантъ Санкт-Петербург',
  'type': 'rss',
  'region': None,
  'rank': 2},
 {'id': 'tv21_tg',
  'name': 'ТВ-21 (Telegram)',
  'type': 'telegram',
  'region': 'Мурманская область',
  'rank': 3}]

CFG = {"sources": SOURCES, "organizations": {}}
SOURCE_BY_ID = {s["id"]: s for s in SOURCES}
REASON = "regional_head_presentation_not_new_decision"


class GovernorPresentation20261228(unittest.TestCase):
    def test_exact_archive_rows_and_shared_decision(self):
        for row in ROWS[1:]:
            with self.subTest(title=row["title"]):
                self.assertTrue(n.governor_presentation_only(row["title"], row["summary"]))
                self.assertEqual(n.editorial_decision(row, SOURCE_BY_ID[row["source_id"]], {})[-2:],
                                 ("relevance_rejected", REASON))
        self.assertEqual(n.editorial_decision(ROWS[0], SOURCE_BY_ID["kremlin"], {})[-2], "candidate")
        for rows in (ROWS, list(reversed(ROWS))):
            kept, keys = n.reconcile(deepcopy(rows), CFG)
            self.assertEqual([e["link"] for e in kept], [ROWS[0]["link"]])
            self.assertEqual(set(keys), {n.governor_key(ROWS[0])})
            self.assertEqual(n.reconcile(deepcopy(kept), CFG), (kept, keys))
        # A protocol presentation alone is not a new decision, even when
        # the old appointment has aged out of the archive.
        self.assertEqual(n.reconcile(deepcopy(ROWS[1:]), CFG), ([], {}))

    def test_actual_feed_variants_and_case_frames(self):
        for title in (
            "Руденя представит врио губернатора Мурманской области",
            "Полпред Игорь Руденя представил врио губернатора Мурманской области Машкауцана",
            "В Мурманской области представили врио губернатора Семёна Машкауцана",
            "Нового губернатора Мурманской области официально представили",
            "Врио губернатора Заполярья Машкауцана представили правительству региона",
            "Врио губернатора Мурманской области Машкауцана представят",
            "В Мурманской области представили врио губернатора",
            "Нового врио губернатора представил полпред",
            "Полпред представил правительству региона врио губернатора",
            "Полпред представил Семёна Машкауцана в качестве врио главы региона",
            "Новый губернатор представлен правительству региона",
            "Представлен новый глава региона",
            "Официальное представление нового главы региона",
            "Раскрыто, когда ожидается представление нового главы Мурманской области",
            "Представили нового руководителя Мурманской области",
            "Полпред представил нового губернатора, которого назначил президент",
        ):
            with self.subTest(title=title):
                self.assertEqual(n.headline_scope_rejection(title), REASON)

    def test_all_regions_and_summary_context(self):
        for region in ("Мурманской области", "Ленинградской области", "Псковской области",
                       "Новгородской области", "Вологодской области", "Архангельской области",
                       "Калининградской области", "Республики Коми", "Республики Карелии",
                       "Санкт-Петербурга", "Ненецкого автономного округа"):
            for title in (
                f"Полпред представил нового врио губернатора {region}",
                f"Врио главы {region} представили правительству региона",
                f"Официально представили нового главу {region}",
                f"Нового губернатора {region} официально представили",
            ):
                with self.subTest(title=title):
                    self.assertEqual(n.headline_scope_rejection(title), REASON)
        self.assertEqual(n.headline_scope_rejection(
            "Полпред представил нового врио",
            "Полпред представил нового врио Сегодня полпред представил врио губернатора Коми."),
            REASON)
        self.assertNotEqual(n.headline_scope_rejection(
            "Губернатор представил нового руководителя",
            "Губернатор представил нового директора предприятия."), REASON)

    def test_independent_decisions_and_other_offices_preserved(self):
        for title in (
            "Президент назначил нового губернатора Мурманской области",
            "Президент назначил и представил нового главу региона",
            "Глава региона назначен и представлен правительству",
            "Петров избран губернатором Мурманской области",
            "Петров вступил в должность губернатора Мурманской области и представлен правительству",
            "Новый губернатор принял присягу и представлен правительству",
            "Губернатор представил нового министра Мурманской области",
            "Врио губернатора представил нового главу комитета",
            "В Мурманской области представили нового заместителя губернатора",
            "Нового заместителя губернатора Мурманской области представили",
            "Вице-губернатора Мурманской области представили",
            "Губернатору представили нового директора больницы",
            "Губернатор представил нового главу регионального управления ФСБ",
            "Зампредседателя СК России представил нового руководителя следственного управления Коми",
            "Представили губернатора Мурманской области к награде",
            "Доклад губернатора Мурманской области представили депутатам",
            "Представили программу нового главы региона",
        ):
            with self.subTest(title=title):
                self.assertFalse(n.governor_presentation_only(title))
        new = dict(ROWS[0], title="Иван Петров назначен врио губернатора Мурманской области")
        self.assertFalse(n.publication_match(ROWS[0], new))
        elected = dict(ROWS[0], title="Семён Машкауцан избран губернатором Мурманской области")
        inauguration = dict(ROWS[0], title="Семён Машкауцан вступил в должность губернатора Мурманской области")
        self.assertFalse(n.publication_match(ROWS[0], elected))
        self.assertFalse(n.publication_match(ROWS[0], inauguration))

    def test_live_feed_archive_and_telegram(self):
        with TemporaryDirectory() as td, ExitStack() as st:
            root = Path(td)
            for attr, name in {"SOURCES_FILE": "sources.json", "EVENTS_FILE": "events.json",
                               "SEEN_FILE": "seen.json", "FEEDS_CACHE": "feeds.json",
                               "RUN_SUMMARY": "summary.json", "PAGE_FILE": "news.html",
                               "TRACE_FILE": "trace.json"}.items():
                st.enter_context(patch.object(n, attr, root/name))
            st.enter_context(patch("news_diagnostics.TRACE_FILE", root/"trace.json"))
            n.save_json(n.SOURCES_FILE, CFG)
            n.save_json(n.EVENTS_FILE, [])
            n.save_json(n.SEEN_FILE, {})
            def raw(row):
                return {k: row[k] for k in ("title", "summary", "date", "link")}
            feeds = {"kremlin": [raw(ROWS[0])]}
            st.enter_context(patch.object(n, "fetch_source",
                side_effect=lambda src, cache: (feeds.get(src["id"], []), "ok")))
            st.enter_context(patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "test",
                                                      "TELEGRAM_CHAT_ID": "42"}))
            send = st.enter_context(patch("notify_telegram.send", return_value=True))
            fresh, _ = n.run(date(2026,12,26), verbose=False)
            self.assertEqual([e["link"] for e in fresh], [ROWS[0]["link"]])
            self.assertEqual(n.notify(), 0)
            self.assertEqual(send.call_count, 1)
            feeds.clear()
            for row in ROWS[1:]:
                feeds[row["source_id"]] = [raw(row)]
            for day in (28, 29):
                for entries in feeds.values():
                    for entry in entries:
                        entry["date"] = f"2026-12-{day}"
                fresh, _ = n.run(date(2026,12,day), verbose=False)
                self.assertEqual(fresh, [])
                self.assertEqual(n.load_json(n.RUN_SUMMARY, {})["new"], [])
                self.assertEqual([e["link"] for e in n.load_json(n.EVENTS_FILE, [])], [ROWS[0]["link"]])
                html = n.PAGE_FILE.read_text()
                self.assertIn(ROWS[0]["title"], html)
                for row in ROWS[1:]:
                    self.assertNotIn(row["title"], html)
                self.assertEqual(n.notify(), 0)
                self.assertEqual(send.call_count, 1)
                self.assertEqual(n.load_json(n.RUN_SUMMARY,{})["diagnostics"]["rejection_reasons"][REASON], 2)
            # Defense in depth: a malformed current-policy digest containing
            # a ceremony is blocked even when it belongs to the corrupt archive.
            n.save_json(n.EVENTS_FILE, ROWS)
            n.save_json(n.RUN_SUMMARY, {"new": ROWS[1:],
                        "diagnostics": {"quality_policy": n.QUALITY_POLICY_VERSION}})
            self.assertEqual(n.notify(), 1)
            self.assertEqual(send.call_count, 1)
