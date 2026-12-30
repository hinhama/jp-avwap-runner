"""Frozen P4 price-only research signals: paired 2R/3R comparison, no live rule changes."""
import argparse,json,math
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,date,timedelta
import exchange_calendars as xc
from screening_readiness_manifest import expected_session,JST
from signal_performance import evaluate
VERSION="PATTERN_RR_SHADOW_V1"

class UpstreamNotReady(ValueError):
    """Expected waiting state; never capture or publish a replacement snapshot."""
    pass

def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def candidates(rows,asof,captured,regime,seen):
    out=[];counts=Counter()
    for r in rows:
        if r.get("status")!="ok":continue
        for p in r.get("patterns",[]):
            lev=(p.get("assessment") or {}).get("levels") or {}
            if p.get("side")!="long" or not 0<(p.get("gap") or 0)<=.02 or lev.get("rr_at_least_2") is not True:continue
            e,s=lev.get("entry_proxy"),lev.get("sl_proxy")
            if not all(isinstance(x,(float,int)) and math.isfinite(x) for x in (e,s)) or not 0<s<e:continue
            key=":".join([r["code"],p["pattern"],str(p.get("anchor"))])
            if not p.get("anchor") or key in seen:continue
            seen.add(key)
            op=p.get("operational") or {}
            status="OPERATIONAL_PASS" if op.get("status")=="PASS" else "PRICE_ONLY_RESEARCH"
            counts[status]+=1
            out.append(dict(id=key,code=r["code"],name=r.get("name"),pattern=p["pattern"],anchor=p["anchor"],
                source_session=asof,signal_date=captured.date().isoformat(),captured_at=captured.isoformat(),
                regime=regime,source_tier=status,limit=e,stop=s,entry_sessions=5,hold_sessions=20))
    return sorted(out,key=lambda r:r["id"]),dict(counts)

def capture(root,now):
    asof=expected_session(now);root=Path(root)
    folder=root/"pattern_rr/snapshots";target=folder/(asof+".json")
    if target.exists():return read(target)
    try:
        idx=read(root/"technical_diagnostics/index.json")
    except FileNotFoundError as e:raise UpstreamNotReady("missing technical source") from e
    if idx["asof"]!=asof:raise UpstreamNotReady("stale technical source: "+str(idx["asof"]))
    if idx["coverage"]!="FULL_ATTEMPT" or idx["attempted"]!=idx["universe"] or idx.get("provider_outage"):
        raise UpstreamNotReady("incomplete technical source")
    regime=idx["market"]["hysteresis"]["research_grade"]
    if regime not in ("A","B","C"):raise UpstreamNotReady("unknown regime")
    rows=[r for p in idx["parts"] for r in read(root/"technical_diagnostics"/p)]
    if len(rows)!=idx["watch_count"] or len({r["code"] for r in rows})!=len(rows):raise ValueError("watch mismatch")
    seen={r["id"] for f in folder.glob("*.json") for r in read(f)["rows"]}
    rs,counts=candidates(rows,asof,now.astimezone(JST),regime,seen)
    result=dict(version=VERSION,asof=asof,regime=regime,universe=idx["universe"],
                captured_at=now.astimezone(JST).isoformat(),counts=counts,rows=rs)
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("x",encoding="utf-8") as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    return result

def paired(r,bars):
    if len(bars)<25:return dict(status="PENDING")
    x={}
    for rr in (2,3):
        s=dict(r,target=r["limit"]+rr*(r["limit"]-r["stop"]))
        x[str(rr)]=evaluate(s,bars,cost_bps=20)
    if any(y["status"] not in ("closed","expired") for y in x.values()):raise ValueError("unresolved full horizon")
    if x["2"]["status"]!=x["3"]["status"] and "expired" in (x["2"]["status"],x["3"]["status"]):raise ValueError("unpaired entry")
    return dict(status="MATURE",variants=x)

def group(rows):
    out={}
    for name,rs in (("all",rows),("AB",[r for r in rows if r["regime"] in ("A","B")]),
                    ("operational_AB",[r for r in rows if r["regime"] in ("A","B") and r["source_tier"]=="OPERATIONAL_PASS"])):
        mature=[r for r in rs if r["status"]=="MATURE"]
        filled=[r for r in mature if r["variants"]["2"]["status"]=="closed" and r["variants"]["3"]["status"]=="closed"]
        def stats(k):
            v=[r["variants"][k]["net_return"] for r in filled];loss=-sum(min(y,0) for y in v)
            return dict(expectancy=sum(v)/len(v) if v else None,pf=sum(max(y,0) for y in v)/loss if loss else None)
        delta=[r["variants"]["3"]["net_return"]-r["variants"]["2"]["net_return"] for r in filled]
        out[name]=dict(signals=len(rs),status_counts=dict(Counter(r["status"] for r in rs)),paired_closed=len(filled),
            distinct_codes=len({r["code"] for r in filled}),rr2=stats("2"),rr3=stats("3"),
            paired_mean_delta=sum(delta)/len(delta) if delta else None,
            quality="EXPLORATORY" if len(filled)>=30 and len({r["code"] for r in filled})>=20 else "INSUFFICIENT_SAMPLE")
    return out

def forward(root,now):
    import pandas as pd
    import yfinance as yf
    root=Path(root);cal=xc.get_calendar("XTKS")
    cutoff=(now.astimezone(JST).date()-timedelta(days=1)).isoformat()
    signals=[r for p in sorted((root/"pattern_rr/snapshots").glob("*.json")) for r in read(p)["rows"]]
    if len({r["id"] for r in signals})!=len(signals):raise ValueError("duplicate signal")
    dest=root/"pattern_rr/latest.json"
    old=read(dest) if dest.exists() else {}
    frozen={r["id"]:r for r in old.get("rows",[]) if r["status"]=="MATURE"}
    out=[];active=defaultdict(list)
    for r in signals:
        if r["id"] in frozen:
            f=frozen[r["id"]]
            if any(f.get(k)!=v for k,v in r.items()):raise ValueError("changed frozen signal")
            out.append(f);continue
        days=[str(x.date()) for x in cal.sessions_in_range(r["signal_date"],cutoff) if str(x.date())>r["signal_date"]] if r["signal_date"]<cutoff else []
        if len(days)<25:out.append(dict(r,status="PENDING"));continue
        active[r["code"]].append((r,days[:25]))
    codes=sorted(active)
    for i in range(0,len(codes),25):
        batch=codes[i:i+25]
        start=min(r["source_session"] for c in batch for r,_ in active[c])
        try:h=yf.download([c+".T" for c in batch],start=start,end=(date.fromisoformat(cutoff)+timedelta(days=1)).isoformat(),
                          auto_adjust=False,actions=True,group_by="ticker",threads=4,progress=False,timeout=25)
        except Exception:h=pd.DataFrame()
        for c in batch:
            try:
                f=h[c+".T"] if isinstance(h.columns,pd.MultiIndex) else h if len(batch)==1 else pd.DataFrame()
                ix=pd.DatetimeIndex(f.index)
                if ix.tz is not None:ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
                f.index=ix.normalize()
                if f.index.has_duplicates:raise ValueError("duplicate price day")
                for r,days in active[c]:
                    ts=pd.Timestamp(r["source_session"]);segment=f.loc[ts:days[-1]]
                    if ts not in f.index or not all(pd.Timestamp(d) in f.index for d in days):
                        out.append(dict(r,status="DATA_BLOCKED",reason="missing_sessions"));continue
                    if not math.isfinite(float(f.loc[ts,"Close"])) or abs(float(f.loc[ts,"Close"])/r["limit"]-1)>.005:
                        out.append(dict(r,status="DATA_BLOCKED",reason="price_basis"));continue
                    if any(segment[k].isna().any() or (segment[k]!=0).any() for k in ("Stock Splits","Dividends")):
                        out.append(dict(r,status="DATA_BLOCKED",reason="corporate_action"));continue
                    bars=[]
                    for d in days:
                        z=f.loc[pd.Timestamp(d)]
                        if not math.isfinite(float(z.Volume)) or z.Volume<=0:raise ValueError("nontrading bar")
                        bars.append(dict(date=d,open=float(z.Open),high=float(z.High),low=float(z.Low),close=float(z.Close)))
                    out.append(dict(r,**paired(r,bars)))
            except Exception as e:
                ids={r["id"] for r,_ in active[c]}
                out=[r for r in out if r["id"] not in ids]
                out.extend(dict(r,status="DATA_BLOCKED",reason=str(e)[:150]) for r,_ in active[c])
    x=dict(version=VERSION,price_cutoff=cutoff,signals=len(signals),groups=group(out),rows=out,live_rule_changes=False,
        limitations=["First observed P4 pattern only; price-only and operational PASS distinct.",
                     "Next calendar day or later, common 25-session maturity, 5-session limit expiry, 20-session hold.",
                     "No split/dividend affected or mismatched price-basis observations; no portfolio performance.",
                     "New cohorts only; comparison is prospective, not authority to change live rules."])
    write(dest,x);return x

def run(root,now):
    try:c=capture(root,now)
    except UpstreamNotReady as e:
        return dict(status="WAITING_FOR_UPSTREAM",asof=expected_session(now),reason=str(e),published=False)
    x=forward(root,now)
    return dict(status="READY",asof=c["asof"],counts=c["counts"],signals=x["signals"],groups=x["groups"],published=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--status-file",default="pattern_rr_status.json");a=p.parse_args()
    report=run(a.root,datetime.now(JST))
    write(a.status_file,report)
    print(json.dumps(report,ensure_ascii=False))

