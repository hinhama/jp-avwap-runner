"""Rank multi-method operational evidence; indicative prices, never orders."""
import argparse,json,math
from pathlib import Path
from collections import Counter
from datetime import datetime
from screening_readiness_manifest import expected_session,JST,build as readiness
VERSION="FINAL_CANDIDATE_V1"

def num(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))

def plan(t):
    c,a,lo,hi,ma=(t.get("close"),t.get("atr14"),t.get("prior10_low"),t.get("prior20_high"),(t.get("ma") or {}).get("25"))
    if not all(num(x) and x>0 for x in (c,a,lo,hi,ma)):
        return None,"missing_price_inputs"
    if lo>=c or c<ma or c/ma-1>.10:
        return None,"support_or_overheat"
    # Pullback limit at a half ATR, above known structural support.
    entry=max(c-.5*a,lo+.25*a)
    stop=min(entry-1.5*a,lo-.1*a)
    risk=entry-stop
    if not 0<stop<entry<c or not .01<=risk/entry<=.06:
        return None,"risk_width"
    target=entry+2*risk
    # A known overhead resistance below target prevents claiming 2R.
    if entry<hi<target:
        return None,"overhead_resistance"
    return dict(limit=entry,stop=stop,target1=target,target2=entry+3*risk,rr=2,
                risk_pct=risk/entry,entry_sessions=3,hold_sessions=10,
                price_basis=t.get("price_basis"),execution_price_verified=False,
                basis="ATR_and_structural_support_proxy"),None

def assess(r,t,regime):
    ev=r.get("evidence") or {}
    ops=sorted(k for k,v in ev.items() if v.get("tier") in ("OPERATIONAL","FORMAL") and v.get("counted",True))
    out=dict(code=r["code"],name=r.get("name"),methods=ops,operational_count=len(ops),
             status="EXCLUDED",score=None,buy_permission=False)
    if len(ops)<2:return dict(out,reason="fewer_than_two_independent_operational_methods")
    if not t or t.get("status")!="ok":return dict(out,reason="missing_chart")
    c=t.get("close");turn=t.get("turnover20");rs=(t.get("relative_strength") or {}).get("20")
    rsi=(t.get("momentum") or {}).get("rsi14");ma=(t.get("ma") or {}).get("25")
    if not all(num(x) for x in (c,turn,rs,rsi,ma)) or ma<=0:
        return dict(out,reason="missing_features")
    if c<300 or turn<100_000_000:return dict(out,reason="liquidity")
    if not 0<=rsi<=100 or rsi>=75 or c/ma-1>.12:return dict(out,reason="overheat")
    av=t.get("avwap") or {};g=av.get("grade_diagnostics") or {};grade=g.get("research_grade")
    vals=av.get("values") or {}; aligned=av.get("quality")=="POSITION_ONLY"
    above=sum(v.get("above") is True for v in vals.values()) if aligned else None
    event=av.get("tdnet_event") or {}
    if grade in ("C","D"):return dict(out,reason="unfavorable_avwap",avwap_grade=grade)
    lev,reason=plan(t)
    points=dict(overlap=min(35,20+10*(len(ops)-2)),quality=0,
                relative_strength=15 if rs>=.05 else 10 if rs>0 else 0,
                liquidity=10 if turn>=1e9 else 7 if turn>=5e8 else 4,
                avwap=15 if grade in ("A","A+") else 8 if grade=="B" else 4 if aligned and above>=2 else 0,
                plan=15 if lev else 0)
    # Modest preference for stronger grades, not an empirical probability.
    strong={"S","ACE","A+","S_PROXY","STRONG_PROXY"}
    points["quality"]=min(10,5*sum(ev[k].get("label") in strong for k in ops))
    timing="DEFER_MARKET" if regime not in ("A","B") else (
        "WATCH_AVWAP" if grade not in ("A","A+") or not g.get("e_verified") else
        "WATCH_PLAN" if lev is None or rs<=0 else "REVIEW_PRIMARY_AND_EXECUTION_PRICE")
    return dict(out,status="WATCH",score=sum(points.values()),points=points,
                close=c,turnover20=turn,relative_strength20=rs, rsi14=rsi,
                avwap_grade=grade,avwap_above_count=above,tdnet_event_verified=event.get("event_verified") is True,
                levels=lev,plan_blocker=reason,timing=timing,
                price_basis=t.get("price_basis"),price_verified=False)

def collect(root,asof):
    root=Path(root);m=read(root/"multi_screen/latest.json");idx=read(root/"technical_diagnostics/index.json")
    ready=readiness(root,asof)
    if m.get("asof")!=asof or idx.get("asof")!=asof or m.get("regime")!=ready["research_regime"] or not ready["sources"]["technical"]["valid"]:
        raise ValueError("stale or invalid snapshot")
    if m["sources"]["technical"]["state"]!="READY" or m["universe"]!=idx["universe"]:
        raise ValueError("technical source mismatch")
    rows=[r for p in idx["parts"] for r in read(root/"technical_diagnostics"/p)]
    t={r["code"]:r for r in rows}
    if len(t)!=len(rows) or len(rows)!=idx["watch_count"]:raise ValueError("technical part mismatch")
    eligible=[r for r in m["rows"] if sum(v.get("tier") in ("OPERATIONAL","FORMAL") and v.get("counted",True) for v in r["evidence"].values())>=2]
    results=[assess(r,t.get(r["code"]),m["regime"]) for r in eligible]
    watch=sorted([r for r in results if r["status"]=="WATCH"],key=lambda r:(-r["score"],r["code"]))
    return dict(version=VERSION,asof=asof,regime=m["regime"],input_count=len(eligible),
                watch_count=len(watch),exclusions=dict(Counter(r.get("reason") for r in results if r["status"]=="EXCLUDED")),
                review_ready_count=sum(r["timing"]=="REVIEW_PRIMARY_AND_EXECUTION_PRICE" for r in watch),
                top5=watch[:5],rows=watch,excluded=[r for r in results if r["status"]=="EXCLUDED"],
                buy_permission=False,quality="DESCRIPTIVE_PROXY_NOT_TRADING_SIGNAL",
                limitations=["Fixed ranking weights and ATR plan not validated by forward returns.",
                  "No verified raw execution price, primary evidence confirmation or upcoming earnings calendar.",
                  "Price-only Nikkei regime; credit gate and individual position sizing not implemented.",
                  "A watch list may contain fewer than five; no forced entries."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--output",required=True);a=p.parse_args()
    x=collect(a.root,expected_session(datetime.now(JST)))
    dest=Path(a.output);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in x.items() if k not in ("rows","excluded")},ensure_ascii=False))
