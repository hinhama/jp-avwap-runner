"""Research candidate, not recovered v1.0. No production writes or authorization."""
import math
from numbers import Real

def valid(v,positive=False):
    return isinstance(v,Real) and not isinstance(v,bool) and math.isfinite(v) and (not positive or v>0)

def assess(brent,us10y,sp_close,sp_sma200,sp_high60,fx_return5):
    oil=valid(brent,True)
    bond=valid(us10y)
    sp=all(valid(v,True) for v in (sp_close,sp_sma200,sp_high60)) and sp_high60>=sp_close
    fx=valid(fx_return5) and fx_return5>-1
    flags={"brent":brent>110 if oil else None,
           "us10y":us10y>5.50 if bond else None,
           "sp500":sp_close<sp_sma200 if valid(sp_close,True) and valid(sp_sma200,True) else None,
           "boj_usdjpy":fx_return5<=-.05 if fx else None}
    points={"brent":(0 if brent<90 else 1 if brent<105 else 2) if oil else None,
            "us10y":(0 if us10y<4.75 else 1 if us10y<5.10 else 2 if us10y<=5.35 else 3) if bond else None,
            "sp500":(3 if sp_close<sp_sma200 else 0 if sp_close>=.95*sp_high60 else 1 if sp_close>=.90*sp_high60 else 2) if sp else None,
            "boj_usdjpy":(0 if abs(fx_return5)<=.005 else 1 if abs(fx_return5)<.03 else 2) if fx else None}
    forced=True if any(v is True for v in flags.values()) else False if all(v is False for v in flags.values()) else None
    total=None if None in points.values() else sum(points.values())
    raw="C" if forced is True else None if total is None or forced is None else "A" if total<=3 else "B" if total<=5 else "C"
    return dict(rule_version="CREDIT_GATE_V11_CANDIDATE_RESEARCH_ONLY",points=points,total=total,forced_c=forced,flags=flags,raw_grade=raw,formal_grade=None,credit_authorization=False)

def advance(previous,raw_streak):
    """Caller must supply consecutive verified JP session raw grades, ending today.
    Unknown resets improvement streak; this function never authorizes trades.
    """
    rank={"C":0,"B":1,"A":2}
    if previous not in rank or not raw_streak or raw_streak[-1] not in rank:
        return None
    raw=raw_streak[-1]
    if rank[raw]<=rank[previous]: return raw
    if previous=="C":
        return "B" if len(raw_streak)>=2 and all(v in ("A","B") for v in raw_streak[-2:]) else "C"
    return "A" if len(raw_streak)>=3 and all(v=="A" for v in raw_streak[-3:]) else "B"

if __name__=="__main__":
    # Synthetic cases only, not today's data.
    import unittest
    class Tests(unittest.TestCase):
        def test_prior_examples(self):
            self.assertEqual(assess(100,5.2,100,95,102,.01)["total"],4)
            self.assertEqual(assess(106,5.2,100,95,102,.01)["raw_grade"],"B")
            self.assertEqual(assess(113.17,5.2,100,95,102,.01)["raw_grade"],"C")
        def test_boundaries(self):
            self.assertEqual(assess(105,5.35,100,100,100,-.05)["points"],dict(brent=2,us10y=2,sp500=0,boj_usdjpy=2))
            self.assertTrue(assess(105,5.35,100,100,100,-.05)["forced_c"])
            self.assertFalse(assess(110,5.50,100,100,100,.01)["forced_c"])
        def test_missing(self):
            self.assertIsNone(assess(None,5,100,95,100,.01)["raw_grade"])
            self.assertEqual(assess(None,5,90,95,None,None)["raw_grade"],"C")
            self.assertFalse(assess(None,5,90,95,None,None)["credit_authorization"])
        def test_hysteresis(self):
            self.assertEqual(advance("C",["A","A"]),"B")
            self.assertEqual(advance("C",[None,"A"]),"C")
            self.assertEqual(advance("B",["A","A","A"]),"A")
            self.assertEqual(advance("A",["C"]),"C")
            self.assertIsNone(advance("B",["A",None]))
    unittest.main()
