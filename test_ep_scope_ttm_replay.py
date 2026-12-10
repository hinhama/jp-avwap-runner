import unittest
from ep_scope_ttm_replay import scenario, FLOORS

class ScopeTTM(unittest.TestCase):
    def test_latest_debt_reduces_ep_ev_and_growth(self):
        cur={"ttm_end":"2026-09-30","ttm_operating_income_candidate":100}
        rates={"tax_rate":.30,"wacc":.06,"stress_wacc":.08,
               "ttm":{"growth_min":.1,"ep_ev_min":.03}}
        plain=scenario(cur,100,20,{"average_capital_yen":500},0,rates)
        higher=scenario(cur,100,20,{"average_capital_yen":500},10,rates)
        for k in ("ep_yen","ep_ev","ep_yoy","stress_ep_yen"):
            self.assertLess(higher[k],plain[k])
    def test_disclosed_bucket_totals(self):
        self.assertEqual(sum(FLOORS["6674"]["amounts_million_yen"].values()),111605)
        self.assertEqual(sum(FLOORS["9934"]["amounts_million_yen"].values()),244)
