import unittest
from datetime import datetime
import pandas as pd
from execution_review import raw_features,earnings,assess,resolve_raw,JST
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
    def test_partial_batch_same_window_retry(self):
        partial=self.frame().drop(columns=["Stock Splits","Dividends"])
        raw,method,error,batch_error=resolve_raw(partial,"2026-12-08",1000,self.frame)
        self.assertEqual((raw["close"],method,error,batch_error),(1000,"SINGLE_RETRY",None,"missing_raw_fields"))

    def test_retry_still_rejects_wrong_session_missing_actions_and_split(self):
        partial=self.frame().drop(columns=["Dividends"])
        split=self.frame()
        split.loc["2026-12-01","Stock Splits"]=2.
        for response,reason in ((self.frame().iloc[:-1],"missing_raw_sessions"),
                                (partial,"missing_raw_fields"),(split,"recent_split_quarantine")):
            with self.subTest(reason=reason):
                self.assertEqual(resolve_raw(partial,"2026-12-08",1000,lambda:response),
                                 (None,"SINGLE_RETRY_FAILED",reason,"missing_raw_fields"))

    def test_no_retry_for_split_or_close_conflict_and_budget(self):
        def should_not_run(): self.fail("safety checks must not trigger retry")
        split=self.frame().drop(columns=["Dividends"])
        split.loc["2026-12-01","Stock Splits"]=2.
        self.assertEqual(resolve_raw(split,"2026-12-08",1000,should_not_run)[2],"recent_split_quarantine")
        self.assertEqual(resolve_raw(self.frame().drop(columns=["Dividends"]),"2026-12-08",900,should_not_run)[2],"raw_vs_screen_close_mismatch")
        self.assertEqual(resolve_raw(pd.DataFrame(),"2026-12-08",1000,None)[1],"RETRY_BUDGET_EXHAUSTED")

if __name__=="__main__":unittest.main()
