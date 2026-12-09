import unittest
from dividend_operational import operational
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
if __name__=="__main__": unittest.main()
