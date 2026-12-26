import unittest,json,tempfile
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
    def test_build_requires_fresh_overlay_and_binds_publication(self):
        row,fin=self.inputs();row["code"]="1234"
        idx=dict(asof=DAY,coverage="FULL_ATTEMPT",provider_outage=False,official_pass_count=None,
                 attempted=1,universe=1,usable=1,market_overlay_error="technical snapshot stale or incomplete",
                 market_overlay_counts={"HOLD_MISSING_REGIME":1})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);full=root/"full";full.mkdir()
            dest=root/"dividend_diagnostics";dest.mkdir()
            def publish():
                for p in (full/"index.json",dest/"index.json"):
                    p.write_text(json.dumps(idx))
                (dest/"published_run.json").write_text(json.dumps(dict(collector="success",publish="success",run_id="999",summary=idx)))
            (full/"all.json").write_text(json.dumps([row]));publish()
            with self.assertRaisesRegex(ValueError,"timing overlay missing"):
                build(root,full,DAY)
            idx.update(market_overlay_error=None,market_overlay_counts={"PRIORITY_RESEARCH_ONLY":1})
            publish()
            ready={"sources":{k:{"valid":True} for k in ("dividend","technical","financial")},"research_regime":"B"}
            with patch("financial_shared_reader.load",return_value={"1234":fin}),patch("screening_readiness_manifest.build",return_value=ready):
                result=build(root,full,DAY)
                self.assertEqual(result["dividend_source_run_id"],"999")
                self.assertEqual(result["operational_pass_count"],1)
                ready["research_regime"]="C"
                with self.assertRaisesRegex(ValueError,"regime differs"):
                    build(root,full,DAY)
if __name__=="__main__": unittest.main()
