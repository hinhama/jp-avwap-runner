import unittest
from unittest.mock import patch
from daily_pipeline_recovery import launch_decision,tick,check_market_stage,check_stage,tech_ok,div_ok,div_proxy_ok,readiness_ok,multi_ok
from avwap_retry_policy import FULL_RUN_TITLE
class RecoveryTests(unittest.TestCase):
    day="2026-12-11"
    def test_fresh_no_dispatch(self):
        self.assertEqual(launch_decision([],True,self.day),"READY")
    def test_missing_dispatch(self):
        self.assertEqual(launch_decision([],False,self.day),"DISPATCH")
    def test_active_no_duplicate(self):
        self.assertEqual(launch_decision([dict(status="queued")],False,self.day),"ACTIVE")
    def test_bounded_retry(self):
        r=dict(status="completed",event="workflow_dispatch",createdAt="2026-12-11T16:00:00Z")
        self.assertEqual(launch_decision([r,r],False,self.day),"RETRY_LIMIT")
        self.assertEqual(launch_decision([r|{"event":"push"},r],False,self.day),"DISPATCH")
    def test_pending_split_does_not_rerun_market(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="SPLIT_PENDING"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_not_called()
    def test_missing_upstream_only_market(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="MISSING"),patch("daily_pipeline_recovery.check_market_stage") as run:
            self.assertFalse(tick(self.day));run.assert_called_once_with(self.day)
    def test_unknown_public_not_false_missing(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="UNKNOWN"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_not_called()
    def test_market_retries_only_failed_jobs_once(self):
        row=dict(status="completed",conclusion="failure",databaseId=123,event="schedule",createdAt="2026-12-11T10:00:00Z",displayTitle=FULL_RUN_TITLE)
        with patch("daily_pipeline_recovery.runs",return_value=[row]),patch("daily_pipeline_recovery.inspect_avwap_retry",return_value=True),patch("daily_pipeline_recovery.subprocess.run") as rerun,patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day))
            rerun.assert_called_once_with(["gh","run","rerun","123","--failed"],check=True)
            dispatch.assert_not_called()
    def test_market_legacy_failure_dispatches_full(self):
        row=dict(status="completed",conclusion="failure",databaseId=123,event="schedule",createdAt="2026-12-11T10:00:00Z",displayTitle=FULL_RUN_TITLE)
        with patch("daily_pipeline_recovery.runs",return_value=[row]),patch("daily_pipeline_recovery.inspect_avwap_retry",return_value=False),patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day))
            dispatch.assert_called_once_with("market_avwap.yml",("-f","limit=0"))
    def test_market_active_does_not_retry_or_dispatch(self):
        with patch("daily_pipeline_recovery.runs",return_value=[dict(status="in_progress")]),patch("daily_pipeline_recovery.inspect_avwap_retry") as inspect,patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day));inspect.assert_not_called();dispatch.assert_not_called()
    def snapshots(self):
        n=3689
        tech=dict(asof=self.day,quality="DIAGNOSTIC_ONLY",coverage="FULL_ATTEMPT",universe=n,
            attempted=n,usable=3600,unavailable=89,provider_outage=False,official_pass_count=None,
            financial_rows=n,financial_error=None,tdnet_run_id="101",
            market={"hysteresis":{"asof":self.day,"research_grade":"B"}})
        financial=dict(asof=self.day,quality="ANNUAL_PROXY_ONLY",universe=n,statuses={"ok":2500,"unavailable":1189},official_pass_count=None)
        dividend=dict(tech,market_overlay_counts={"WATCH_CONFIRMATION_REQUIRED":n},market_overlay_error=None)
        receipt=dict(run_id="102",collector="success",publish="success",summary=dividend)
        proxy=dict(asof=self.day,rule_version="HIGH_DIVIDEND_PROXY_V1",quality="FULL_UNIVERSE_CANDIDATE_PROXY",
            universe=n,attempted=n,counts={"NOT_EVALUABLE":n-1,"PASS":1},regime="B",
            operational_pass_count=1,dividend_source_run_id="102",technical_run_id="103",market_overlay_source="MATCHING_FULL_TECHNICAL_PUBLICATION",candidates=[{"code":"1234","status":"PASS","grade":"START_PROXY"}],official_pass_count=None,buy_permission=False)
        readiness=dict(asof=self.day,research_regime="B",sources={
            k:{"asof":self.day,"valid":True} for k in ("technical","dividend","financial","analyst")})
        return {"technical_diagnostics/index.json":tech,"technical_diagnostics/published_run.json":dict(run_id="103",collector="success",publish="success",summary=tech),"shared_financial/index.json":financial,
                "tdnet/index.json":{"run_id":"101"},"dividend_diagnostics/index.json":dividend,
                "dividend_diagnostics/published_run.json":receipt,"dividend_operational/latest.json":proxy,
                "screening_readiness/latest.json":readiness}
    def test_technical_requires_current_financial_and_market(self):
        d=self.snapshots()
        with patch("daily_pipeline_recovery.read",side_effect=d.get):
            self.assertTrue(tech_ok(self.day))
            d["technical_diagnostics/index.json"]["financial_rows"]=0
            self.assertFalse(tech_ok(self.day))
            d["technical_diagnostics/index.json"]["financial_rows"]=3689
            d["technical_diagnostics/index.json"]["market"]["hysteresis"]["asof"]="2026-12-10"
            self.assertFalse(tech_ok(self.day))
    def test_current_dividend_with_stale_technical_overlay_retried(self):
        d=self.snapshots()
        with patch("daily_pipeline_recovery.read",side_effect=d.get):
            self.assertTrue(div_ok(self.day))
            # The observed production failure: valid same-day history/receipt,
            # but every row lacks a matching market regime.
            d["dividend_diagnostics/index.json"]["market_overlay_counts"]={"HOLD_MISSING_REGIME":3689}
            d["dividend_diagnostics/index.json"]["market_overlay_error"]="technical snapshot stale or incomplete"
            self.assertTrue(div_ok(self.day))  # rebuild overlay in proxy, not history
            d["dividend_diagnostics/published_run.json"]["publish"]="failure"
            self.assertFalse(div_ok(self.day))
    def test_proxy_requires_matching_regime_and_counts(self):
        d=self.snapshots()
        with patch("daily_pipeline_recovery.read",side_effect=d.get):
            self.assertTrue(div_proxy_ok(self.day))
            d["dividend_operational/latest.json"]["regime"]="C"
            self.assertFalse(div_proxy_ok(self.day))
            d["dividend_operational/latest.json"]["regime"]="B"
            d["dividend_operational/latest.json"]["dividend_source_run_id"]="101"
            self.assertFalse(div_proxy_ok(self.day))
            d["dividend_operational/latest.json"]["dividend_source_run_id"]="102"
            d["dividend_operational/latest.json"]["technical_run_id"]="101"
            self.assertFalse(div_proxy_ok(self.day))
            d["dividend_operational/latest.json"]["technical_run_id"]="103"
            self.assertTrue(div_proxy_ok(self.day))
            d["dividend_operational/latest.json"]["counts"]["PASS"]=2
            self.assertFalse(div_proxy_ok(self.day))
    def test_aggregate_requires_current_proxy_publication(self):
        d=self.snapshots()
        src={k:dict(asof=self.day,state="READY") for k in ("technical","EP","dividend","dividend_operational")}
        src["analyst"]=dict(asof=self.day,state="PARTIAL_HISTORY")
        d["multi_screen/latest.json"]=dict(asof=self.day,regime="B",sources=src)
        with patch("daily_pipeline_recovery.read",side_effect=d.get):
            self.assertFalse(multi_ok(self.day))
            src["dividend_operational"].update(technical_run_id="103",dividend_source_run_id="102")
            self.assertTrue(multi_ok(self.day))
            d["dividend_operational/latest.json"]["technical_run_id"]="104"
            self.assertFalse(multi_ok(self.day))
    def test_readiness_requires_all_current_sources_and_market(self):
        d=self.snapshots()
        with patch("daily_pipeline_recovery.read",side_effect=d.get):
            self.assertTrue(readiness_ok(self.day))
            d["screening_readiness/latest.json"]["sources"]["technical"]["asof"]="2026-12-10"
            self.assertFalse(readiness_ok(self.day))
    def test_valid_stage_no_workflow_api_or_dispatch(self):
        with patch("daily_pipeline_recovery.runs") as runs,patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertTrue(check_stage("technical-diagnostics.yml",True,self.day))
            runs.assert_not_called();dispatch.assert_not_called()
    def test_waits_for_readiness_before_aggregate(self):
        from contextlib import ExitStack
        names=("screening_input_ok","td_ok","ep_ok","analyst_ok","ep_daily_ok","tech_ok","div_ok","div_proxy_ok","readiness_ok","multi_ok")
        with ExitStack() as stack:
            stack.enter_context(patch("daily_pipeline_recovery.sync"))
            stack.enter_context(patch("daily_pipeline_recovery.public_state",return_value="READY"))
            for name in names:
                stack.enter_context(patch("daily_pipeline_recovery."+name,return_value=name not in ("readiness_ok","multi_ok")))
            run=stack.enter_context(patch("daily_pipeline_recovery.check_stage",side_effect=lambda workflow,ready,day,inputs=():ready))
            self.assertFalse(tick(self.day))
            workflows=[c.args[0] for c in run.call_args_list]
            self.assertIn("screening-readiness.yml",workflows)
            self.assertNotIn("multi-screen-daily.yml",workflows)
    def test_stale_overlay_blocks_proxy_but_not_independent_ready_stages(self):
        from contextlib import ExitStack
        names=("screening_input_ok","td_ok","ep_ok","analyst_ok","ep_daily_ok","tech_ok","div_ok")
        with ExitStack() as stack:
            stack.enter_context(patch("daily_pipeline_recovery.sync"))
            stack.enter_context(patch("daily_pipeline_recovery.public_state",return_value="READY"))
            for name in names:
                stack.enter_context(patch("daily_pipeline_recovery."+name,return_value=name!="div_ok"))
            run=stack.enter_context(patch("daily_pipeline_recovery.check_stage",side_effect=lambda workflow,ready,day,inputs=():ready))
            self.assertFalse(tick(self.day))
            workflows={c.args[0]:c.args[1] for c in run.call_args_list}
            self.assertFalse(workflows["dividend-history.yml"])
            self.assertTrue(workflows["technical-diagnostics.yml"])
            self.assertNotIn("dividend-operational.yml",workflows)
            self.assertNotIn("multi-screen-daily.yml",workflows)
    def test_existing_current_aggregate_unblocks_downstream_while_readiness_refreshes(self):
        from contextlib import ExitStack
        names=("screening_input_ok","td_ok","ep_ok","analyst_ok","ep_daily_ok","tech_ok","div_ok",
               "div_proxy_ok","readiness_ok","multi_ok","final_ok","forward_ok","portfolio_ok")
        with ExitStack() as stack:
            stack.enter_context(patch("daily_pipeline_recovery.sync"))
            stack.enter_context(patch("daily_pipeline_recovery.public_state",return_value="READY"))
            for name in names:
                stack.enter_context(patch("daily_pipeline_recovery."+name,return_value=name not in ("readiness_ok","portfolio_ok")))
            stack.enter_context(patch("daily_pipeline_recovery.candidate_match",return_value=False))
            run=stack.enter_context(patch("daily_pipeline_recovery.check_stage",side_effect=lambda workflow,ready,day,inputs=():ready))
            self.assertFalse(tick(self.day))
            workflows={c.args[0]:c.args[1] for c in run.call_args_list}
            self.assertFalse(workflows["screening-readiness.yml"])
            self.assertTrue(workflows["multi-screen-daily.yml"])
            self.assertTrue(workflows["final-candidate-daily.yml"])
            self.assertFalse(workflows["operational-portfolio.yml"])
            self.assertFalse(workflows["candidate-avwap-audit.yml"])
            self.assertFalse(workflows["execution-review.yml"])
            self.assertNotIn("credit-risk-daily.yml",workflows)
    def test_completion_requires_readiness_and_all_downstream_outputs(self):
        from contextlib import ExitStack
        names=("screening_input_ok","td_ok","ep_ok","analyst_ok","ep_daily_ok","tech_ok","div_ok",
               "div_proxy_ok","readiness_ok","multi_ok","final_ok","forward_ok","portfolio_ok")
        with ExitStack() as stack:
            stack.enter_context(patch("daily_pipeline_recovery.sync"))
            stack.enter_context(patch("daily_pipeline_recovery.public_state",return_value="READY"))
            for name in names:
                stack.enter_context(patch("daily_pipeline_recovery."+name,return_value=True))
            match=stack.enter_context(patch("daily_pipeline_recovery.candidate_match",return_value=True))
            run=stack.enter_context(patch("daily_pipeline_recovery.check_stage",side_effect=lambda workflow,ready,day,inputs=():ready))
            self.assertTrue(tick(self.day))
            self.assertEqual(match.call_count,3)
            self.assertTrue(all(c.args[1] for c in run.call_args_list))
if __name__=="__main__":unittest.main()
