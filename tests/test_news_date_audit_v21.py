"""Original v2.1 shadow contract; explicit non-enforcing mode in v2.2."""
import json
import unittest
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import news_date_audit as a
import news_monitor as n

DAY = date(2026, 12, 30)
MUR = "Мурманская область"
SITE = {"id": "bport", "name": "Б-порт", "type": "site", "region": MUR,
        "rank": 3, "url": "https://b-port.com/news"}
OFFICIAL = {"type": "appointment", "level": "head", "org_class": "gov", "region": MUR,
            "title": "Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области",
            "summary": "Президент подписал Указ «Об исполняющем обязанности Губернатора Мурманской области».",
            "link": "http://kremlin.ru/events/president/news/81680", "date": "2026-12-26",
            "source": "Президент России", "source_id": "kremlin", "rank": 1,
            "person": "Семён Машкауцан", "orgs": []}
TITLE = "В Мурманскую область назначили самого молодого главу региона в России"
URL = "https://b-port.com/news/371409"


def page(url=URL, title=TITLE, day="2026-12-26T14:08:00+03:00", extra=""):
    return (f'<html><head><link rel="canonical" href="{url}">'
            f'<meta property="article:published_time" content="{day}">'
            f'{extra}</head><body><h1>{title}</h1></body></html>')


def observe(audit, src, url, title, *, state="new", day="", hints=(), kind=None):
    i = len(audit.inputs)
    raw = {"title": title, "link": url, "date": day, "summary": "", "_date_hints": hints}
    if kind:
        raw["_date_kind"] = kind
    audit.observe(i, raw, raw, src, "html 1" if src["type"] == "site" else "rss 1",
                  n.parse_date(day), None)
    return {"source": src["id"], "title": title, "url": url, "status": state}


class DateAuditV21(unittest.TestCase):
    def test_date_parsing_and_year_boundary(self):
        cases = (
            ("2026-12-26T14:08:00+03:00", DAY, date(2026,12,26), "explicit"),
            ("Wed, 30 Dec 2026 01:20:00 +0300", DAY, DAY, "explicit"),
            ("23:56, 29.12.2026", DAY, date(2026,12,29), "explicit"),
            ("28.12.26 19:04", DAY, date(2026,12,28), "inferred"),
            ("27 декабря 2026 года", DAY, date(2026,12,27), "explicit"),
            ("30 декабря 2026 13:29", DAY, DAY, "explicit"),
            ("14:08 – 26 декабря", DAY, date(2026,12,26), "inferred"),
            ("31 декабря, 12:00", date(2027,1,1), date(2026,12,31), "inferred"),
            ("Вчера в 13:20", date(2027,1,1), date(2026,12,31), "inferred"),
            ("4 января 2027 15:15", DAY, date(2027,1,4), "explicit"),
            ("29 февраля 2024", DAY, date(2024,2,29), "explicit"),
        )
        for text, ref, d, kind in cases:
            with self.subTest(text=text):
                self.assertEqual(a.parse_stamp(text, ref), (d,kind))
        for text in ("13:10", "29.02.2026", "2026-99-99", "Заседание состоится 30 декабря",
                     "30 декабря в 13:80", "13:30 – 30 декабря 09:10", "2026-12-26текст"):
            self.assertEqual(a.parse_stamp(text, DAY), (None,""),text)

    def test_listing_scope_and_no_neighbor_date_leak(self):
        title2 = "В Мурманске начал работу новый руководитель крупного предприятия"
        title3 = "Глава администрации сообщил о новой выставке для детей"
        html = f'''<section><h3 class="date">25 декабря 2026</h3>
        <div class="card"><time datetime="2026-12-26T14:08:00+03:00" pubdate></time>
        <a href="/news/371409"><h2>{TITLE}</h2></a></div>
        <div class="card"><a href="/news/2"><h2>{title2}</h2></a>
        <span class="date">30.12.2026</span></div>
        <div class="card"><a href="/news/3"><h2>{title3}</h2></a></div>
        </section>'''
        items=n.parse_html_news(html,SITE["url"])
        by={r["title"]:r for r in items}
        self.assertEqual(by[TITLE]["date"],"")
        self.assertEqual(by[TITLE]["summary"],"")
        self.assertEqual(a._evidence(by[TITLE]["_date_hints"],DAY)[:2],("confirmed","2026-12-26"))
        self.assertEqual(a._evidence(by[title2]["_date_hints"],DAY)[:2],("inferred","2026-12-30"))
        self.assertNotIn("_date_hints",by[title3])
        # A second link even if rejected by legacy parser prevents sharing a date.
        items=n.parse_html_news(f'<div><a href="/news/3">{title3}</a><a href="/news/x">Меню</a>'
                               '<span class="date">26.12.2026</span></div>',SITE["url"])
        self.assertNotIn("_date_hints",items[0])

    def test_verified_source_specific_listing_markers(self):
        cases=[
            ("https://lenobl.ru/ru/dlya-smi/news/",'<div class="meta">27 декабря 2026</div>'),
            ("https://53news.ru/novosti",'<span class="post-inline__info"><span>12:15</span><span>27.12.2026</span></span>'),
        ]
        for base, markup in cases:
            items=n.parse_html_news(f'<a href="/article/1"><h2>{TITLE}</h2>{markup}</a>',base)
            self.assertEqual(a._evidence(items[0]["_date_hints"],DAY)[:2],("inferred","2026-12-27"))

    def test_article_main_identity_and_conflicting_metadata(self):
        ld = {"@graph":[{"@type":"NewsArticle","mainEntityOfPage":{"@id":URL},
                         "datePublished":"2026-12-26","headline":TITLE},
                        {"@type":"NewsArticle","url":"https://b-port.com/news/other",
                         "datePublished":"2026-12-30"},
                        {"@type":"NewsArticle","datePublished":"2026-12-24"}]}
        extra=f'<script type="application/ld+json">{json.dumps(ld)}</script><meta property="article:modified_time" content="2026-12-30">'
        hints,status=a.article_hints(page(extra=extra),URL,TITLE)
        self.assertEqual(status,"ok")
        self.assertEqual(a._evidence(hints,DAY)[:2],("confirmed","2026-12-26"))
        hints,status=a.article_hints(page(day="2026-12-29",extra=extra),URL,TITLE)
        self.assertEqual(a._evidence(hints,DAY)[:2],("conflict",None))
        self.assertEqual(a.article_hints(page(url="https://b-port.com/news/other"),URL,TITLE)[1],"article_identity_mismatch")
        self.assertEqual(a.article_hints('<meta property="article:published_time" content="2026-12-30"><h1>Главная</h1>',URL,TITLE)[1],"article_identity_unverified")
        self.assertEqual(a.article_hints('<meta property="article:modified_time" content="2026-12-30"><h1>'+TITLE+'</h1>',URL,TITLE),([],"no_publication_metadata"))

    def test_verified_site_article_header(self):
        s='<div class="article__wrap-title"><h1>'+TITLE+'</h1><div class="article__bottom"><div class="article__title-bottom"><span>Сегодня 11:21</span><a href="/rubric">Новости</a></div></div></div>'
        h,z=a.article_hints(s,"https://stolicaonego.ru/news/123/",TITLE)
        self.assertEqual(a._evidence(h,DAY)[:2],("inferred","2026-12-30"))
        s='<div><h1>'+TITLE+'</h1><article><div class="time time__article">27 декабря 2026 года</div></article></div>'
        h,z=a.article_hints(s,"https://lenobl.ru/ru/dlya-smi/news/123/",TITLE)
        self.assertEqual(a._evidence(h,DAY)[:2],("inferred","2026-12-27"))
        s='<div><time class="news-full--element-date">30 декабря 2026 13:29</time><h2 class="news-full--element-title">'+TITLE+'</h2></div>'
        h,z=a.article_hints(s,"https://spbdnevnik.ru/news/123",TITLE)
        self.assertEqual(a._evidence(h,DAY)[:2],("inferred","2026-12-30"))

    def test_rss_pubdate_atom_updated_and_future(self):
        atom='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>'+TITLE+'</title><link href="'+URL+'"/><updated>2026-12-30T10:00:00Z</updated></entry></feed>'
        it=n.parse_feed(atom)[0];self.assertEqual(it["_date_kind"],"atom_updated")
        rss='<rss><channel><item><title>'+TITLE+'</title><link>'+URL+'</link><pubDate>Sat, 26 Dec 2026 14:08:00 +0300</pubDate></item></channel></rss>'
        self.assertEqual(n.parse_feed(rss)[0]["_date_kind"],"rss_pubdate")
        self.assertEqual(a._evidence([("atom_updated","2026-12-30","updated_only")],DAY)[:2],("updated_only",None))
        self.assertEqual(a._evidence([("article_meta_published","2027-01-01","confirmed")],DAY)[:2],("future",None))
        self.assertEqual(a._evidence([("article_meta_published","2026-12-29","confirmed"),
                                      ("atom_updated","2027-01-01","updated_only")],DAY)[:2],("confirmed","2026-12-29"))

    def test_detail_request_limits_prioritization_and_failure(self):
        fetch=Mock(side_effect=lambda url,base,deadline: page(url=url,title=TITLE))
        audit=a.DateAudit(DAY,4,fetch=fetch)
        records=[]
        for sid in range(6):
            src=dict(SITE,id=str(sid),url=f"https://s{sid}.example.org/news")
            audit.source(src,"html 3")
            for i in range(3):
                records.append(observe(audit,src,f"https://s{sid}.example.org/news/{i}",TITLE,
                                       state="duplicate" if i!=2 else "new"))
        # Rejected article never fetched; per-host allowlist blocks an outside URL.
        src=dict(SITE,id="out");audit.source(src,"html 2")
        records.append(observe(audit,src,"http://127.0.0.1/news/3",TITLE))
        records.append(observe(audit,src,URL,TITLE,state="relevance_rejected"))
        r=audit.finalize(records)
        self.assertEqual(r["detail_attempts"],a.MAX_DETAIL_REQUESTS)
        calls=[c.args[0] for c in fetch.call_args_list]
        self.assertTrue(all(x.endswith("/2") for x in calls[:6]))
        self.assertLessEqual(max(Counter(x.split("/")[2] for x in calls).values()),a.MAX_PER_SOURCE)
        self.assertEqual(records[-2]["date_audit"]["detail"],"outside_source")
        self.assertEqual(records[-1]["date_audit"]["detail"],"not_needed")
        self.assertEqual(r["items"],len(records))
        self.assertEqual(sum(r["states"].values()),len(records))
        fail=a.DateAudit(DAY,4,fetch=Mock(side_effect=TimeoutError()))
        fail.source(SITE,"html 1"); rr=[observe(fail,SITE,URL,TITLE)]
        summary=fail.finalize(rr)
        self.assertEqual(summary["detail_outcomes"],{"fetch_failed_TimeoutError":1})
        self.assertEqual(rr[0]["date_audit"]["state"],"missing")

    def test_detail_does_not_fetch_cross_site_or_follow_other_article(self):
        self.assertFalse(a._allowed_detail("https://evil.test/news/1",SITE["url"]))
        self.assertFalse(a._allowed_detail("https://b-port.com:8443/news/1",SITE["url"]))
        self.assertFalse(a._allowed_detail("https://user:pw@b-port.com/news/1",SITE["url"]))
        self.assertFalse(a._allowed_detail("http://127.0.0.1/news/1","http://127.0.0.1/"))
        import time
        response=Mock()
        response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        response.is_redirect=True;response.headers={"Location":"http://127.0.0.1/secret"}
        with patch("requests.get",return_value=response) as get:
            with self.assertRaises(ValueError):a.fetch_article_page(URL,SITE["url"],time.monotonic()+10)
            self.assertEqual(get.call_count,1)
            self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_actual_pipeline_shadow_only_and_repeat_warning(self):
        config={"sources":[SITE,{"id":"kremlin","name":"Президент России","type":"rss","region":None,"rank":1}],"organizations":{}}
        new_title="Иван Петров избран губернатором Мурманской области"
        new_url="https://b-port.com/news/999999"
        # An old anonymous reprint outside the existing 3-day window, and
        # another named decision whose date is also not known to v2.0.7.
        feeds={"bport":[{"title":TITLE,"link":URL,"summary":"","date":""},
                        {"title":new_title,"link":new_url,"summary":"","date":""}],
               "kremlin":[]}
        def run_case(fetch, fail_audit=False):
            with TemporaryDirectory() as td, ExitStack() as st:
                root=Path(td)
                for attr, filename in {"SOURCES_FILE":"sources.json","EVENTS_FILE":"events.json","SEEN_FILE":"seen.json",
                    "FEEDS_CACHE":"feeds.json","RUN_SUMMARY":"summary.json","PAGE_FILE":"news.html","TRACE_FILE":"trace.json"}.items():
                    st.enter_context(patch.object(n,attr,root/filename))
                st.enter_context(patch("news_diagnostics.TRACE_FILE",root/"trace.json"))
                st.enter_context(patch.object(n,"fetch_source",side_effect=lambda src,cache:(deepcopy(feeds[src["id"]]),"html 2" if src["id"]=="bport" else "rss 0")))
                if fail_audit:
                    st.enter_context(patch.object(a.DateAudit,"finalize",side_effect=RuntimeError("audit failure")))
                n.save_json(n.SOURCES_FILE,config); n.save_json(n.EVENTS_FILE,[OFFICIAL])
                fresh,_=n.run(DAY,verbose=False,date_audit_fetch=fetch,enforce_dates=False)
                return fresh,n.load_json(n.EVENTS_FILE,[]),n.load_json(n.SEEN_FILE,{}),n.load_json(n.RUN_SUMMARY,{}),n.load_json(n.TRACE_FILE,{})
        disabled=run_case(None)
        shadow=run_case(lambda url,base,deadline:page(url=url,title=TITLE if url==URL else new_title,
                                                    day="2026-12-26" if url==URL else "2026-12-20"))
        failed=run_case(None,True)
        self.assertEqual(disabled[:3],shadow[:3]);self.assertEqual(disabled[:3],failed[:3])
        self.assertEqual(disabled[3]["new"],shadow[3]["new"])
        self.assertEqual(len(shadow[0]),2)
        self.assertEqual({e["date"] for e in shadow[0]},{DAY.isoformat()})
        records={r["url"]:r for r in shadow[4]["records"]}
        self.assertTrue(records[URL]["date_audit"]["possible_repeat_with_corrected_date"])
        self.assertTrue(records[new_url]["date_audit"]["older_than_freshness_window"])
        self.assertEqual(shadow[3]["diagnostics"]["date_audit"]["possible_repeat_new"],1)
        self.assertEqual(shadow[3]["diagnostics"]["date_audit"]["old_new"],1)
        self.assertEqual(failed[3]["diagnostics"]["date_audit"]["status"],"degraded")
        # Audit fields do not leak into event storage or notification payload.
        self.assertTrue(all("date_audit" not in e for e in shadow[1]))
        self.assertEqual(shadow[3]["diagnostics"]["quality_policy"],n.QUALITY_POLICY_VERSION)
        self.assertEqual(shadow[3]["diagnostics"]["date_audit"]["mode"],"shadow")

    def test_encoding_and_budget(self):
        text='<meta http-equiv="Content-Type" content="text/html; charset=windows-1251">Новости'
        self.assertEqual(a.decode_html(text.encode("cp1251")),text)
        self.assertEqual(a.decode_html(b"abc","nonsense"),"abc")
        import time
        with patch("requests.get") as get:
            with self.assertRaises(TimeoutError):a.fetch_article_page(URL,SITE["url"],time.monotonic()-1)
            get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
