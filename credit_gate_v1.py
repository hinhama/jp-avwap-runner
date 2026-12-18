"""Credit gate v1 scoring + strict hysteresis. Approved completion 2026-12-18.
Pure functions: numbers are caller-verified official observations, NOT fetched
here. No network, no order authorization, no writes to production JSON.
See research/credit_gate_v1_recovered_2026-12-18.md and approval note.
"""
from decimal import Decimal, InvalidOperation
from statistics import mean
from dataclasses import dataclass

def num(v,positive=False):
    try:
        if v is None or isinstance(v,bool): return None
        d=Decimal(str(v))
        return d if d.is_finite() and (not positive or d>0) else None
    except (InvalidOperation,ValueError,TypeError): return None

def series(xs,n):
    if not isinstance(xs,(tuple,list)) or len(xs)!=n: return None
    z=[num(x,True) for x in xs]
    return z if all(x is not None for x in z) else None

def assess(brent=None,brent_5ago=None,us10y=None,us10y_5ago=None,
           sp_closes=None,fx=None,fx_5ago=None,fx_20ago=None,
           policy=None,carry_unwind=None):
    # All series must be independently verified for instrument/dates/sources.
    # policy is explicit official-evidence review: normal, hawkish, unexpected.
    br,b5=num(brent,True),num(brent_5ago,True)
    y,y5=num(us10y),num(us10y_5ago)
    sp=series(sp_closes,200)
    f,f5,f20=[num(x,True) for x in (fx,fx_5ago,fx_20ago)]
    oil=(br/b5-1)*100 if br is not None and b5 is not None else None
    bp=(y-y5)*100 if y is not None and y5 is not None else None
    yen5=(1-f/f5)*100 if f is not None and f5 is not None else None
    yen20=(1-f/f20)*100 if f is not None and f20 is not None else None
    # Strict exact percentage thresholds via Decimal.
    ob=None if oil is None else 2 if br>105 or oil>7 else 1 if br>=95 or oil>=3 else 0
    bond=None if bp is None else 3 if y>Decimal("5.35") or bp>25 else 2 if y>=Decimal("5.10") or bp>15 else 1 if y>=Decimal("4.90") or bp>0 else 0
    sma200=sma50=high60=dd=None
    below3=None
    stock=None
    if sp is not None:
        sma200=mean(sp)
        sma50=mean(sp[-50:])
        high60=max(sp[-60:])
        dd=(1-sp[-1]/high60)*100
        below3=all(sp[-k]<mean(sp[-(49+k):len(sp)-k+1]) for k in (1,2,3))
        stock=3 if sp[-1]<sma200 or dd>8 else 2 if below3 or dd>=5 else 1 if sp[-1]<sma50 or dd>=3 else 0
    fx_score=None
    if yen5 is not None and yen20 is not None and policy in ("normal","hawkish","unexpected") and isinstance(carry_unwind,bool):
        fx_score=2 if yen5>3 or yen20>5 or policy=="unexpected" else 1 if yen5>=Decimal("1.5") or policy=="hawkish" else 0
    points=dict(brent=ob,us10y=bond,sp500=stock,boj_usdjpy=fx_score)
    flags=dict(brent=None if br is None else br>110,
               us10y=None if y is None else y>Decimal("5.50"),
               sp500=None if sp is None else sp[-1]<sma200,
               boj_usdjpy=None if yen5 is None else yen5>=5)
    forced=True if any(v is True for v in flags.values()) else False if all(v is False for v in flags.values()) else None
    total=None if None in points.values() else sum(points.values())
    # Policy shock remains a separate safety stop, not a fifth numeric forced-C.
    complete=total is not None and forced is not None and isinstance(carry_unwind,bool)
    raw="C" if forced is True else None if not complete else "A" if total<=2 else "B" if total<=5 else "C"
    # Even confirmed forced C cannot be published without all four scores.
    publishable_input=complete and carry_unwind is False
    return dict(rule="CREDIT_GATE_V1_APPROVED_SCORING",points=points,total=total,flags=flags,
                forced_c=forced,raw_grade=raw,complete=complete,
                policy_safety_hold=carry_unwind is not False,
                input_eligible=publishable_input,
                metrics={k:None if v is None else float(v) for k,v in
                    dict(brent_return_5_pct=oil,us10y_change_5_bp=bp,sp_sma200=sma200,
                         sp_sma50=sma50,sp_high60=high60,sp_drawdown_pct=dd,
                         yen_5_pct=yen5,yen_20_pct=yen20).items()},
                sp_below_50_three=below3,
                credit_authorization=False)

@dataclass(frozen=True)
class State:
    grade: str|None=None
    streak: int=0

def step(previous,assessment,consecutive):
    """consecutive is verified by a JP exchange calendar, not elapsed days.
    Unknown/missing dates invalidate prior grade continuity and streak. A
    complete raw C establishes C independently of the preceding grade.
    No initial assumed grade; no promotions after an unverifiable gap.
    """
    if not assessment.get("input_eligible"):
        return State()
    raw=assessment.get("raw_grade")
    if raw not in ("A","B","C"): return State()
    if raw=="C": return State("C",0)
    if not consecutive or previous.grade not in ("A","B","C"): return State()
    if previous.grade=="C":
        n=previous.streak+1 # raw A also fulfils B or better
        return State("B",0) if n>=2 else State("C",n)
    if previous.grade=="B":
        if raw=="B": return State("B",0)
        n=previous.streak+1
        return State("A",0) if n>=3 else State("B",n)
    return State(raw,0)

if __name__=="__main__":
    import unittest
    class Test(unittest.TestCase):
        def base(self,**kw):
            d=dict(brent=90,brent_5ago=90,us10y=4.8,us10y_5ago=4.8,sp_closes=[100]*200,
                   fx=160,fx_5ago=160,fx_20ago=160,policy="normal",carry_unwind=False)
            return assess(**(d|kw))
        def test_total(self):
            self.assertEqual(self.base()["raw_grade"],"A")
            self.assertEqual(self.base(brent=100,brent_5ago=100,us10y=5.1,us10y_5ago=5.1)["total"],3)
            self.assertEqual(self.base(brent=100,brent_5ago=100,us10y=5.1,us10y_5ago=5.1)["raw_grade"],"B")
        def test_oil_boundaries(self):
            self.assertEqual(self.base(brent=95,brent_5ago=95)["points"]["brent"],1)
            self.assertEqual(self.base(brent=105,brent_5ago=105)["points"]["brent"],1)
            self.assertEqual(self.base(brent=105.01,brent_5ago=105)["points"]["brent"],2)
            self.assertEqual(self.base(brent=85.6,brent_5ago=80)["points"]["brent"],1)
            self.assertFalse(self.base(brent=110)["forced_c"])
            self.assertTrue(self.base(brent=110.01)["forced_c"])
        def test_yield_boundaries(self):
            for v,old,p in [(4.8,4.7,1),(4.9,4.9,1),(5.1,5.1,2),(5.35,5.35,2),
                            (4.8,4.65,1),(4.8,4.64,2),(4.8,4.55,2),(4.8,4.54,3)]:
                self.assertEqual(self.base(us10y=v,us10y_5ago=old)["points"]["us10y"],p)
            self.assertFalse(self.base(us10y=5.5)["forced_c"])
            self.assertTrue(self.base(us10y=5.51)["forced_c"])
        def test_sp(self):
            for v,p in [(97,1),(95,2),(92,2),(91.99,3)]:
                # prior flat high, force only if below 200 SMA; use rising
                # background to put current price above 200 SMA.
                sp=[80]*140+[100]*59+[v]
                self.assertEqual(self.base(sp_closes=sp)["points"]["sp500"],p)
            self.assertTrue(self.base(sp_closes=[100]*199+[99])["forced_c"])
            self.assertTrue(self.base(sp_closes=[80]*140+[100]*57+[97,96,95])["sp_below_50_three"])
        def test_fx(self):
            self.assertEqual(self.base(fx=98.5,fx_5ago=100,fx_20ago=100)["points"]["boj_usdjpy"],1)
            self.assertEqual(self.base(fx=97,fx_5ago=100,fx_20ago=100)["points"]["boj_usdjpy"],1)
            self.assertTrue(self.base(fx=95,fx_5ago=100,fx_20ago=100)["forced_c"])
            self.assertEqual(self.base(policy="hawkish")["points"]["boj_usdjpy"],1)
            self.assertFalse(self.base(carry_unwind=True)["input_eligible"])
        def test_missing(self):
            self.assertIsNone(self.base(sp_closes=[100]*199)["total"])
            a=self.base(brent=111,policy=None)
            self.assertTrue(a["forced_c"])
            self.assertFalse(a["input_eligible"])
            self.assertIsNone(a["total"])
        def test_state(self):
            a=self.base()
            c=self.base(brent=111)
            b=self.base(brent=105,us10y=5.1)
            s=step(State(),c,False)
            self.assertEqual(s,State("C",0))
            s=step(s,a,True);self.assertEqual(s,State("C",1))
            s=step(s,a,True);self.assertEqual(s,State("B",0))
            for i in range(2):
                s=step(s,a,True);self.assertEqual(s,State("B",i+1))
            s=step(s,a,True);self.assertEqual(s,State("A",0))
            self.assertEqual(step(s,b,True),State("B",0))
            self.assertEqual(step(s,a,False),State())
            self.assertEqual(step(State("C",1),self.base(policy=None),True),State())
    unittest.main()
