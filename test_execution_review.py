import unittest
from datetime import datetime
import pandas as pd
from execution_review import raw_features,earnings,assess,JST
class ExecutionTests(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range("2026-10-01","2026-12-08")
        return pd.DataFrame(dict(Open=1000.,High=1010.,Low=990.,Close=1000.,Volume=100000.,**{"Stock Splits":0.,"Dividends":0.}),index=ix)
    def test_raw(self):
        h=self.frame();self.assertEqual(raw_features(h,"2026-12-08",1000)["close"],1000)
        h.loc["2026-12-01","Stock Splits"]=2.
        with self.assertRaisesRegex(ValueError,"split"):raw_features(h,"2026-12-08",1000)
        with self.assertRaisesRegex(ValueError,"mismatch"):raw_features(self.frame(),"2026-12-08",900)
    def test_calendar(self):
        n=datetime(2026,12,9,13,tzinfo=JST)
        self.assertEqual(earnings({},"2026-12-08",n)["status"],"UNKNOWN")
        self.assertEqual(earnings({"Earnings Date":["2026-12-11"]},"2026-12-08",n)["status"],"NEAR_EARNINGS")
        self.assertEqual(earnings({"Earnings Date":["2027-02-10"]},"2026-12-08",n)["status"],"VENDOR_DATE_OUTSIDE_10_SESSIONS")
        self.assertEqual(earnings({"Earnings Date":["2026-12-01"]},"2026-12-08",n)["status"],"UNKNOWN")
    def test_no_permission(self):
        r=dict(code="1234",timing="REVIEW_PRIMARY_AND_EXECUTION_PRICE")
        e=dict(status="VENDOR_DATE_OUTSIDE_10_SESSIONS")
        self.assertFalse(assess(r,None,e,"B")["buy_permission"])
        self.assertEqual(assess(r,None,e,"C")["timing"],"DEFER_MARKET")
if __name__=="__main__":unittest.main()
