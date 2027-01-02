"""Regression contract for v2.2: real defects + counterexamples + pipeline."""
import json
import unittest
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import news_monitor as n
import news_date_audit as a

DAY = date(2027, 1, 1)
MUR = "Мурманская область"
SITE = {"id": "bport", "name": "Б-порт", "type": "site", "region": MUR,
        "rank": 3, "url": "https://b-port.com/news"}
OFFICIAL = {"type": "appointment", "level": "head", "org_class": "gov", "region": MUR,
            "title": "Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области",
            "summary": "Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».",
            "link": "http://kremlin.ru/events/president/news/81680", "date": "2026-12-26",
            "source": "Президент России", "source_id": "kremlin", "rank": 1,
            "person": "Семён Машкауцан", "orgs": []}
REPRINT = "В Мурманскую область назначили самого молодого главу региона в России"
GREET = "Новый глава Мурманской области поздравил северян с наступающим [видео]"
SNOW = "«Я волшебная на всю голову»: жительница Северодвинска в третий раз стала лучшей Снегурочкой России"
ROUNDUP = "Новые поезда и новый министр: главное за день в Карелии"
TOTAL = "#РаботаНаРезультат: в 2026 году в Ленобласти введены в эксплуатацию 22 модульные очистные станции."
FACTORY = "Александр Беглов и Александр Бельский запустили новый завод в ОЭЗ Петербурга – за год здесь открыто 11 производств"
SAVINGS = "Петербург вошёл в тройку лидеров по взносам в программу долгосрочных сбережений"
TAX = "ВТБ, ЛСР и «Агроторг» возглавили рейтинг крупнейших налогоплательщиков Петербурга"
BASE = Path(__file__).resolve().parents[1]
CFG = json.loads((BASE / "news_sources.json").read_text())
SRC = {v["id"]: v for v in CFG["sources"]}
ORGS = CFG["organizations"]


def item(title, slug, *, summary="", day="", kind=None, hints=()):
    it = dict(title=title, link=f"https://b-port.com/news/{slug}", summary=summary, date=day,
              _date_hints=list(hints))
    if kind:
        it["_date_kind"] = kind
    return it


def page(it, day, *, extra="", canonical=None):
    return (f'<html><head><link rel="canonical" href="{canonical or it["link"]}">'
            f'<meta property="article:published_time" content="{day}">{extra}'
            f'</head><body><h1>{it["title"]}</h1></body></html>')


def run_fixture(feeds, archive=(), fetch=None, enforce=True, statuses=None):
    sources = [dict(SITE), {"id": "kremlin", "name": "Президент России", "type": "rss",
                           "url": "http://kremlin.ru/acts/news", "region": None, "rank": 1}]
    with TemporaryDirectory() as td, ExitStack() as st:
        root = Path(td)
        for attr, filename in {"SOURCES_FILE":"sources.json", "EVENTS_FILE":"events.json",
                               "SEEN_FILE":"seen.json", "FEEDS_CACHE":"feeds.json",
                               "RUN_SUMMARY":"summary.json", "PAGE_FILE":"news.html",
                               "TRACE_FILE":"trace.json"}.items():
            st.enter_context(patch.object(n, attr, root / filename))
        st.enter_context(patch("news_diagnostics.TRACE_FILE", root / "trace.json"))
        st.enter_context(patch.object(n, "fetch_source", side_effect=lambda src, cache: (
            deepcopy(feeds.get(src["id"], [])), (statuses or {}).get(src["id"],
            "html 1" if src["id"] == "bport" else "rss 0"))))
        n.save_json(n.SOURCES_FILE, {"sources":sources, "organizations":{}})
        n.save_json(n.EVENTS_FILE, deepcopy(archive))
        seen = {}
        for e in archive:
            seen.update({k: e["date"] for k in n.event_keys(e)})
        n.save_json(n.SEEN_FILE, seen)
        fresh, _ = n.run(DAY, verbose=False, date_audit_fetch=fetch, enforce_dates=enforce)
        return (fresh, n.load_json(n.EVENTS_FILE, []), n.load_json(n.SEEN_FILE, {}),
                n.load_json(n.RUN_SUMMARY, {}), n.load_json(n.TRACE_FILE, {}))


class EditorialV22(unittest.TestCase):
    def decide(self, title, sid, summary=""):
        src = SRC[sid]
        is_tg = src["type"] == "telegram"
        title, summary = n.normalized_card_text(title, summary, sid, is_tg)
        return n.editorial_decision({"title":title, "summary":summary,
            "link":"https://example.org/news/2"}, src, ORGS)

    def test_actual_rejections(self):
        cases = [
            (GREET, "severpost", "Временно исполняющий обязанности губернатора Мурманской области Семён Машкауцан поздравил жителей региона с Новым годом."),
            (SNOW, "29ru", "Дарья Анохина играет в театре, растит двоих детей."),
            (ROUNDUP, "gnews_kar", ""),
            (TOTAL, "lo_tg", TOTAL + " За год завершены работы на разных объектах."),
            (SAVINGS, "dp", "Петербург занял третье место по объёму взносов за девять месяцев."),
            (TAX, "gnews_spb", ""),
        ]
        for title, sid, summary in cases:
            with self.subTest(title=title):
                self.assertNotEqual(self.decide(title, sid, summary)[2], "candidate")

    def test_greetings_with_background_decision_and_real_decisions(self):
        for title in [
            "Новый руководитель министерства Карелии поздравил коллектив с праздником",
            "Глава Мурманской области, которого назначили на прошлой неделе, выступил с обращением",
            "Новый директор завода в Санкт-Петербурге рассказал о планах",
            "Новый глава Мурманской области поздравил жителей",
            "Новый глава Мурманской области рассказал, что неделю назад был назначен губернатором",
        ]:
            with self.subTest(title=title):
                self.assertTrue(n.officeholder_activity_only(title))
        for title in [
            "Иван Петров назначен губернатором Мурманской области и поздравил жителей",
            "Глава Мурманской области выступил и назначил нового министра",
            "В Мурманской области новый глава",
            "Директор завода вступил в должность",
            "Глава Карелии сообщил, что министром назначен Иван Петров",
            "Губернатор Мурманской области заявил, что Иван Петров назначен министром",
        ]:
            with self.subTest(title=title):
                self.assertFalse(n.officeholder_activity_only(title))
        self.assertEqual(self.decide("Новый глава Мурманской области открыл новый завод", "severpost")[0]["type"], "launch")
        self.assertEqual(self.decide("Глава Карелии сообщил, что министром назначен Иван Петров", "gnews_kar")[0]["type"], "appointment")

    def test_important_honors_kept(self):
        self.assertFalse(n.leisure_contest_only("Актрисе из Северодвинска присвоено звание заслуженной артистки России"))
        self.assertFalse(n.leisure_contest_only("Артистка из Северодвинска удостоена премии Минкультуры за роль Снегурочки"))
        self.assertFalse(n.leisure_contest_only("Жительница Выборга выиграла всероссийский конкурс педагогов-библиотекарей"))
        self.assertTrue(n.leisure_contest_only("Сыктывкарка стала лучшей Снегурочкой страны"))
        self.assertTrue(n.leisure_contest_only("Петербуржец победил в конкурсе Дедов Морозов"))

    def test_roundup_suffix_variations_and_no_article_body_veto(self):
        for title in [ROUNDUP, "Новые назначения — главное за неделю в Мурманской области",
                      "Новые поезда: главное за день в Карелии 30 декабря",
                      "Новые поезда и новый министр: главное за день 30 декабря в Карелии"]:
            self.assertTrue(n.multi_story_roundup(title),title)
        self.assertFalse(n.multi_story_roundup("В Карелии назначили министра",
                         "В конце статьи читайте также: главное за день в Карелии"))
        self.assertFalse(n.multi_story_roundup("В Карелии назначили министра за день до сессии"))

    def test_retrospective_and_real_project_milestones(self):
        self.assertTrue(n.retrospective_launch_total(n.strip_service_hashtags(TOTAL)))
        self.assertTrue(n.retrospective_launch_total("За 2026 год в Пскове открыли 15 объектов"))
        self.assertFalse(n.retrospective_launch_total(FACTORY))
        self.assertFalse(n.retrospective_launch_total("В 2026 году открыли месторождение «Гора Южная»"))
        self.assertFalse(n.retrospective_launch_total("В Ленобласти завершили программу модернизации: за год открыли 22 станции"))
        self.assertFalse(n.retrospective_launch_total("Сегодня открыли две станции в рамках проекта"))
        self.assertEqual(self.decide(FACTORY, "spb_smolny_tg")[2], "candidate")

    def test_statistical_ranking_vs_formal_recognition(self):
        self.assertTrue(n.observational_economic_status(SAVINGS))
        self.assertTrue(n.observational_economic_status(TAX))
        self.assertFalse(n.observational_economic_status("Вологодская область стала первой в России по качеству управления нацпроектами"))
        self.assertFalse(n.observational_economic_status("Мурманск вошел в десятку призеров премии за качество жизни"))
        self.assertFalse(n.observational_economic_status("Газпром трансгаз Ухта стал победителем конкурса корпоративных практик"))
        self.assertFalse(n.observational_economic_status("Завод получил официальный статус резидента ОЭЗ"))

    def test_hashtag_cleanup_preserves_semantic_subject_and_idempotence(self):
        self.assertEqual(n.strip_service_hashtags(TOTAL), "В 2026 году в Ленобласти введены в эксплуатацию 22 модульные очистные станции.")
        self.assertEqual(n.strip_service_hashtags("#Новости #РаботаНаРезультат: запущен новый завод #Итоги"), "Запущен новый завод")
        self.assertEqual(n.strip_service_hashtags("#Севмаш запустил производство #Архангельская_область"),
                         "Севмаш запустил производство Архангельская область")
        self.assertEqual(n.strip_service_hashtags("Премия #Таврида.АРТ"), "Премия Таврида.АРТ")
        for text in (TOTAL, "#Севмаш запустил производство", "Новый завод открыт"):
            x=n.strip_service_hashtags(text)
            self.assertEqual(n.strip_service_hashtags(x),x)

    def test_digest_defense_for_current_policy(self):
        with TemporaryDirectory() as td, ExitStack() as st:
            root = Path(td)
            for attr, fn in [("EVENTS_FILE","events.json"), ("RUN_SUMMARY","summary.json")]:
                st.enter_context(patch.object(n,attr,root/fn))
            st.enter_context(patch.dict("os.environ",{"TELEGRAM_BOT_TOKEN":"mock","TELEGRAM_CHAT_ID":"123"}))
            # These returns happen before any Telegram network request.
            for title, kind in [(GREET,"appointment"), (SNOW,"status"), (ROUNDUP,"appointment"),
                                (TOTAL,"launch"), (SAVINGS,"status"), (TAX,"status")]:
                row=dict(OFFICIAL,title=title,type=kind)
                n.save_json(n.EVENTS_FILE,[row]); n.save_json(n.RUN_SUMMARY,{"new":[row],
                                "diagnostics":{"quality_policy":n.QUALITY_POLICY_VERSION}})
                with self.subTest(title=title), patch("notify_telegram.requests.post") as post:
                    self.assertEqual(n.notify(),1)
                    post.assert_not_called()


class DateIntegrityV22(unittest.TestCase):
    def test_confirmed_listing_date_before_freshness(self):
        old=item("Иван Петров избран губернатором Мурманской области", "11",
                 hints=[("listing_published","2026-12-25","confirmed")])
        fresh=item("Алексей Иванов избран губернатором Мурманской области", "12",
                   hints=[("listing_published","2026-12-30","confirmed")])
        res=run_fixture({"bport":[old,fresh]})
        self.assertEqual([(x["link"],x["date"]) for x in res[0]],[(fresh["link"],"2026-12-30")])
        by={x["url"]:x for x in res[4]["records"]}
        self.assertEqual(by[old["link"]]["status"],"old")
        self.assertEqual(by[fresh["link"]]["date_audit"]["date_action"],"confirmed_date_applied")

    def test_article_preflight_stale_candidate_and_duplicate(self):
        duplicate=item(REPRINT,"371409")
        stale=item("Иван Петров избран губернатором Мурманской области","99")
        fetch=Mock(side_effect=lambda url,src,deadline: page(duplicate if url==duplicate["link"] else stale,
                       "2026-12-26" if url==duplicate["link"] else "2026-12-20"))
        # 26 December is outside freshness at 1 Jan, so both old. Check no
        # false new notification, no new fingerprint, existing event unchanged.
        result=run_fixture({"bport":[duplicate,stale]},[OFFICIAL],fetch=fetch)
        self.assertEqual(result[0],[])
        self.assertEqual(len(result[1]),1)
        self.assertEqual(result[1][0]["link"],OFFICIAL["link"])
        self.assertEqual(result[3]["diagnostics"]["date_stale_candidates"],2)
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(result[3]["diagnostics"]["date_audit"]["detail_attempts"],2)
        self.assertEqual({x["status"] for x in result[4]["records"]},{"old"})
        self.assertEqual(set(result[2]),set(n.event_keys(result[1][0])))

    def test_confirmed_detail_date_changes_duplicate_window_not_new_notification(self):
        # Another legitimate decision on 29 Dec; anonymous reprint appears
        # 1 Jan but article metadata states 29 Dec. Same decision, no resend.
        archived=dict(OFFICIAL,date="2026-12-29")
        duplicate=item(REPRINT,"371409")
        fetch=Mock(return_value=page(duplicate,"2026-12-29"))
        res=run_fixture({"bport":[duplicate]},[archived],fetch=fetch)
        self.assertEqual(res[0],[])
        self.assertEqual(len(res[1]),1)
        self.assertEqual(res[4]["records"][0]["status"],"duplicate")
        self.assertEqual(res[4]["records"][0]["date_audit"]["effective_date"],"2026-12-29")

    def test_corrected_fresh_detail_roundtrip_no_duplicate_notification(self):
        sample=item("Иван Петров избран губернатором Мурманской области","135")
        fetch=Mock(return_value=page(sample,"2026-12-29"))
        first=run_fixture({"bport":[sample]},fetch=fetch)
        self.assertEqual([(r["date"],r["link"]) for r in first[0]],[("2026-12-29",sample["link"])])
        self.assertEqual(first[0],first[3]["new"])
        again=run_fixture({"bport":[sample]},first[1],fetch=fetch)
        self.assertEqual(again[0],[])
        self.assertEqual(again[1],first[1])
        self.assertEqual(again[4]["records"][0]["status"],"duplicate")

    def test_unconfirmed_and_conflict_do_not_rewrite(self):
        for hints in [
            [("listing_date_marker","2026-12-20","inferred")],
            [("article_url_date","2026-12-20","inferred")],
            [("listing_published","2026-12-20","confirmed"),("listing_date_marker","2026-12-30","inferred")],
            [],
        ]:
            sample=item("Иван Петров избран губернатором Мурманской области","45",hints=hints)
            res=run_fixture({"bport":[sample]})
            self.assertEqual([x["date"] for x in res[0]],[DAY.isoformat()])
            self.assertEqual(res[4]["records"][0]["date_audit"]["date_action"],"legacy")

    def test_detail_identity_mismatch_and_failure_fail_open(self):
        sample=item("Иван Петров избран губернатором Мурманской области","45")
        for fetch in [Mock(return_value=page(sample,"2026-12-20",canonical="https://b-port.com/news/other")),
                      Mock(side_effect=TimeoutError)]:
            result=run_fixture({"bport":[sample]},fetch=fetch)
            self.assertEqual(len(result[0]),1)
            self.assertEqual(result[0][0]["date"],DAY.isoformat())
            self.assertEqual(result[4]["records"][0]["date_audit"]["state"],"missing")

    def test_future_explicit_deferred_but_generic_calendar_is_not(self):
        future=item("Иван Петров избран губернатором Мурманской области","50",
                    hints=[("listing_published","2027-01-02","confirmed")])
        weak=item("Алексей Иванов избран губернатором Мурманской области","51",
                  hints=[("listing_date_marker","2027-01-02","inferred")])
        result=run_fixture({"bport":[future,weak]})
        self.assertEqual([e["link"] for e in result[0]],[weak["link"]])
        self.assertEqual(result[3]["diagnostics"]["date_deferred"],1)
        self.assertEqual(result[4]["records"][0]["reason"],"confirmed_future_publication_date")

    def test_bad_rss_date_no_crash_and_updated_or_aggregator_not_confirmed(self):
        self.assertIsNone(n.parse_date("2026-99-99"))
        for kind, status in [("atom_updated","rss 1"),("rss_pubdate","rosbalt via Google News 1")]:
            sample=item("Иван Петров избран губернатором Мурманской области","60",
                        day="2026-12-30",kind=kind)
            res=run_fixture({"bport":[sample]},statuses={"bport":status})
            self.assertEqual(len(res[0]),1)
            self.assertEqual(res[0][0]["date"],"2026-12-30")
            self.assertIn(res[4]["records"][0]["date_audit"]["state"],("updated_only","inferred"))

    def test_detail_budget_shared_with_final_report(self):
        # Use independent source ids here; all inputs share one source, so
        # at most two requests including final report.
        items=[item("Иван Петров избран губернатором Мурманской области",str(i)) for i in range(8)]
        lookup={it["link"]:it for it in items}
        fetch=Mock(side_effect=lambda url,src,deadline: page(lookup[url],"2026-12-30"))
        r=run_fixture({"bport":items},fetch=fetch)
        self.assertEqual(fetch.call_count,a.MAX_PER_SOURCE)
        self.assertEqual(r[3]["diagnostics"]["date_audit"]["items"],len(items))
        self.assertEqual(r[3]["diagnostics"]["date_audit"]["detail_attempts"],fetch.call_count)
        self.assertEqual(r[3]["diagnostics"]["date_audit"]["mode"],"conservative")


if __name__ == "__main__":
    unittest.main()
