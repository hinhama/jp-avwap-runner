import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from multi_screen_daily import collect, keyed, publication_ready

DAY = "2026-12-08"
class MultiScreenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sources = {k: dict(valid=k != "dividend", asof=DAY if k != "dividend" else "2026-12-04", universe=3)
                        for k in ("technical", "financial", "dividend", "analyst")}
        self.manifest = dict(sources=self.sources, research_regime="C", methods={
            "EP": {}, "2W": {"data_status":"FULL_RESEARCH_INPUT"},
            "Kabu-oji": {"data_status":"FULL_RESEARCH_INPUT"}})
        self.put("technical_diagnostics/index.json", dict(parts=["part-000.json"], universe=3, usable=3, watch_count=2))
        p = dict(side="long", pattern="double_bottom", assessment=dict(research_stage="P4_RESEARCH",levels=dict(rr_at_least_2=True,rr_proxy=3)))
        self.put("technical_diagnostics/part-000.json", [
            dict(code="1234",name="test",status="ok",close=1000,
                 fujiko_inputs=dict(research_watch=True), patterns=[p,p],
                 kabuoji_research=dict(research_overlap=True),
                 avwap=dict(grade_diagnostics=dict(research_grade="A+"))),
            dict(code="5678",status="ok",completed_patterns=[p],
                 patterns=[dict(p,side="short")])])
        self.put("ep_formal/daily_index.json",dict(asof=DAY,expected_asof=DAY,fresh=True,
                 operational_rule_version="EP_HUNTER_V2_ANNUAL",coverage="FULL_UNIVERSE_ATTEMPT",
                 universe=3,attempted=3,operational_confirmed_pass_count=1))
        self.put("ep_formal/operational_candidates.json",[dict(code="1234",operational_pass=True,operational_grade="S")])
        self.put("analyst/history.json",{"1234":{DAY:dict(quote_aligned=True,analyst_count=5,consensus_5_bullish=4.3,close=1000,target_mean=1300)},
                                        "5678":{"2026-12-07":dict(quote_aligned=True,analyst_count=5,consensus_5_bullish=5)}})
    def put(self,path,obj):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(obj))
    def run_collect(self):
        with patch("multi_screen_daily.build",return_value=self.manifest):
            return collect(self.root,DAY)
    def test_tiers_and_duplicates(self):
        r=self.run_collect()
        self.assertEqual(r["overlap_count"],1)
        row=r["top10"][0]
        self.assertEqual((row["formal_count"],row["operational_count"],row["research_count"],row["overlap_count"]),(0,1,3,4))
        self.assertFalse(row["evidence"]["Kabu-oji"]["counted"])
        self.assertEqual(row["avwap_research_grade"],"A+")
        self.assertNotIn("HighDividend",row["evidence"])
        self.assertIsNone(r["official_multi_pass_count"])
        self.assertFalse(r["buy_permission"])
        self.assertEqual(r["timing"],"DEFER")
    def test_fujiko_operational_not_double_counted(self):
        path="technical_diagnostics/part-000.json"
        rows=json.loads((self.root/path).read_text())
        rows[0]["fujiko_operational"]=dict(rule_version="FUJIKO_4_APPROX_V1",status="PASS",grade="ACE")
        self.put(path,rows)
        row=self.run_collect()["rows"][0]
        self.assertEqual((row["operational_count"],row["research_count"],row["overlap_count"]),(2,2,4))
    def test_pattern_operational_not_double_counted(self):
        path="technical_diagnostics/part-000.json"
        rows=json.loads((self.root/path).read_text())
        rows[0]["pattern_operational"]=dict(rule_version="PATTERN_0_APPROX_V1",status="PASS",stage="P4")
        self.put(path,rows)
        row=self.run_collect()["rows"][0]
        self.assertEqual((row["operational_count"],row["research_count"],row["overlap_count"]),(2,2,4))
    def test_kabuoji_operational_dependent(self):
        path="technical_diagnostics/part-000.json"
        rows=json.loads((self.root/path).read_text())
        rows[0]["kabuoji_operational"]=dict(rule_version="KABUOJI_PROXY_V1",status="PASS",grade="S_PROXY",score=55)
        self.put(path,rows)
        row=self.run_collect()["rows"][0]
        self.assertEqual(row["evidence"]["Kabu-oji"]["tier"],"OPERATIONAL")
        self.assertFalse(row["evidence"]["Kabu-oji"]["counted"])
        self.assertEqual(row["overlap_count"],4)
    def test_two_week_operational_not_double_counted(self):
        path="technical_diagnostics/part-000.json"
        rows=json.loads((self.root/path).read_text())
        rows[0]["two_week_research"]=dict(research_watch=True)
        rows[0]["two_week_operational"]=dict(rule_version="TWO_WEEK_DAILY_PROXY_V1",status="PASS",grade="A+")
        self.put(path,rows)
        row=self.run_collect()["rows"][0]
        self.assertEqual(row["evidence"]["2W"]["tier"],"OPERATIONAL")
        self.assertEqual((row["operational_count"],row["overlap_count"]),(2,5))
    def test_analyst_operational(self):
        path="analyst/history.json"
        h=json.loads((self.root/path).read_text())
        a=h["1234"][DAY]
        a.update(currency="JPY",observed_at="2026-12-08T17:00:00+00:00",
                 corporate_actions_checked=True,split_evidence_quality="VENDOR_RESEARCH_ONLY",
                 split_events=[],split_window_start="2026-08-12",split_window_end=DAY,
                 eps_revision_1m=.03,analyst_count=8)
        self.put(path,h)
        r=self.run_collect()
        row=r["rows"][0]
        self.assertEqual(row["evidence"]["AnalystHunter"]["tier"],"OPERATIONAL")
        self.assertEqual((row["operational_count"],row["overlap_count"]),(2,4))
        self.assertEqual(r["analyst_operational"]["counts"],{"PASS":1})
        self.assertEqual(r["analyst_operational"]["candidates"][0]["timing"],"DEFER_MARKET")
        for change in ({"eps_revision_1m":None},{"eps_revision_1m":-.02},{"split_events":[{"date":DAY}]},{"observed_at":"2026-12-11T00:00:00+00:00"}):
            old=dict(a)
            a.update(change);self.put(path,h)
            rr=self.run_collect()
            self.assertEqual(rr["rows"][0]["evidence"]["AnalystHunter"]["tier"],"RESEARCH")
            a.clear();a.update(old)
    def bind_receipts(self, n):
        tech=json.loads((self.root/"technical_diagnostics/index.json").read_text())
        tech.update(asof=DAY,coverage="FULL_ATTEMPT",attempted=3)
        self.put("technical_diagnostics/index.json",tech)
        self.put("technical_diagnostics/published_run.json",dict(run_id="1000",collector="success",publish="success",summary=tech))
        self.put("dividend_diagnostics/published_run.json",dict(run_id="999",collector="success",publish="success",summary=dict(watch_count=n)))
    def test_dividend_operational_not_double_counted(self):
        self.sources["dividend"]["valid"]=True
        self.put("dividend_diagnostics/index.json",dict(watch_count=1))
        self.bind_receipts(1)
        self.put("dividend_diagnostics/part-000.json",[dict(code="1234",watch=True,status="ok",trailing_yield=.04)])
        self.put("dividend_operational/latest.json",dict(asof=DAY,rule_version="HIGH_DIVIDEND_PROXY_V1",
            quality="FULL_UNIVERSE_CANDIDATE_PROXY",universe=3,attempted=3,official_pass_count=None,
            counts={"PASS":1,"FAIL":2},operational_pass_count=1,regime="C",dividend_source_run_id="999",technical_run_id="1000",market_overlay_source="MATCHING_FULL_TECHNICAL_PUBLICATION",buy_permission=False,candidates=[dict(code="1234",status="PASS",grade="START_PROXY")]))
        x=self.run_collect()
        row=x["rows"][0]
        self.assertEqual(row["evidence"]["HighDividend"]["tier"],"OPERATIONAL")
        self.assertEqual((row["operational_count"],row["overlap_count"]),(2,5))
        self.assertTrue(publication_ready(x))
        dx=json.loads((self.root/"dividend_operational/latest.json").read_text())
        dx["dividend_source_run_id"]="998"
        self.put("dividend_operational/latest.json",dx)
        x=self.run_collect()
        self.assertEqual(x["sources"]["dividend_operational"]["state"],"UNAVAILABLE")
        self.assertFalse(publication_ready(x))
    def test_publication_gate(self):
        result=dict(asof=DAY,regime="B",sources={k:dict(asof=DAY,state="READY")
            for k in ("technical","EP","dividend","dividend_operational")})
        result["sources"]["analyst"]=dict(asof=DAY,state="PARTIAL_HISTORY")
        self.assertTrue(publication_ready(result))
        for k in result["sources"]:
            with self.subTest(source=k):
                src=result["sources"][k]
                old=src["asof"];src["asof"]="2026-12-07"
                self.assertFalse(publication_ready(result));src["asof"]=old
        result["regime"]=None
        self.assertFalse(publication_ready(result))
    def test_stale_analyst(self):
        self.sources["analyst"]["valid"]=False
        row=self.run_collect()["rows"][0]
        self.assertNotIn("AnalystHunter",row["evidence"])
        self.assertEqual(row["overlap_count"],3)
    def test_ep_count_mismatch(self):
        self.put("ep_formal/operational_candidates.json",[])
        r=self.run_collect()
        self.assertEqual(r["sources"]["EP"]["state"],"UNAVAILABLE")
        self.assertEqual(r["rows"][0]["operational_count"],0)
    def test_formal_ep_not_double_counted(self):
        self.manifest["methods"]["EP"]["formal_cohort"]={"passed_codes":["1234"]}
        row=self.run_collect()["rows"][0]
        self.assertEqual((row["formal_count"],row["operational_count"],row["overlap_count"]),(1,0,4))
    def test_duplicate_input_rejected(self):
        with self.assertRaises(ValueError):
            keyed([{"code":"1234"},{"code":"1234"}])
    def test_missing_part(self):
        (self.root/"technical_diagnostics/part-000.json").unlink()
        r=self.run_collect()
        self.assertEqual(r["sources"]["technical"]["state"],"UNAVAILABLE")
        self.assertFalse(r["buy_permission"])
    def test_zero_technical_watch_is_not_missing_dividend_source(self):
        self.put("technical_diagnostics/index.json",dict(parts=[],universe=3,usable=3,watch_count=0))
        self.sources["dividend"]["valid"]=True
        self.put("dividend_diagnostics/index.json",dict(watch_count=0))
        self.bind_receipts(0)
        self.put("dividend_operational/latest.json",dict(asof=DAY,rule_version="HIGH_DIVIDEND_PROXY_V1",
            quality="FULL_UNIVERSE_CANDIDATE_PROXY",universe=3,attempted=3,official_pass_count=None,
            counts={"FAIL":3},operational_pass_count=0,regime="C",dividend_source_run_id="999",technical_run_id="1000",market_overlay_source="MATCHING_FULL_TECHNICAL_PUBLICATION",buy_permission=False,candidates=[]))
        r=self.run_collect()
        self.assertEqual(r["sources"]["technical"]["state"],"READY")
        self.assertEqual(r["sources"]["dividend"]["state"],"READY")
        self.assertEqual(r["sources"]["dividend_operational"]["state"],"READY")

if __name__ == "__main__":
    unittest.main()
