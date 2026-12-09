"""Purged chronological comparison on archived price-only research signals.
Never modifies live screening rules. Previously inspected years are exploratory, not independent OOS.
"""
import argparse,json,math,itertools
from collections import Counter
from pathlib import Path
from datetime import date,timedelta
import exchange_calendars as xc
from signal_performance import evaluate

VERSION="RESEARCH_PARAMETER_SEARCH_V1"
TRAIN_END="2025-12-31"
TEST_START="2026-01-01"
MAX_HOLD=20
GRID=list(itertools.product((.75,1.,1.25),(1.5,2.,3.),(10,20),("all","AB","AB_RS")))
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def filt(r,name):
    if name=="all":return True
    if r.get("regime") not in ("A","B"):return False
    if name=="AB":return True
    rs=(r.get("relative_strength") or {}).get("20")
    return isinstance(rs,(int,float)) and math.isfinite(rs) and rs>0

def prepare(rows,frames,sessions,end):
    pos={d:i for i,d in enumerate(sessions)}
    cohorts={"train":[],"test":[]};reject=Counter()
    for r in rows:
        d=r["signal_date"];i=pos.get(d)
        if i is None:reject["non_session_signal"]+=1;continue
        partition="train" if d<=TRAIN_END else "test"
        bound=TRAIN_END if partition=="train" else end
        # Full common horizon, including entry window; purge boundary and tail.
        expiry=int(r["entry_sessions"])
        if not 1<=expiry<=5:raise ValueError("unexpected entry horizon")
        days=sessions[i+1:i+1+expiry+MAX_HOLD]
        if len(days)!=expiry+MAX_HOLD or days[-1]>bound:
            reject["purged_boundary_or_tail"]+=1;continue
        f=frames.get(r["code"],{})
        if d not in f or not all(t in f for t in days):
            reject["missing_history"]+=1;continue
        try:
            e,s,t=map(float,(r["limit"],r["stop"],r["target"]))
            if not 0<s<e<t:raise ValueError("levels")
            if abs(f[d]["close"]/e-1)>.005:raise ValueError("basis")
            bars=[f[t] for t in days]
            for b in bars:
                o,h,l,c,v=(b[k] for k in ("open","high","low","close","volume"))
                if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<=0:
                    raise ValueError("invalid_or_nontrading_bar")
            cohorts[partition].append((r,bars))
        except (KeyError,ValueError,TypeError,ZeroDivisionError):reject["invalid_or_revised_price_basis"]+=1
    return cohorts,dict(reject)

def metrics(pairs,params,cost=20):
    scale,rr,hold,gate=params
    rows=[]
    for r,bars in pairs:
        if not filt(r,gate):continue
        entry=float(r["limit"]);risk=(entry-float(r["stop"]))*scale
        if entry-risk<=0:continue
        s=dict(r,stop=entry-risk,target=entry+rr*risk,hold_sessions=hold)
        x=evaluate(s,bars,cost_bps=cost)
        rows.append(dict(code=r["code"],date=r["signal_date"],**x))
    closed=[r for r in rows if r["status"]=="closed"]
    vals=[r["net_return"] for r in closed]
    loss=-sum(min(v,0) for v in vals);gain=sum(max(v,0) for v in vals)
    return dict(signals=len(rows),closed=len(vals),distinct_codes=len({r["code"] for r in closed}),
        expired=sum(r["status"]=="expired" for r in rows),unresolved=sum(r["status"] not in ("closed","expired") for r in rows),
        mean_per_signal=sum(vals)/len(rows) if rows else None,expectancy=sum(vals)/len(vals) if vals else None,
        win_rate=sum(v>0 for v in vals)/len(vals) if vals else None,profit_factor=gain/loss if loss else None)

def fit(cohorts,baseline):
    train,test=cohorts["train"],cohorts["test"]
    grid=[]
    for p in GRID:
        x=metrics(train,p)
        if x["closed"]>=30 and x["distinct_codes"]>=15 and x["unresolved"]==0:
            grid.append((p,x))
    base=dict(params=list(baseline),train=metrics(train,baseline),test=metrics(test,baseline),test_cost50=metrics(test,baseline,50))
    out=dict(baseline=base,train_signals=len(train),test_signals=len(test),eligible_grid=len(grid),grid_size=len(GRID),
             status="INSUFFICIENT_TRAIN_SAMPLE",selected=None,deploy=False)
    if not grid:return out
    # Fit solely on train. Penalize sparse filters by using net return per eligible signal,
    # and require a minimum absolute sample. No test-based re-selection.
    p,x=max(grid,key=lambda z:(z[1]["mean_per_signal"],z[1]["closed"],-abs(z[0][0]-1),-abs(z[0][1]-2)))
    y=metrics(test,p);stress=metrics(test,p,50)
    out["selected"]=dict(params=list(p),train=x,test=y,test_cost50=stress)
    if y["closed"]<20 or y["distinct_codes"]<10 or y["unresolved"]:
        out["status"]="INSUFFICIENT_TEST_SAMPLE"
    elif y["mean_per_signal"]<=0 or stress["mean_per_signal"]<=0:
        out["status"]="TEST_OR_COST_STRESS_FAILED"
    elif base["test"]["mean_per_signal"] is None or y["mean_per_signal"]<=base["test"]["mean_per_signal"]:
        out["status"]="NO_BASELINE_IMPROVEMENT"
    else:out["status"]="EXPLORATORY_IMPROVEMENT_NEEDS_NEW_OOS"
    return out

def run(data):
    import pandas as pd
    import yfinance as yf
    start,end="2025-01-01","2026-11-30"
    cal=xc.get_calendar("XTKS")
    sessions=[str(x.date()) for x in cal.sessions_in_range(start,end)]
    for name,x in data.items():
        if x["quality"]!="RESEARCH_ONLY" or x["start"]!=start or x["end"]!=end or x["attempted"]!=160:
            raise ValueError("unexpected source "+name)
        if len(x["results"])!=x["signal_count"] or len({r["id"] for r in x["results"]})!=len(x["results"]):
            raise ValueError("signal count mismatch")
    codes=sorted({r["code"] for x in data.values() for r in x["results"]})
    frames={};errors={}
    for i in range(0,len(codes),30):
        batch=codes[i:i+30]
        try:
            h=yf.download([c+".T" for c in batch],start=start,end=(date.fromisoformat(end)+timedelta(days=1)).isoformat(),
                          auto_adjust=True,group_by="ticker",threads=4,progress=False,timeout=25)
        except Exception:h=pd.DataFrame()
        for code in batch:
            try:
                f=h[code+".T"] if isinstance(h.columns,pd.MultiIndex) else h if len(batch)==1 else pd.DataFrame()
                ix=pd.DatetimeIndex(f.index)
                if ix.tz is not None:ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
                f.index=ix.normalize()
                if f.index.has_duplicates:raise ValueError("duplicate date")
                frames[code]={str(d.date()):dict(date=str(d.date()),open=float(r.Open),high=float(r.High),low=float(r.Low),
                    close=float(r.Close),volume=float(r.Volume)) for d,r in f.iterrows()}
            except Exception as e:errors[code]=str(e)[:120]
    results={}
    for name,x in data.items():
        cohort,excluded=prepare(x["results"],frames,sessions,end)
        base=(1.,2.,10 if name=="2W" else 20,"all")
        results[name]=dict(fit(cohort,base),excluded=excluded,archived_signals=x["signal_count"])
    return dict(version=VERSION,quality="EXPLORATORY_CHRONOLOGICAL_RESEARCH",start=start,end=end,
                train_end=TRAIN_END,test_start=TEST_START,attempted_codes=len(codes),usable_codes=len(frames),
                fetch_errors=errors,results=results,live_rule_changes=False,
                limitations=["Previously examined 2025/2026 cohorts, not pristine holdout.",
                    "Current-universe survivorship and vendor adjusted price revisions; no financial or full operational replay.",
                    "Original entry limits and expiry retained; stop distance scaled and target recalculated in R.",
                    "Pattern baseline uses fixed 2R, not original measured-move target.",
                    "Purged common maturity horizon; missing, zero volume or mismatched signal basis excluded.",
                    "Filters change opportunity frequency; return per eligible signal is not portfolio return.",
                    "No deploy regardless of result; validate on newly observed cohorts."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("pattern");p.add_argument("two_week");p.add_argument("fujiko");p.add_argument("output");a=p.parse_args()
    x=run({"Pattern-0":read(a.pattern),"2W":read(a.two_week),"Fujiko4":read(a.fujiko)})
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(x,ensure_ascii=False))
