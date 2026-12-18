"""Synthetic tests only; never write test values to production paths."""
import unittest
from datetime import date, datetime, timedelta
from copy import deepcopy
from credit_gate_v1_receipt import (
    JP, KEYS, DEFINITIONS, VERSION, build_verified, prior_state,
    publication_plan, validate_receipt, State
)

class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.session="2026-12-21"
        self.observed=self.session+"T07:49:30+09:00"
        self.cutoff=datetime.fromisoformat(self.session+"T07:50:00+09:00")
        self.prior=["2026-12-15","2026-12-16","2026-12-17","2026-12-18"]
        # Deliberately synthetic fixture; actual dates come from calendar_windows.
        d=date.fromisoformat(self.prior[-1])
        sp=[(d-timedelta(days=i)).isoformat() for i in range(199,-1,-1)]
        self.windows=dict(brent=["2026-12-11",self.prior[-1]],
                          us10y=["2026-12-11",self.prior[-1]],sp500=sp,
                          boj_usdjpy=["2026-11-19","2026-12-11",self.prior[-1]])
        data=dict(brent=[90,90],us10y=[4.8,4.8],sp500=[100]*200,boj_usdjpy=[160]*3)
        self.market={k:dict(confirmed=True,definition=DEFINITIONS[k],
                            sources=["https://example.com/synthetic"],
                            reviewed_at=self.observed,available_by=self.observed,
                            availability_rationale="synthetic fixture",
                            rows=[dict(date=d,value=v) for d,v in zip(self.windows[k],data[k])])
                     for k in KEYS}
        self.market["brent"]["contract"]="2027-02"
        self.review=dict(decision_session=self.session,reviewed_at=self.observed,
                         available_by=self.observed,policy="normal",carry_unwind=False,
                         reviewed_latest_official_news=True,reviewed_market_reaction=True,
                         official_sources=["https://www.boj.or.jp/","https://www.mof.go.jp/"],
                         market_sources=["https://example.com/synthetic"],
                         policy_rationale="synthetic fixture",carry_rationale="synthetic fixture",
                         availability_rationale="synthetic fixture")
        self.history={}
    def build(self):
        return build_verified(self.session,self.observed,self.cutoff,self.windows,
                              self.prior,self.market,self.review,self.history)
    def record(self,session,grade,raw):
        total={"A":0,"B":3,"C":6}[raw]
        values={"A":[0,0,0,0],"B":[1,1,1,0],"C":[1,2,2,1]}[raw]
        return dict(rule_version=VERSION,decision_session=session,
                    observed_at=session+"T07:50:00+09:00",grade=grade,
                    forced_c=False,hysteresis_confirmed=True,total_score=total,
                    components={k:dict(score=v,source="synthetic fixture",
                         observation_date=(date.fromisoformat(session)-timedelta(days=1)).isoformat())
                                for k,v in zip(KEYS,values)})
    def force(self):
        self.market["sp500"]["rows"][-1]["value"]=99
    def test_initial_complete_c(self):
        self.force()
        a=self.build()
        self.assertTrue(a["receipt"]["forced_c"])
        self.assertEqual(a["receipt"]["grade"],"C")
        self.assertEqual(a["receipt"]["total_score"],3)
        self.assertEqual(a["receipt"]["components"]["sp500"]["score"],3)
    def test_initial_a_held(self):
        with self.assertRaisesRegex(ValueError,"hysteresis_unconfirmed"): self.build()
    def test_pending_policy(self):
        self.force()
        self.review["carry_unwind"]=None
        with self.assertRaisesRegex(ValueError,"carry_unconfirmed"): self.build()
        self.review["carry_unwind"]=True
        with self.assertRaisesRegex(ValueError,"policy_safety_hold"): self.build()
    def test_wrong_date(self):
        self.force()
        self.market["us10y"]["rows"][0]["date"]="2026-12-10"
        with self.assertRaisesRegex(ValueError,"calendar_mismatch"): self.build()
    def test_late_input(self):
        self.force()
        self.market["sp500"]["available_by"]=self.session+"T07:53:00+09:00"
        with self.assertRaisesRegex(ValueError,"after_cutoff"): self.build()
    def test_policy_source(self):
        self.force()
        self.review["official_sources"]=["https://boj.or.jp.example.com"]
        with self.assertRaisesRegex(ValueError,"boj_official_required"): self.build()
    def test_two_days_to_b(self):
        d1,d2=self.prior[-2:]
        self.history[d2]=self.record(d2,"C","C")
        self.assertEqual(self.build()["streak"],1)
        self.history[d1]=self.record(d1,"C","C")
        self.history[d2]=self.record(d2,"C","A")
        a=self.build()
        self.assertEqual((a["receipt"]["grade"],a["streak"]),("B",0))
        del self.history[d1]
        with self.assertRaisesRegex(ValueError,"hysteresis_unconfirmed"): self.build()
    def test_b_promotion_day_not_counted(self):
        d1,d2,d3,d4=self.prior
        for d,g,r in [(d1,"C","A"),(d2,"B","A"),(d3,"B","A"),(d4,"B","A")]:
            self.history[d]=self.record(d,g,r)
        self.assertEqual(prior_state(self.history,self.prior),State("B",2))
        self.assertEqual(self.build()["receipt"]["grade"],"A")
        del self.history[d1]
        with self.assertRaisesRegex(ValueError,"hysteresis_unconfirmed"): self.build()
    def test_b_to_a_ordinary_b(self):
        d1,d2,d3=self.prior[-3:]
        for d,g,r in [(d1,"B","B"),(d2,"B","A"),(d3,"B","A")]:
            self.history[d]=self.record(d,g,r)
        self.assertEqual(self.build()["receipt"]["grade"],"A")
    def test_worsening_immediate(self):
        d=self.prior[-1]
        self.history[d]=self.record(d,"A","A")
        self.market["us10y"]["rows"][-1]["value"]=5.2
        self.assertEqual(self.build()["receipt"]["grade"],"B")
    def test_bad_history(self):
        d=self.prior[-1]
        self.history[d]=self.record(d,"A","A")
        self.history[d]["total_score"]=1
        with self.assertRaisesRegex(ValueError,"receipt_sum"): self.build()
    def test_calendar_integration(self):
        from importlib.util import find_spec
        if not all(find_spec(x) is not None for x in ("exchange_calendars","pandas_market_calendars")):
            self.skipTest("calendar dependencies absent locally; installed in Actions")
        from credit_gate_v1_receipt import calendar_windows
        cutoff,windows,prior=calendar_windows("2026-12-21")
        self.assertEqual(cutoff.isoformat(),"2026-12-21T07:50:00+09:00")
        self.assertEqual(prior[-1],"2026-12-18")
        self.assertEqual(len(windows["sp500"]),200)
        self.assertEqual({k:v[-1] for k,v in windows.items()},dict.fromkeys(KEYS,"2026-12-18"))
        with self.assertRaisesRegex(ValueError,"japan_market_closed"):
            calendar_windows("2026-12-19")
    def test_save_plan(self):
        self.force()
        r=self.build()["receipt"]
        p=publication_plan(r,None,None)
        self.assertTrue(p["write_latest"] and p["create_history"])
        self.assertFalse(publication_plan(r,r,None)["write_latest"])
        self.assertFalse(publication_plan(r,r,r)["create_history"])
        later=self.record("2026-12-22","C","C")
        with self.assertRaisesRegex(ValueError,"newer_latest"): publication_plan(r,later,None)
        different=deepcopy(r)
        different["observed_at"]=self.session+"T07:50:01+09:00"
        with self.assertRaisesRegex(ValueError,"different_same_day"): publication_plan(r,different,None)
        with self.assertRaisesRegex(ValueError,"immutable_history"): publication_plan(r,r,different)
        with self.assertRaisesRegex(ValueError,"history_exists_without"): publication_plan(r,None,r)

if __name__=="__main__":
    unittest.main()
