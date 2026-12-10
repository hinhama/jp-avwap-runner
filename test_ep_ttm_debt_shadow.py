import unittest
from ep_ttm_debt_shadow import end_weight, recalc, STRESS_DEBT_YEN
B={"annual_doc":"A1","ttm_end":"2026-09-30","average_capital_candidate":1e9,
   "ttm_operating_income_candidate":1e9,"ttm_ep_candidate":640_000_000,"ttm_ep_wacc8_candidate":620_000_000}
A={"report":{"docID":"A1"},"current":{"debt_candidate":20_000_000}}
E={"doc_id":"A1","periods":["2025-03-31","2026-03-31"],"reported_schedule_total_yen":[20_000_000,50_000_000]}
R={"tax_rate":.30,"wacc":.06,"stress_wacc":.08}

class ShadowTests(unittest.TestCase):
    def test_published_march_debt_uses_half_weight(self):
        r=recalc(B,A,E,R)
        self.assertEqual(r["average_capital_yen"],1_015_000_000)
        self.assertEqual(r["ep_yen"],639_100_000)

    def test_latest_scenario_uses_actual_days(self):
        r=recalc(B,A,E,R,STRESS_DEBT_YEN)
        self.assertAlmostEqual(r["average_capital_yen"],1_015_000_000+STRESS_DEBT_YEN*183/730)
        self.assertAlmostEqual(end_weight("2024-09-30"),183/732)

    def test_unmatched_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"identity"):
            recalc(B,A,dict(E,doc_id="B1"),R)

    def test_unmatched_numeric_baseline_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"baseline"):
            recalc(dict(B,ttm_ep_candidate=77),A,E,R)

    def test_missing_debt_remains_missing(self):
        with self.assertRaises(ValueError):
            recalc(B,A,dict(E,reported_schedule_total_yen=[20_000_000,None]),R)
