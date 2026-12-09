import unittest
from datetime import datetime
from credit_risk_daily import combine,credit_receipt,size_position,JST
class RiskTests(unittest.TestCase):
    def test_gate(self):
        self.assertEqual(combine("A",dict(status="REPORTED_CURRENT",grade="B"))["policy_cap"],40000000)
        self.assertEqual(combine("C",dict(status="REPORTED_CURRENT",grade="A"))["new_long_multiplier"],0)
        self.assertIsNone(combine("B",dict(status="UNKNOWN"))["policy_cap"])
    def test_receipt(self):
        now=datetime(2026,12,9,12,tzinfo=JST)
        x=dict(rule_version="CREDIT_GATE_V1_REPORTED",decision_session="2026-12-09",observed_at="2026-12-09T07:50:00+09:00",
               grade="B",forced_c=False,hysteresis_confirmed=True,total_score=4,
               components={k:dict(score=1,source="fixture",observation_date="2026-12-08") for k in ("brent","us10y","sp500","boj_usdjpy")})
        self.assertEqual(credit_receipt(x,now)["grade"],"B")
        self.assertIsNone(credit_receipt(x,datetime(2026,12,9,23,tzinfo=JST))["grade"])
        x["forced_c"]=True
        self.assertIsNone(credit_receipt(x,now)["grade"])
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
