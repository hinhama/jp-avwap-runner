import unittest
from operational_portfolio import select,simulate
class Tests(unittest.TestCase):
    def cohort(self):
        return dict(asof="2026-12-08",signal_date="2026-12-09",regime="C",rows=[
            dict(code="1234",independent_count=1,methods=["EP"],evidence={"EP":{"grade":"S"}}),
            dict(code="5678",independent_count=2,methods=["EP","Fujiko4"],evidence={"EP":{"grade":"S"},"Fujiko4":{"grade":"ACE"}})])
    def test_select(self):
        c=[self.cohort()]
        self.assertEqual(select(c,"multi",False)["2026-12-09"][0]["code"],"5678")
        self.assertEqual(select(c,"single",False)["2026-12-09"][0]["code"],"1234")
        self.assertEqual(select(c,"all",True),{})
    def test_no_future_entry(self):
        s=select([self.cohort()],"multi",False)
        x=simulate(s,{},["2026-12-09"])
        self.assertEqual(x["pending_signals"],1)
        self.assertIsNone(x["return_pct"])
    def test_cash_and_stop(self):
        s=select([self.cohort()],"multi",False)
        f={"5678":{"2026-12-10":(1000,1120,940,1000,10000,0)}}
        x=simulate(s,f,["2026-12-10"])
        self.assertEqual(x["closed"],1)
        self.assertEqual(x["trades"][0]["reason"],"stop")
        self.assertEqual(x["trades"][0]["shares"],900)
        self.assertLess(x["return_pct"],0)
        self.assertGreater(x["max_drawdown_pct"],0)
    def test_split_and_missing(self):
        s=select([self.cohort()],"multi",False)
        with self.assertRaisesRegex(ValueError,"missing bar"):simulate(s,{},["2026-12-10"])
        with self.assertRaisesRegex(ValueError,"split"):simulate(s,{"5678":{"2026-12-10":(1000,1100,900,1000,1000,2)}},["2026-12-10"])
    def test_credit_interest(self):
        s={"2026-12-09":[dict(code=str(i),id=str(i)) for i in range(3)]}
        f={str(i):{d:(1000,1040,980,1000,10000,0) for d in ("2026-12-10","2026-12-11")} for i in range(3)}
        x=simulate(s,f,["2026-12-10","2026-12-11"],gross_cap=1.5,rate=.03,weight=.5)
        self.assertGreater(x["financing_cost"],0)
        self.assertEqual(x["open_positions"],3)
if __name__=="__main__":unittest.main()
