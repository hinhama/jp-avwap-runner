import unittest
import json,tempfile,types,sys
from pathlib import Path
from unittest.mock import patch
from dividend_operational import operational,build
DAY="2026-12-08"
class DividendOperationalTest(unittest.TestCase):
    def inputs(self):
        cf=dict(quality="ANNUAL_FACT_CANDIDATE",fact_status=dict(cf="unique",cash_dividends_paid="unique",noncurrent_purchase="missing",ppe_purchase="unique",intangible_purchase="unique"),
                operating_cf=100,fcf_research=80,dividends_paid_research=25)
        c=dict(quality="CANDIDATE_ONLY",forecast_conflict=False,invalid_records=0,policy_kinds=[],component_candidates=[],
               latest_observed_tdnet="2026-11-10",fiscal_end_candidate="2027-03-31",forecast_total_dps_candidate=40,
               prior_total_dps_candidate=40,annual_candidate=dict(period_end="2026-03-31",submitted_jst="2026-06-20T10:00:00",cashflow=cf))
        row=dict(status="ok",close=800,distribution_365d=40,historical_mean_yields={"1":.04,"2":.035,"3":.03},
                 historical_yield_p90=.05,evidence_candidates=c,
                 market_overlay=dict(regime="B",avwap_grade="A",e_verified=True))
        fin=dict(status="ok",price_date=DAY,financial_date="2026-03-31",sector="機械",operating_income=100,nopat=70,
                 equity=200,assets=300,interest_debt=40,cash=80,turnover20=1e9,close=800)
        return row,fin
    def test_pass_and_timing(self):
        row,fin=self.inputs()
        x=operational(row,fin,DAY,"B")
        self.assertEqual((x["status"],x["grade"],x["timing"]),("PASS","STRONG_PROXY","REVIEW_PRIMARY_EVIDENCE"))
        self.assertEqual(x["entry_start"],1000)
        self.assertEqual(x["entry_strong"],800)
        self.assertFalse(x["buy_permission"])
        self.assertEqual(operational(row,fin,DAY,"C")["timing"],"DEFER_MARKET")
    def test_safety_and_special(self):
        row,fin=self.inputs()
        row["evidence_candidates"]["policy_kinds"]=["special"]
        self.assertEqual(operational(row,fin,DAY,"B")["status"],"WATCH")
        row["evidence_candidates"]["policy_kinds"]=[]
        row["evidence_candidates"]["annual_candidate"]["cashflow"]["fcf_research"]=20
        self.assertEqual(operational(row,fin,DAY,"B")["reason"],"cashflow_or_nopat_payout_proxy")
    def test_cut_and_missing(self):
        row,fin=self.inputs()
        row["evidence_candidates"]["forecast_total_dps_candidate"]=30
        self.assertEqual(operational(row,fin,DAY,"B")["status"],"FAIL")
        self.assertEqual(operational(row,fin,"2026-12-09","B")["status"],"NOT_EVALUABLE")
    def test_ambiguous_cashflow(self):
        row,fin=self.inputs()
        row["evidence_candidates"]["annual_candidate"]["cashflow"]["fact_status"]["intangible_purchase"]="missing"
        self.assertEqual(operational(row,fin,DAY,"B")["reason"],"capex_fact_ambiguity")
    def test_missing_history_and_price_alignment(self):
        row,fin=self.inputs()
        row["historical_mean_yields"].pop("3")
        self.assertEqual(operational(row,fin,DAY,"B")["reason"],"three_year_yield_history_missing")
        fin["close"]=820
        self.assertEqual(operational(row,fin,DAY,"B")["reason"],"invalid_or_unaligned_price")
    def test_missing_dates_are_not_evaluation_errors_or_passes(self):
        for field,expected in (("latest_observed_tdnet","tdnet_disclosure_missing"),("fiscal_end_candidate","latest_current_forecast_missing")):
            for absent in (None,""):
                row,fin=self.inputs();row["evidence_candidates"][field]=absent
                x=operational(row,fin,DAY,"B")
                self.assertEqual((x["status"],x["reason"]),("NOT_EVALUABLE",expected))
                self.assertIn(field,x["missing_date_fields"])
                self.assertFalse(x["buy_permission"])
        row,fin=self.inputs();del row["evidence_candidates"]["annual_candidate"]
        x=operational(row,fin,DAY,"B")
        self.assertEqual(x["reason"],"annual_filing_candidate_missing")
        self.assertEqual(x["missing_date_fields"],["annual_period_end","annual_submitted_jst"])
    def test_malformed_dates_and_sources_fail_closed(self):
        row,fin=self.inputs();row["evidence_candidates"]["fiscal_end_candidate"]="bad"
        x=operational(row,fin,DAY,"B")
        self.assertEqual((x["status"],x["reason"],x["invalid_date_field"]),("NOT_EVALUABLE","malformed_evidence_date","fiscal_end_candidate"))
        row["evidence_candidates"]=42
        self.assertEqual(operational(row,fin,DAY,"B")["reason"],"malformed_dividend_source")
    def test_build_refreshes_early_overlay_without_changing_candidate_gate(self):
        from dividend_operational import build
        row,fin=self.inputs()
        row.update(code="1301",name="fixture",market_overlay={"timing_research":"HOLD_MISSING_REGIME"})
        idx=dict(asof=DAY,coverage="FULL_ATTEMPT",provider_outage=False,official_pass_count=None,attempted=1,universe=1,usable=1)
        tech_idx=dict(asof=DAY,coverage="FULL_ATTEMPT",attempted=1,universe=1,usable=1,
                      market=dict(hysteresis=dict(asof=DAY,research_grade="B")))
        tech_row=dict(code="1301",status="ok",avwap=dict(grade_diagnostics=dict(research_grade="A",e_verified=True)))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);full=root/"dividend_full";tech=root/"technical_full"
            for path in (full,tech,root/"dividend_diagnostics",root/"technical_diagnostics"):
                path.mkdir()
            for path in (full,root/"dividend_diagnostics"):
                (path/"index.json").write_text(json.dumps(idx))
            (full/"all.json").write_text(json.dumps([row]))
            receipt=root/"dividend_diagnostics/published_run.json"
            receipt.write_text(json.dumps(dict(run_id="999",collector="success",publish="success",summary=idx)))
            for path in (tech,root/"technical_diagnostics"):
                (path/"index.json").write_text(json.dumps(tech_idx))
            (tech/"all.json").write_text(json.dumps([tech_row]))
            (root/"technical_diagnostics/published_run.json").write_text(json.dumps(dict(run_id="123",collector="success",publish="success",summary=tech_idx)))
            ready=dict(sources={key:{"valid":True} for key in ("dividend","technical","financial")},research_regime="B")
            with patch.dict(sys.modules,{"financial_shared_reader":types.SimpleNamespace(load=lambda *args:{"1301":fin}),
                                        "screening_readiness_manifest":types.SimpleNamespace(build=lambda *args:ready)}):
                diagnostics={}
                result=build(root,full,DAY,tech,diagnostics)
                self.assertEqual(diagnostics["rows"],[{"code":"1301","status":"PASS"}])
                self.assertEqual(diagnostics["technical_run_id"],"123")
                self.assertEqual(diagnostics["dividend_source_run_id"],"999")
                self.assertEqual(result["operational_pass_count"],1)
                self.assertEqual(result["timing"],{"REVIEW_PRIMARY_EVIDENCE":1})
                self.assertEqual(result["technical_run_id"],"123")
                self.assertEqual(result["dividend_source_run_id"],"999")
                self.assertIsNone(result["official_pass_count"])
                self.assertFalse(result["buy_permission"])
                (tech/"all.json").write_text(json.dumps([dict(code="1301",status="ok")]))
                result=build(root,full,DAY,tech)
                self.assertEqual(result["timing"],{"WATCH_AVWAP":1})
                self.assertEqual(result["operational_pass_count"],1)
                self.assertFalse(result["buy_permission"])
                receipt.write_text(json.dumps(dict(run_id="999",collector="success",publish="failure",summary=idx)))
                with self.assertRaisesRegex(ValueError,"receipt mismatch"):
                    build(root,full,DAY,tech)

if __name__=="__main__": unittest.main()
