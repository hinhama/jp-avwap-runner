"""Prospective capital-constrained price-return portfolios, no real orders."""
import argparse,json,math
from collections import defaultdict,Counter
from datetime import date,datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import exchange_calendars as xc
JST=ZoneInfo("Asia/Tokyo")
VERSION="OPERATIONAL_PORTFOLIO_V1"
INITIAL=10_000_000
FEE=.001
STRONG={"S","S_PROXY","ACE","A+","STRONG_PROXY"}

def select(cohorts,mode,ab):
    """Freeze selection on observed evidence alone, before observing entry prices."""
    by=defaultdict(list)
    for c in cohorts:
        if ab and c["regime"] not in ("A","B"):continue
        day=c["signal_date"]
        for r in c["rows"]:
            n=r["independent_count"]
            if n<1 or mode=="single" and n!=1 or mode=="multi" and n<2:continue
            strength=sum(v.get("grade") in STRONG for k,v in r["evidence"].items() if k!="Kabu-oji")
            by[day].append(dict(code=r["code"],id=c["asof"]+":"+r["code"],signal_date=day,regime=c["regime"],
                                count=n,strength=strength,methods=r["methods"]))
    out={}
    for d,rs in by.items():
        seen=set();chosen=[]
        for r in sorted(rs,key=lambda r:(-r["count"],-r["strength"],r["id"])):
            if r["code"] in seen:continue
            seen.add(r["code"]);chosen.append(r)
            if len(chosen)==10:break
        out[d]=chosen
    return out

def bar(frames,code,day):
    b=frames.get(code,{}).get(day)
    if b is None:raise ValueError("missing bar "+code+" "+day)
    o,h,l,c,v,split=b
    if not all(math.isfinite(x) for x in b) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
        raise ValueError("invalid bar "+code+" "+day)
    if split!=0:raise ValueError("split quarantine "+code+" "+day)
    return b

def simulate(selected,frames,sessions,*,initial=INITIAL,gross_cap=1.,rate=0.,max_positions=10,weight=.1):
    if initial<=0 or gross_cap<1 or rate<0 or not 0<weight<=1 or max_positions<1:raise ValueError("invalid configuration")
    positions={};cash=float(initial);nav=float(initial);peak=nav;dd=0.;curve=[];trades=[];counts=Counter()
    interest=0.;prev=None;last_marks={};pending=sorted(selected);pidx=0
    for day in sessions:
        elapsed=(date.fromisoformat(day)-date.fromisoformat(prev)).days if prev else 0
        prev=day
        financing=max(0.,-cash)*rate*elapsed/365
        cash-=financing;interest+=financing
        # Start-of-session budgets use prior close NAV and gross exposure only.
        before_nav=nav-financing
        gross=sum(p["shares"]*last_marks[k] for k,p in positions.items())
        room=max(0.,before_nav*gross_cap-gross)
        if gross_cap==1:room=min(room,max(0.,cash))
        candidates=[]
        while pidx<len(pending) and pending[pidx]<day:
            candidates.extend(selected[pending[pidx]]);pidx+=1
        # At most three new lots, no same-code duplication or intraday reuse of exit proceeds.
        added=0
        for r in candidates:
            code=r["code"]
            if code in positions:counts["duplicate_skipped"]+=1;continue
            if added>=3 or len(positions)>=max_positions:counts["position_limit_skipped"]+=1;continue
            o,h,l,c,v,split=bar(frames,code,day)
            if v==0:counts["nontrading_skipped"]+=1;continue
            budget=min(before_nav*weight,room)
            units=math.floor(budget/(o*(1+FEE))/100)*100
            if units<100:counts["cash_or_lot_skipped"]+=1;continue
            cost=units*o*(1+FEE)
            cash-=cost;room-=cost
            positions[code]=dict(id=r["id"],entry_date=day,entry=o,shares=units,stop=.95*o,target=1.10*o,age=0,cost=cost)
            added+=1;counts["entered"]+=1
        # Interest on net borrowing for calendar days is charged before the next session.
        for code,p in list(positions.items()):
            o,h,l,c,v,split=bar(frames,code,day)
            p["age"]+=1;last_marks[code]=c
            if not v:counts["nontrading_position_days"]+=1;continue
            price=None
            if day!=p["entry_date"] and o>=p["target"]:price,reason=o,"target_gap"
            elif l<=p["stop"]:price,reason=min(o,p["stop"]),"stop"
            elif day!=p["entry_date"] and h>=p["target"]:price,reason=p["target"],"target"
            elif p["age"]>=10:price,reason=c,"time"
            if price is not None:
                proceeds=p["shares"]*price*(1-FEE);cash+=proceeds
                trades.append(dict(id=p["id"],code=code,entry_date=p["entry_date"],exit_date=day,
                                   shares=p["shares"],entry=p["entry"],exit=price,reason=reason,
                                   net_pnl=proceeds-p["cost"]))
                del positions[code];last_marks.pop(code,None)
        gross=sum(p["shares"]*last_marks[k] for k,p in positions.items())
        nav=cash+gross
        if nav<=0:raise ValueError("nonpositive NAV; forced liquidation not modeled")
        if gross_cap==1 and cash<-.01:raise ValueError("negative cash")
        if gross>nav*gross_cap+.01:counts["gross_cap_breach_days"]+=1
        peak=max(peak,nav);dd=max(dd,1-nav/peak)
        curve.append(dict(date=day,nav=nav,cash=cash,gross=gross,positions=len(positions)))
    gains=sum(max(0,t["net_pnl"]) for t in trades);loss=-sum(min(0,t["net_pnl"]) for t in trades)
    entered=counts["entered"]
    return dict(status="EXPLORATORY" if len(trades)>=30 else "INSUFFICIENT_SAMPLE",initial=initial,
                final_nav=nav,return_pct=100*(nav/initial-1) if entered else None,
                max_drawdown_pct=100*dd if entered else None,closed=len(trades),
                win_rate=sum(t["net_pnl"]>0 for t in trades)/len(trades) if trades else None,
                profit_factor=gains/loss if loss else None,financing_cost=interest,
                gross_cap=gross_cap,annual_financing_rate=rate,counts=dict(counts),
                pending_signals=sum(len(selected[d]) for d in pending[pidx:]),
                open_positions=len(positions),curve=curve,trades=trades)

def run(root,now):
    import pandas as pd
    import yfinance as yf
    root=Path(root);cohorts=[]
    for p in sorted((root/"forward/snapshots").glob("*.json")):
        c=json.loads(p.read_text())
        if c["version"]!="OPERATIONAL_FORWARD_V1" or c["asof"]!=p.stem:raise ValueError("invalid cohort")
        if datetime.fromisoformat(c["captured_at"]).astimezone(JST).date().isoformat()!=c["signal_date"]:raise ValueError("capture mismatch")
        if len({r["code"] for r in c["rows"]})!=len(c["rows"]):raise ValueError("duplicate cohort")
        cohorts.append(c)
    cutoff=(now.astimezone(JST).date()-timedelta(days=1)).isoformat()
    cal=xc.get_calendar("XTKS")
    start=min((c["signal_date"] for c in cohorts),default=cutoff)
    sessions=[str(s.date()) for s in cal.sessions_in_range(start,cutoff)] if start<=cutoff else []
    scenarios={}
    for mode in ("single","multi","all"):
        for ab in (False,True):
            s=select(cohorts,mode,ab)
            for cap,rate in ((1.,0.),(1.5,.03)):
                key=mode+(":AB" if ab else ":all_regimes")+(":cash" if cap==1 else ":credit_proxy")
                scenarios[key]=(s,cap,rate)
    # Download only candidates chosen without price information, and only if an entry session exists.
    codes=sorted({r["code"] for s,_,_ in scenarios.values() for d,rs in s.items() if sessions and d<sessions[-1] for r in rs})
    frames={};errors={}
    for i in range(0,len(codes),30):
        batch=codes[i:i+30]
        try:
            h=yf.download([c+".T" for c in batch],start=start,end=(date.fromisoformat(cutoff)+timedelta(days=1)).isoformat(),
                          auto_adjust=False,actions=True,group_by="ticker",threads=4,progress=False,timeout=25)
        except Exception:h=pd.DataFrame()
        for code in batch:
            try:
                f=h[code+".T"] if isinstance(h.columns,pd.MultiIndex) else h if len(batch)==1 else pd.DataFrame()
                ix=pd.DatetimeIndex(f.index)
                if ix.tz is not None:ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
                f.index=ix.normalize()
                if f.index.has_duplicates:raise ValueError("duplicate date")
                frames[code]={str(d.date()):tuple(float(r[k]) for k in ("Open","High","Low","Close","Volume","Stock Splits")) for d,r in f.iterrows()}
            except Exception as e:errors[code]=str(e)[:120]
    results={}
    for k,(s,cap,rate) in scenarios.items():
        try:results[k]=simulate(s,frames,sessions,gross_cap=cap,rate=rate)
        except ValueError as e:results[k]=dict(status="DATA_BLOCKED",reason=str(e))
    return dict(version=VERSION,asof=now.astimezone(JST).date().isoformat(),price_cutoff=cutoff,
                cohorts=len(cohorts),sessions=len(sessions),codes_requested=len(codes),errors=errors,
                policy=dict(initial_yen=INITIAL,max_positions=10,max_daily_entries=3,weight=.1,
                            stop_pct=.05,target_pct=.10,hold_sessions=10,round_trip_bps=20,
                            lot=100,credit_gross_cap=1.5,credit_annual_rate=.03),
                results=results,limitations=["Prospective cohorts only; no historical replay of unavailable data.",
                "Cash and hypothetical net borrowing portfolios; no actual broker margin, margin call, tax or dividend model.",
                "All-regime scenarios include C deliberately as research controls; AB excludes new C entries.",
                "Ten candidates per cohort ranked by count/grade/code, not future returns. At most three entries per session.",
                "No same-day exit cash reuse; entry-day stop allowed, target ignored conservatively.",
                "Re-downloaded vendor history may be revised; missing or split-affected required bars block scenario.",
                "Daily-close drawdown only; correlated observations; not an optimized or actual portfolio."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--output",required=True);a=p.parse_args()
    x=run(a.root,datetime.now(JST));f=Path(a.output);f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in x.items() if k!="results"},ensure_ascii=False))
    print(json.dumps({k:{a:b for a,b in v.items() if a not in ("curve","trades")} for k,v in x["results"].items()},ensure_ascii=False))
