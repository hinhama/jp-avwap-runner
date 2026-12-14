import unittest
from datetime import datetime
from unittest.mock import patch
from credit_risk_daily import combine,credit_receipt,size_position,JST
class RiskTests(unittest.TestCase):
    def test_gate(self):
        self.assertEqual(combine("A",dict(status="REPORTED_CURRENT",grade="B"))["policy_cap"],40000000)
        self.assertEqual(combine("C",dict(status="REPORTED_CURRENT",grade="A"))["new_long_multiplier"],0)
        self.assertIsNone(combine("B",dict(status="UNKNOWN"))["policy_cap"])
    def receipt_fixture(self, **overrides):
        dates = {"2026-12-14": dict(ice_session="2026-12-11",
                                     treasury_session="2026-12-11",
                                     ice_delivery_month="2027-02")}
        ctx = patch("credit_risk_daily.REVIEWED_SESSIONS", dates)
        ctx.start()
        self.addCleanup(ctx.stop)
        def row(source, basis, **extra):
            return dict(score=1, source=source, basis=basis, observation_date="2026-12-11",
                        evidence_available_at="2026-12-14T07:40:00+09:00", **extra)
        return dict(dict(rule_version="CREDIT_GATE_V2_REPORTED", decision_session="2026-12-14",
            observed_at="2026-12-14T07:50:00+09:00", grade="B", forced_c=False,
            hysteresis_confirmed=True, total_score=4, components={
                "brent": row("ICE_FUTURES_EUROPE", "FINAL_SETTLEMENT", delivery_month="2027-02"),
                "us10y": row("US_TREASURY", "PAR_YIELD_10Y"),
                "sp500": row("SP_DJI", "SP500_OFFICIAL_CLOSE"),
                "boj_usdjpy": row("BANK_OF_JAPAN", "USDJPY_TOKYO_1700_MID",
                                 comparison_date="2026-12-04", comparison_basis="USDJPY_TOKYO_1700_MID")
            }), **overrides)
    def audit(self, payload, time="2026-12-14T08:10:00+09:00"):
        return credit_receipt(payload, datetime.fromisoformat(time))
    def rejects(self, x, reason, **audit_kwargs):
        result = self.audit(x, **audit_kwargs)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(result["grade"])
        self.assertEqual(result["reason"], reason)

    def test_audit_can_verify_on_time_monday_receipt_for_friday_close(self):
        x = self.receipt_fixture()
        self.assertEqual(self.audit(x)["grade"], "B")
        x["observed_at"] = "2026-12-13T22:50:00+00:00"
        self.assertEqual(self.audit(x)["grade"], "B")
        self.rejects(x, "session_or_rule_mismatch", time="2026-12-14T16:00:00+09:00")
    def test_late_decision_rejected_in_later_audit(self):
        self.rejects(self.receipt_fixture(observed_at="2026-12-14T07:50:01+09:00"),
                     "decision_after_cutoff_or_wrong_date")
    def test_future_decision_rejected(self):
        self.rejects(self.receipt_fixture(), "decision_after_cutoff_or_wrong_date",
                     time="2026-12-14T07:49:59+09:00")
    def test_naive_time_is_not_treated_as_jst(self):
        self.rejects(self.receipt_fixture(observed_at="2026-12-14T07:40:00"),
                     "timestamp_requires_offset")
    def test_late_evidence_cannot_backfill_even_with_early_decision_stamp(self):
        x = self.receipt_fixture()
        x["components"]["brent"]["evidence_available_at"] = "2026-12-14T08:45:00+09:00"
        self.rejects(x, "late_or_invalid_macro_evidence:brent")
    def test_wrong_session_even_when_within_old_age_window(self):
        x = self.receipt_fixture()
        x["components"]["sp500"]["observation_date"] = "2026-12-10"
        self.rejects(x, "wrong_macro_session:sp500")
    def test_wrong_brent_contract(self):
        x = self.receipt_fixture()
        x["components"]["brent"]["delivery_month"] = "2027-03"
        self.rejects(x, "wrong_brent_delivery_month")
    def test_ineligible_source_or_instrument(self):
        x = self.receipt_fixture()
        x["components"]["brent"]["basis"] = "SPOT"
        self.rejects(x, "wrong_macro_source_or_basis:brent")
    def test_boj_comparison_date_is_not_just_any_recent_date(self):
        x = self.receipt_fixture()
        x["components"]["boj_usdjpy"]["comparison_date"] = "2026-12-07"
        self.rejects(x, "wrong_boj_comparison")
    def test_unreviewed_ice_and_treasury_policy_stays_unknown(self):
        x = self.receipt_fixture()
        with patch("credit_risk_daily.REVIEWED_SESSIONS", {}):
            self.rejects(x, "treasury_and_ice_session_policy_unconfirmed")
    def test_legacy_receipt_rejected(self):
        self.rejects(self.receipt_fixture(rule_version="CREDIT_GATE_V1_REPORTED"),
                     "session_or_rule_mismatch")
    def test_forced_c_cannot_report_b(self):
        self.rejects(self.receipt_fixture(forced_c=True), "forced_C_conflict")
    def test_incomplete_components_stay_unknown(self):
        x = self.receipt_fixture()
        del x["components"]["us10y"]
        self.rejects(x, "missing_macro_components")
    def test_sizing(self):
        gate=combine("A",dict(status="REPORTED_CURRENT",grade="B"))
        lev=dict(limit=1000,stop=950,target1=1100)
        self.assertIsNone(size_position(lev,gate,None)["shares"])
        a=dict(net_equity=10000000,existing_credit_notional=39000000,pending_credit_notional=0,broker_available_credit=2000000,
               broker_reserve_required=500000,existing_open_risk=0,risk_budget_pct=.005,margin_safety_confirmed=True)
        x=size_position(lev,gate,a)
        self.assertEqual(x["shares"],400)
        self.assertEqual(x["notional"],400000)
        self.assertFalse(x["buy_permission"])
        a["margin_safety_confirmed"]=False
        self.assertIsNone(size_position(lev,gate,a)["shares"])
if __name__=="__main__":unittest.main()
