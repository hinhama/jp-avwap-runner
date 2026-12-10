import unittest
from ep_annual_debt_replay import annual_gates, cases, near, number

RATES={"tax_rate":.3,"wacc":.06,"stress_wacc":.08}
BASE={"prior":{"debt_candidate":740_000_000,"capital_candidate":20_000_000_000},
      "current":{"debt_candidate":700_000_000,"capital_candidate":22_000_000_000},
      "average_capital_candidate":21_000_000_000,
      "operating_income":7_000_000_000,"ep_candidate":3_640_000_000,
      "ep_wacc8_candidate":3_220_000_000}


class DebtReplayTests(unittest.TestCase):
    def test_opening_and_closing_changes_are_averaged(self):
        old,new=cases(BASE,{"reported_schedule_total_yen":[772_000_000,728_000_000]},RATES)
        self.assertEqual(new["average_capital_yen"]-old["average_capital_yen"],30_000_000)
        self.assertAlmostEqual(new["ep_yen"]-old["ep_yen"],-1_800_000)
        self.assertAlmostEqual(new["stress_ep_yen"]-old["stress_ep_yen"],-2_400_000)

    def test_archived_mismatch_does_not_continue(self):
        with self.assertRaisesRegex(ValueError,"archived baseline mismatch"):
            cases(dict(BASE,ep_candidate=1),{"reported_schedule_total_yen":[1,2]},RATES)

    def test_missing_debt_cannot_be_a_zero(self):
        with self.assertRaises(ValueError):
            cases(BASE,{"reported_schedule_total_yen":[None,700_000_000]},RATES)
        with self.assertRaises(ValueError):
            number(False)

    def test_threshold_flip_and_all_five_periods(self):
        vals=[dict(ep_yen=x,ep_ev=.029,roic=.09,spread=.03,stress_ep_yen=1) for x in range(1,6)]
        r={"latest_growth_min":.1,"ep_ev_min":.03,"roic_min":.08,"spread_min":.03}
        yoy,g=annual_gates(vals,r)
        self.assertAlmostEqual(yoy,.25)
        self.assertFalse(g["annual_ep_ev"])
        self.assertTrue(g["five_positive_increasing_annual_ep"])

    def test_ratio_disagreement_is_detected(self):
        with self.assertRaises(ValueError):
            near(.048,.061,"EP / EV")
