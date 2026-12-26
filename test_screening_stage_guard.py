import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from screening_stage_guard import check, inspect

DAY="2026-12-21"

class GuardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def put(self,path,obj):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(obj))
        return p
    def test_stale_snapshot_pending_not_current(self):
        self.put("day.json",{"asof":"2026-12-18"})
        self.assertIsNone(inspect(self.root,"day.json",DAY))
        self.assertIsNone(inspect(self.root,"absent.json",DAY))
    def test_future_and_malformed_raise(self):
        for obj in ({"asof":"2026-12-22"}, {"asof":None}, []):
            self.put("bad.json",obj)
            with self.assertRaises(ValueError): inspect(self.root,"bad.json",DAY)
    def technical(self,avday,finday,tdday):
        av=self.put("av.json",{"price_date":avday})
        self.put("shared_financial/index.json",dict(asof=finday,quality="ANNUAL_PROXY_ONLY",statuses={"ok":3689},universe=3689))
        self.put("tdnet/index.json",dict(run_id="1",price_date_counts={tdday:3689}))
        return check(self.root,"technical",DAY,av)
    def test_technical_waits_before_old_avwap_scan(self):
        self.assertEqual(self.technical("2026-12-18",DAY,DAY),[str(self.root/"av.json")])
    def test_technical_waits_for_financial_and_tdnet(self):
        self.assertEqual(self.technical(DAY,"2026-12-18","2026-12-18"),["shared_financial/index.json","tdnet/index.json"])
    def test_technical_current_proceeds(self):
        self.assertEqual(self.technical(DAY,DAY,DAY),[])
    def test_dividend_waits_for_current_financial(self):
        for path in ("technical_diagnostics/index.json","dividend_diagnostics/index.json"):
            self.put(path,dict(asof=DAY))
        self.put("dividend_diagnostics/published_run.json",dict(summary={"asof":DAY}))
        self.put("shared_financial/index.json",dict(asof="2026-12-18"))
        self.assertEqual(check(self.root,"dividend",DAY),["shared_financial/index.json"])
    def test_multi_waits_for_each_upstream(self):
        for path in ("technical_diagnostics/index.json","dividend_diagnostics/index.json","shared_financial/index.json"):
            self.put(path,dict(asof=DAY))
        self.put("dividend_diagnostics/published_run.json",dict(summary={"asof":DAY}))
        self.assertEqual(check(self.root,"multi",DAY),["ep_formal/daily_index.json","dividend_operational/latest.json","analyst/latest_run.json"])
        self.put("ep_formal/daily_index.json",dict(asof=DAY))
        self.put("shared_financial/index.json",dict(asof=DAY,universe=3))
        tech=dict(asof=DAY,coverage="FULL_ATTEMPT",attempted=3,universe=3,usable=3)
        self.put("technical_diagnostics/index.json",tech)
        self.put("technical_diagnostics/published_run.json",dict(run_id="1000",collector="success",publish="success",summary=tech))
        self.put("dividend_diagnostics/published_run.json",dict(run_id="999",collector="success",publish="success",summary={"asof":DAY}))
        proxy=dict(asof=DAY,rule_version="HIGH_DIVIDEND_PROXY_V1",quality="FULL_UNIVERSE_CANDIDATE_PROXY",universe=3,attempted=3,official_pass_count=None,buy_permission=False,counts={"PASS":1,"FAIL":2},operational_pass_count=1,candidates=[dict(code="1234",status="PASS",grade="START_PROXY")],regime="B",dividend_source_run_id="998",technical_run_id="1000",market_overlay_source="MATCHING_FULL_TECHNICAL_PUBLICATION")
        self.put("dividend_operational/latest.json",proxy)
        self.put("analyst/latest_run.json",dict(summary={"asof":DAY}))
        with patch("screening_stage_guard.has_publication",return_value=True),patch("screening_stage_guard.build",return_value={"research_regime":"B","sources":{k:{"valid":True} for k in ("financial","technical","dividend","analyst")}}):
            self.assertEqual(check(self.root,"multi",DAY),["dividend operational refresh after source publication"])
            proxy["dividend_source_run_id"]="999"
            self.put("dividend_operational/latest.json",proxy)
            self.assertEqual(check(self.root,"multi",DAY),[])
            proxy["technical_run_id"]="997"
            self.put("dividend_operational/latest.json",proxy)
            self.assertEqual(check(self.root,"multi",DAY),["dividend operational refresh after source publication"])
            proxy["counts"]={"PASS":1}
            self.put("dividend_operational/latest.json",proxy)
            with self.assertRaisesRegex(ValueError,"corrupt"):
                check(self.root,"multi",DAY)
        with patch("screening_stage_guard.has_publication",return_value=False):
            with self.assertRaisesRegex(ValueError,"receipt"):check(self.root,"multi",DAY)

    def test_downstream_waits_after_noop_upstream(self):
        self.put("multi_screen/latest.json",dict(asof="2026-12-18"))
        self.put("technical_diagnostics/index.json",dict(asof=DAY))
        self.assertEqual(check(self.root,"final",DAY),["multi_screen/latest.json"])
        self.put("multi_screen/latest.json",dict(asof=DAY,regime="B",rows=[dict(operational_count=2)]))
        self.assertEqual(check(self.root,"final",DAY),[])
        self.assertEqual(check(self.root,"execution",DAY),["final_candidates/latest.json"])
        self.put("final_candidates/latest.json",dict(asof=DAY,input_count=1,regime="B",watch_count=1,rows=[dict(code="1234")]))
        self.assertEqual(check(self.root,"audit",DAY),[])
        self.assertEqual(check(self.root,"credit",DAY),["execution_review/latest.json"])
        self.put("execution_review/latest.json",dict(asof=DAY,regime="B",attempted=1,rows=[dict(code="5678")]))
        self.assertEqual(check(self.root,"credit",DAY),["execution review refresh after candidate update"])
        self.put("execution_review/latest.json",dict(asof=DAY,regime="B",attempted=1,rows=[dict(code="1234")]))
        self.assertEqual(check(self.root,"credit",DAY),[])

if __name__=="__main__":unittest.main()
