"""Isolated regression and adversarial fixtures for the v2.3 shadow pilot."""
import copy
from datetime import date, timedelta, datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import requests
import news_sources_shadow as s

ROOT = Path(__file__).resolve().parents[1]
BASE = s.read_json(ROOT / "news_sources.json")
REGISTRY = s.read_json(ROOT / "news_sources_shadow.json")
DAY = date(2027, 1, 2)
SRC = {"id": "shadow_test", "name": "Проверка", "type": "rss", "url": "https://example.org/feed",
       "region": "Мурманская область", "rank": 1, "role": "expansion"}
GOV = {"type":"appointment","level":"head","org_class":"gov","region":"Мурманская область",
       "title":"Семён Машкауцан назначен временно исполняющим обязанности губернатора Мурманской области",
       "summary":"Президент подписал указ.","link":"http://kremlin.ru/events/president/news/81680",
       "date":"2026-12-26","source":"Президент России","source_id":"kremlin","rank":1,"person":"Семён Машкауцан","orgs":[]}

def item(title="Тестовая публикация", slug="1", day="2027-01-02", link=None):
    return {"title": title, "link":link or f"https://example.org/news/{slug}", "summary":"", "date":day}

def rss(items):
    root=ET.Element("rss"); ch=ET.SubElement(root,"channel")
    for x in items:
        it=ET.SubElement(ch,"item")
        for a,b in [("title","title"),("link","link"),("pubDate","date"),("description","summary")]:
            ET.SubElement(it,a).text=x.get(b,"")
    return ET.tostring(root,encoding="unicode")

def mock_get(body):
    return lambda url:(body,url)

def snap(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}

class TestShadow(unittest.TestCase):
    def test_plan_scope_rotation_and_input_unchanged(self):
        original=copy.deepcopy(BASE)
        candidate,primary,rotation,cursor,total=s.build_plan(BASE,REGISTRY)
        self.assertEqual(BASE,original)
        self.assertEqual(len(candidate),21)
        self.assertEqual(len(primary),12)
        self.assertEqual(len(rotation),8)
        self.assertEqual(total,139)
        self.assertTrue(all(not x.get("enabled",True) for x in rotation))
        r2=s.build_plan(BASE,REGISTRY,{"rotation_cursor":cursor})[2]
        self.assertFalse({x["id"] for x in rotation}&{x["id"] for x in r2})
        # 18 batches cover all 139 disabled sources with wrap-around.
        ids=set(); prev={}
        for _ in range(18):
            _,_,rot,c,_=s.build_plan(BASE,REGISTRY,prev);ids.update(x["id"] for x in rot);prev={"rotation_cursor":c}
        self.assertEqual(len(ids),139)

    def test_plan_collision_and_policy_guard(self):
        for mutation in ("duplicate","policy","existing","primary"):
            cfg=copy.deepcopy(REGISTRY)
            if mutation=="duplicate":cfg["candidate_sources"].append(cfg["candidate_sources"][0])
            if mutation=="policy":cfg["required_editorial_policy"]="old"
            if mutation=="existing":cfg["candidate_sources"][0]["id"]="kremlin"
            if mutation=="primary":cfg["candidate_sources"][0]["primary"]="not_here"
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                s.build_plan(BASE,cfg)

    def test_valid_rss_and_freshness(self):
        cases=[([item()], "healthy"),([item(day="2016-07-27")],"stale"),
               ([item(day="2027-01-03")],"future_only"),([item(day="")],"undated"),
               ([item(),item(slug="2",day="")],"partial"),([],"empty_or_unparseable"),
               ([item(link="https://wrong.example/news/1")],"invalid_items")]
        for items,status in cases:
            with self.subTest(status=status):
                row,valid=s.probe(SRC,DAY,{},mock_get(rss(items)))
                self.assertEqual(row["status"],status)
        row,valid=s.probe(SRC,DAY,{},mock_get(rss([item(),item()])))
        self.assertEqual((row["received"],row["valid_unique"],len(valid)),(2,1,1))

    def test_rss_response_200_not_feed(self):
        for html in ("<html><title>Just a moment...</title></html>", "<html>login</html>", "broken xml"):
            row,items=s.probe(SRC,DAY,{},mock_get(html))
            self.assertEqual(row["status"],"error");self.assertFalse(items)

    def test_http_403_and_timeout(self):
        response=requests.Response();response.status_code=403
        for exc,reason in ((requests.HTTPError(response=response),"HTTP_403"),(requests.ConnectTimeout(),"ConnectTimeout")):
            row,_=s.probe(SRC,DAY,{},Mock(side_effect=exc))
            self.assertEqual(row["error"],reason)

    def test_telegram_identity(self):
        tg=dict(SRC,type="telegram",url="procspb")
        items=[item(link="https://t.me/procspb/12"),item(link="https://t.me/notprocspb/12",slug="2")]
        v,row=s.classify_payload(items,tg,DAY,"telegram")
        self.assertEqual(len(v),1);self.assertEqual(row["status"],"partial")
        self.assertEqual(row["invalid_items"],1)

    def test_alias_flag(self):
        src=dict(SRC,url="https://rknews.ru/feed/",article_hosts=["rk.karelia.ru","rknews.ru"],link_alias_pending=True)
        row,_=s.probe(src,DAY,{},mock_get(rss([item(link="https://rk.karelia.ru/news/1")])))
        self.assertEqual(row["status"],"healthy")
        self.assertTrue(row["link_alias_pending"])

    def test_site_fallback_uses_listing_after_feed_error(self):
        src=dict(SRC,type="site",url="https://example.org/")
        listing='<html><a href="/news/123456">В Петрозаводске сегодня состоялось заседание нового совета директоров</a></html>'
        getter=Mock(side_effect=[requests.ConnectTimeout(),(listing,src["url"])])
        row,items=s.probe(src,DAY,{src["id"]:"https://example.org/rss"},getter)
        self.assertEqual(getter.call_count,2)
        self.assertNotEqual(row["status"],"error")
        self.assertEqual(row["attempts"][0]["outcome"],"ConnectTimeout")

    def test_external_discovery_is_not_followed(self):
        src=dict(SRC,type="site",url="https://example.org/")
        getter=Mock(return_value=('<html><link rel="alternate" type="application/rss+xml" href="https://evil.example/rss"></html>',src["url"]))
        s.probe(src,DAY,{},getter)
        self.assertEqual(getter.call_count,1)

    def test_redirect_policy_and_body_limit(self):
        r=Mock();r.__enter__=Mock(return_value=r);r.__exit__=Mock(return_value=False)
        r.is_redirect=True;r.headers={"Location":"http://127.0.0.1/private"}
        with patch("news_sources_shadow.requests.get",return_value=r) as get:
            with self.assertRaises(ValueError): s.bounded_get("https://example.org/feed")
            self.assertEqual(get.call_count,1)
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
        r.is_redirect=False;r.iter_content.return_value=[b"x"*(s.MAX_BYTES+1)]
        with patch("news_sources_shadow.requests.get",return_value=r):
            with self.assertRaisesRegex(ValueError,"source_body_too_large"):s.bounded_get("https://example.org/feed")

    def test_history_five_unique_runs_resets_on_failure_change_or_alias(self):
        history={"version":s.VERSION,"rotation_cursor":0,"runs":[]}
        row,_=s.probe(SRC,DAY,{},mock_get(rss([item()])))
        at=datetime(2027,1,2,tzinfo=timezone.utc)
        for i in range(5):
            history=s.advance_history(history,[row],(at+timedelta(hours=i)).isoformat(),str(i),0)
        self.assertEqual(row["history"]["healthy_streak"],5)
        self.assertEqual(row["technical_gate"],"five_healthy_observations")
        history=s.advance_history(history,[row],(at+timedelta(hours=5)).isoformat(),"4",0)
        self.assertEqual(len(history["runs"]),5)
        row["link_alias_pending"]=True
        history=s.advance_history(history,[row],(at+timedelta(hours=6)).isoformat(),"6",0)
        self.assertEqual(row["technical_gate"],"link_identity_review")
        row["status"]="error";row["link_alias_pending"]=False
        history=s.advance_history(history,[row],(at+timedelta(hours=7)).isoformat(),"7",0)
        self.assertEqual(row["history"]["healthy_streak"],0)
        row["status"]="healthy";row["fingerprint"]="changed"
        s.advance_history(history,[row],(at+timedelta(hours=8)).isoformat(),"8",0)
        self.assertEqual(row["history"]["healthy_streak"],1)

    def test_history_distinct_urls_not_double_counted(self):
        row,_=s.probe(SRC,DAY,{},mock_get(rss([item()])))
        row["would_be_new_url_hashes"]=["a"*24]
        h={"version":s.VERSION,"rotation_cursor":0,"runs":[]}
        h=s.advance_history(h,[row],"2027-01-02T10:00:00+03:00","1",0)
        self.assertEqual(row["first_observed_candidate_urls"],1)
        h=s.advance_history(h,[row],"2027-01-02T16:00:00+03:00","2",0)
        self.assertEqual(row["first_observed_candidate_urls"],0)
        row["would_be_new_url_hashes"]=["a"*24,"b"*24]
        s.advance_history(h,[row],"2027-01-02T22:00:00+03:00","3",0)
        self.assertEqual(row["first_observed_candidate_urls"],1)

    def test_bad_history_and_missing(self):
        with TemporaryDirectory() as td:
            path=Path(td)/"history.json"
            self.assertEqual(s.load_history(path)[1],"missing")
            path.write_text("{bad")
            self.assertEqual(s.load_history(path)[1],"invalid_reset")
            s.write_json(path,{"version":"other","rotation_cursor":0,"runs":[]})
            self.assertEqual(s.load_history(path)[1],"invalid_reset")
            s.write_json(path,{"version":s.VERSION,"rotation_cursor":0,
                               "runs":[{"run_id":"1","at":"2027-01-02T10:00:00","sources":{}}]})
            self.assertEqual(s.load_history(path)[1],"invalid_reset")

    def test_fallback_simulation_never_claims_route_if_not_healthy(self):
        rows=[{"id":"p","status":"error"},{"id":"a","primary":"p","status":"stale"},{"id":"b","primary":"p","status":"healthy"}]
        self.assertEqual(s.fallback_scenarios(rows)[0]["simulation"],"alternative_healthy")
        rows[2]["status"]="error"
        self.assertEqual(s.fallback_scenarios(rows)[0]["simulation"],"no_healthy_route")
        rows[0]["status"]="healthy"
        self.assertEqual(s.fallback_scenarios(rows)[0]["simulation"],"primary_healthy")

    def test_end_to_end_isolated_replay_and_production_bytes(self):
        with TemporaryDirectory() as td:
            root=Path(td)/"checkout";root.mkdir();(root/"data/news").mkdir(parents=True)
            cfg={"sources":[next(x for x in BASE["sources"] if x["id"]=="kremlin")],"organizations":BASE["organizations"]}
            s.write_json(root/"news_sources.json",cfg)
            s.write_json(root/"news_sources_shadow.json",dict(REGISTRY,candidate_sources=[SRC],rotation_limit=0))
            s.write_json(root/"data/news/events.json",[GOV])
            s.write_json(root/"data/news/seen.json",{k:GOV["date"] for k in s.monitor.event_keys(GOV)})
            s.write_json(root/"data/news/feeds.json",{})
            (root/"news.html").write_text("unchanged")
            (root/"run_summary_news.json").write_text("unchanged")
            (root/"data/news/last_run_trace.json").write_text("unchanged")
            before=snap(root)
            entries=[item(GOV["title"],"1",day="2026-12-30"),
                     item("Великий Новгород ограничил запуск новогодней пиротехники пятью площадками","2"),
                     item("Александр Беглов и Александр Бельский запустили новый завод в ОЭЗ Петербурга – за год здесь открыто 11 производств","3"),
                     item("Иван Петров назначен председателем комитета по спорту Мурманской области","4",day="2016-01-01")]
            with patch("news_date_audit.fetch_article_page",side_effect=AssertionError("unexpected network")):
                r=s.execute(root,Path(td)/"output",getter=mock_get(rss(entries)),today=DAY,run_id="test-1")
            self.assertEqual(before,snap(root))
            self.assertFalse(r["publication_performed"]);self.assertFalse(r["activation_performed"])
            row=r["sources"][0]
            self.assertEqual(row["editorial"].get("duplicate"),1)
            self.assertEqual(row["editorial"].get("old"),1)
            self.assertTrue(row["editorial"].get("relevance_rejected"))
            # Real pipeline accepts the significant project exactly once.
            self.assertEqual(len(r["would_be_new"]),1)
            self.assertIn("завод",r["would_be_new"][0]["title"])
            self.assertEqual(set(p.name for p in (Path(td)/"output").iterdir()),s.SAFE_OUTPUTS)
            with self.assertRaises(ValueError):
                s.execute(root,root/"data"/"out",today=DAY)

    def test_failure_does_not_touch_checkout(self):
        with TemporaryDirectory() as td:
            root=Path(td)/"checkout";root.mkdir();(root/"data/news").mkdir(parents=True)
            s.write_json(root/"news_sources.json",{"sources":[],"organizations":BASE["organizations"]})
            s.write_json(root/"news_sources_shadow.json",dict(REGISTRY,candidate_sources=[SRC],rotation_limit=0))
            for name,value in [("events.json",[]),("seen.json",{}),("feeds.json",{})]:
                s.write_json(root/"data/news"/name,value)
            before=snap(root)
            with patch.object(s.monitor,"run",side_effect=RuntimeError("test")):
                with self.assertRaises(RuntimeError):s.execute(root,Path(td)/"out",getter=mock_get(rss([])),today=DAY)
            self.assertEqual(snap(root),before)
