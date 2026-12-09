import unittest
from final_candidate_daily import assess,plan
class Tests(unittest.TestCase):
    def row(self):
        return dict(code="1234",name="test",evidence={"EP":{"tier":"OPERATIONAL","label":"S"},"Fujiko4":{"tier":"OPERATIONAL","label":"ACE"},"Kabu-oji":{"tier":"OPERATIONAL","label":"S_PROXY","counted":False}})
    def tech(self):
        return dict(status="ok",close=1000,atr14=20,prior10_low=970,prior20_high=1100,
                    ma={"25":980},turnover20=1e9,relative_strength={"20":.06},
                    momentum={"rsi14":55},price_basis="AVWAP_ADJUSTED_RESEARCH",
                    avwap={"quality":"POSITION_ONLY","grade_diagnostics":{"research_grade":"A","e_verified":True},"values":{"y":{"above":True},"s":{"above":True}}})
    def test_plan(self):
        t=self.tech();p,e=plan(t);self.assertIsNone(e);self.assertEqual(p["rr"],2)
        self.assertFalse(p["execution_price_verified"])
        t["prior20_high"]=1020;self.assertEqual(plan(t)[1],"overhead_resistance")
    def test_regime_and_dependent(self):
        x=assess(self.row(),self.tech(),"C")
        self.assertEqual(x["timing"],"DEFER_MARKET");self.assertEqual(x["operational_count"],2)
        self.assertFalse(x["buy_permission"])
        self.assertEqual(assess(self.row(),self.tech(),"B")["timing"],"REVIEW_PRIMARY_AND_EXECUTION_PRICE")
    def test_missing_avwap(self):
        t=self.tech();t["avwap"]={}
        self.assertEqual(assess(self.row(),t,"B")["timing"],"WATCH_AVWAP")
    def test_exclusion(self):
        t=self.tech();t["momentum"]["rsi14"]=80
        self.assertEqual(assess(self.row(),t,"B")["reason"],"overheat")
        t=self.tech();t["avwap"]["grade_diagnostics"]["research_grade"]="C"
        self.assertEqual(assess(self.row(),t,"B")["reason"],"unfavorable_avwap")
if __name__=="__main__":unittest.main()
