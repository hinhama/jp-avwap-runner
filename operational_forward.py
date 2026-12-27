"""Prospective, immutable operational-pass cohorts. No backfilled observations or orders."""
import argparse, hashlib,json,math
from collections import Counter,defaultdict
from datetime import datetime,date,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import exchange_calendars as xc
from signal_performance import evaluate
from research_backtest_report import summary
from screening_readiness_manifest import expected_session

JST=ZoneInfo("Asia/Tokyo")
VERSION="OPERATIONAL_FORWARD_V1"
TECH={
    "Fujiko4":("fujiko_operational","FUJIKO_4_APPROX_V1"),
    "Pattern-0":("pattern_operational","PATTERN_0_APPROX_V1"),
    "2W":("two_week_operational","TWO_WEEK_DAILY_PROXY_V1"),
    "Kabu-oji":("kabuoji_operational","KABUOJI_PROXY_V1")}
DEPENDENT={"Kabu-oji"}
PRICE_FIELDS=("Open","High","Low","Close","Stock Splits")
MAX_PRICE_RETRIES=24

class CaptureDeferred(ValueError):
    """A known unavailable source blocks new immutable cohorts, not existing outcomes."""


def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def capture(root,now):
    root=Path(root); asof=expected_session(now)
    target=root/"forward/snapshots"/(asof+".json")
    # One immutable cohort per source session; repeat runs never rewrite history.
    if target.exists():
        old=read(target)
        if old["asof"]!=asof or old["version"]!=VERSION: raise ValueError("existing cohort mismatch")
        return old
    try:
        m=read(root/"multi_screen/latest.json")
    except FileNotFoundError as exc:
        raise CaptureDeferred("waiting for multi-screen publication") from exc
    if date.fromisoformat(m["asof"]) < date.fromisoformat(asof):
        raise CaptureDeferred("waiting for same-session multi-screen publication")
    if m["asof"]!=asof or m["regime"] not in ("A","B","C"):
        raise ValueError("stale or missing market regime")
    for k in ("technical","EP"):
        source=m["sources"][k]
        if source["state"]=="READY":
            continue
        # Multi-screen may publish before the daily EP refresh. A known
        # freshness/coverage hold is not a validated new cohort, but must
        # not prevent tracking existing immutable cohorts.
        if k=="EP" and (source["state"]=="STALE_OR_INCOMPLETE" or
                (source["state"]=="UNAVAILABLE" and source.get("reason")=="EP stale or incomplete")):
            raise CaptureDeferred("missing EP: upstream snapshot not ready")
        raise ValueError("missing "+k)
    if m["sources"]["dividend_operational"]["state"]!="READY":
        raise CaptureDeferred("missing dividend_operational")
    if m["sources"]["analyst"]["state"]!="PARTIAL_HISTORY": raise ValueError("analyst snapshot unavailable")
    tech=read(root/"technical_diagnostics/index.json")
    ep=read(root/"ep_formal/daily_index.json")
    div=read(root/"dividend_operational/latest.json")
    if any(date.fromisoformat(x["asof"]) < date.fromisoformat(asof) for x in (tech,ep,div)):
        raise CaptureDeferred("waiting for same-session supporting inputs")
    if any(x["asof"]!=asof for x in (tech,ep,div)): raise ValueError("source date mismatch")
    if tech["coverage"]!="FULL_ATTEMPT" or tech["attempted"]!=tech["universe"] or tech.get("provider_outage"):
        raise ValueError("incomplete technical scan")
    if not ep.get("fresh") or ep["operational_rule_version"]!="EP_HUNTER_V2_ANNUAL":
        raise ValueError("EP version or freshness mismatch")
    if div["rule_version"]!="HIGH_DIVIDEND_PROXY_V1" or div["attempted"]!=div["universe"]:
        raise ValueError("dividend coverage mismatch")
    if not tech["universe"]==ep["universe"]==div["universe"]==m["universe"]:
        raise ValueError("universe mismatch")
    obs={}
    counts=Counter()
    def add(code,method,grade,rule):
        x=obs.setdefault(code,{"code":code,"evidence":{}})
        if method in x["evidence"]: raise ValueError("duplicate pass")
        x["evidence"][method]={"grade":grade,"rule_version":rule}
        counts[method]+=1
    trows=[r for p in tech["parts"] for r in read(root/"technical_diagnostics"/p)]
    if len(trows)!=tech["watch_count"] or len({r["code"] for r in trows})!=len(trows):
        raise ValueError("technical part mismatch")
    expected={}
    for method,(key,version) in TECH.items():
        if tech[key+"_version"]!=version: raise ValueError("rule version mismatch "+method)
        expected[method]=tech[key+"_counts"].get("PASS",0)
        for r in trows:
            v=r.get(key) or {}
            if v.get("status")=="PASS":
                if v.get("rule_version")!=version: raise ValueError("row version mismatch")
                add(r["code"],method,v.get("grade") or v.get("stage"),version)
    erows=read(root/"ep_formal/operational_candidates.json")
    expected["EP"]=ep["operational_confirmed_pass_count"]
    for r in erows:
        if r.get("operational_pass") is not True: raise ValueError("invalid EP row")
        add(r["code"],"EP",r["operational_grade"],ep["operational_rule_version"])
    expected["HighDividend"]=div["operational_pass_count"]
    for r in div["candidates"]:
        if r["status"]!="PASS": raise ValueError("invalid dividend row")
        add(r["code"],"HighDividend",r["grade"],div["rule_version"])
    a=m["analyst_operational"]
    if a["rule_version"]!="ANALYST_HUNTER_PROXY_V1" or a["observed"]!=m["sources"]["analyst"]["rows"]:
        raise ValueError("analyst mismatch")
    expected["AnalystHunter"]=a["counts"].get("PASS",0)
    for r in a["candidates"]:
        if r["status"]!="PASS": raise ValueError("invalid analyst row")
        add(r["code"],"AnalystHunter",r["grade"],a["rule_version"])
    if any(counts[k]!=n for k,n in expected.items()): raise ValueError("pass count mismatch")
    for x in obs.values():
        x["methods"]=sorted(x["evidence"])
        x["independent_count"]=len(set(x["methods"])-DEPENDENT)
    # Conservative: never enter on the calendar day the cohort is first captured,
    # even when capture was pre-open. No retroactive signal-date assignment.
    captured=now.astimezone(JST)
    data=dict(version=VERSION,asof=asof,captured_at=captured.isoformat(),
              signal_date=captured.date().isoformat(),regime=m["regime"],universe=m["universe"],
              method_counts=expected,analyst_observed=a["observed"],rows=sorted(obs.values(),key=lambda r:r["code"]),
              policy=dict(entry="next_complete_session_open",stop_pct=.05,target_pct=.10,hold_sessions=10,
                          round_trip_cost_bps=20,dividend_return=False,dependent_methods=sorted(DEPENDENT)),
              source_hashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in (
                  "multi_screen/latest.json","technical_diagnostics/index.json","ep_formal/daily_index.json","dividend_operational/latest.json")})
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("x",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)
    return data

def trial(s,bars):
    if not bars: return dict(status="pending")
    entry=float(bars[0]["open"])
    if not math.isfinite(entry) or entry<=0: raise ValueError("invalid entry")
    return evaluate(dict(signal_date=s["signal_date"],limit=entry,stop=entry*.95,target=entry*1.10,
                         entry_sessions=1,hold_sessions=10),bars,cost_bps=20)

def group_report(rows):
    groups=defaultdict(list)
    for r in rows:
        independent=sorted(set(r["methods"])-DEPENDENT)
        for key in ["ALL","regime:"+r["regime"],"independent_count:"+str(len(independent)),
                    "combination:"+"+".join(independent),"regime_count:"+r["regime"]+":"+str(len(independent))]+["method:"+m for m in r["methods"]]:
            groups[key].append(r)
    out={}
    for k,rs in sorted(groups.items()):
        x=summary(rs)
        x.pop("realized_equal_notional_drawdown",None)
        x["status_counts"]=dict(Counter(r["status"] for r in rs))
        x["quality"]="EXPLORATORY" if x.get("closed",0)>=30 and x.get("distinct_closed_codes",0)>=20 else "INSUFFICIENT_SAMPLE"
        out[k]=x
    return out

def normalized_price_frame(raw):
    """Canonical unadjusted daily observations; missing fields stay unknown."""
    import pandas as pd
    frame=raw.copy()
    if isinstance(frame.columns,pd.MultiIndex) or frame.columns.has_duplicates:
        raise ValueError("ambiguous price columns")
    ix=pd.DatetimeIndex(frame.index)
    if ix.tz is not None: ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
    frame.index=ix.normalize()
    if frame.index.has_duplicates: raise ValueError("duplicate price dates")
    return frame.reindex(columns=list(PRICE_FIELDS)).apply(pd.to_numeric,errors="coerce").astype(float).sort_index()

def complete_price_rows(frame):
    """Require coherent positive OHLC and explicit finite split metadata."""
    import numpy as np
    import pandas as pd
    price=frame[list(PRICE_FIELDS[:4])]
    return (pd.Series(np.isfinite(frame.to_numpy(dtype=float)).all(axis=1),index=frame.index)
            & price.gt(0).all(axis=1)
            & price.High.ge(price[["Open","Low","Close"]].max(axis=1))
            & price.Low.le(price[["Open","High","Close"]].min(axis=1))
            & frame["Stock Splits"].ge(0))

def missing_price_sessions(frame,days):
    import pandas as pd
    valid=complete_price_rows(frame)
    return [d for d in days if not bool(valid.get(pd.Timestamp(d),False))]

def repair_price_sessions(primary,retry,days):
    """Copy only complete same-session rows; reject conflicts with existing data."""
    import pandas as pd
    primary=normalized_price_frame(primary)
    retry=normalized_price_frame(retry)
    wanted=pd.DatetimeIndex(pd.to_datetime(days))
    overlap=primary.index.intersection(retry.index).intersection(wanted)
    for d in overlap:
        for k in PRICE_FIELDS:
            a,b=primary.at[d,k],retry.at[d,k]
            if math.isfinite(a) and math.isfinite(b):
                tol=0 if k=="Stock Splits" else .005
                if not math.isclose(a,b,rel_tol=0,abs_tol=tol):
                    raise ValueError("retry price/split disagreement")
    valid=complete_price_rows(retry)
    added=0
    for day in missing_price_sessions(primary,days):
        d=pd.Timestamp(day)
        if bool(valid.get(d,False)):
            # Never synthesize one bar by mixing fields from different responses.
            primary.loc[d,list(PRICE_FIELDS)]=retry.loc[d,list(PRICE_FIELDS)]
            added+=1
    return primary.sort_index(),added

def forward(root,now):
    import pandas as pd
    import yfinance as yf
    root=Path(root);cal=xc.get_calendar("XTKS")
    day=now.astimezone(JST).date()
    cutoff=(day-timedelta(days=1)).isoformat()
    path=root/"forward/performance.json"
    old=read(path) if path.exists() else {}
    frozen={r["id"]:r for r in old.get("results",[]) if r["status"] in ("closed","quarantined_split")}
    cohorts=[read(p) for p in sorted((root/"forward/snapshots").glob("*.json"))]
    signals=[]
    for c in cohorts:
        for x in c["rows"]:
            signals.append(dict(id=c["asof"]+":"+x["code"],signal_date=c["signal_date"],
                source_session=c["asof"],regime=c["regime"],**x))
    if len({s["id"] for s in signals})!=len(signals): raise ValueError("duplicate signal")
    results=[];active=defaultdict(list);required={}
    for s in signals:
        if s["id"] in frozen:
            v=frozen[s["id"]]
            if any(v.get(k)!=val for k,val in s.items()): raise ValueError("frozen signal mutated")
            results.append(v)
        else:
            dates=([str(x.date()) for x in cal.sessions_in_range(s["signal_date"],cutoff)
                    if str(x.date())>s["signal_date"]][:10] if s["signal_date"]<cutoff else [])
            if not dates:
                results.append(dict(s,status="pending"))
            else:
                required[s["id"]]=dates
                active[s["code"]].append(s)
    codes=sorted(active)
    recovery=dict(attempted=0,recovered_sessions=0,failed=0,budget_exhausted=0)
    for i in range(0,len(codes),40):
        batch=codes[i:i+40]
        start=min(s["signal_date"] for c in batch for s in active[c])
        try:
            h=yf.download([c+".T" for c in batch],start=start,end=day.isoformat(),
                          auto_adjust=False,actions=True,group_by="ticker",threads=4,progress=False,timeout=25)
        except Exception: h=pd.DataFrame()
        for code in batch:
            try:
                if isinstance(h.columns,pd.MultiIndex):
                    raw=h[code+".T"] if code+".T" in h.columns.get_level_values(0) else pd.DataFrame()
                else:
                    raw=h if len(batch)==1 else pd.DataFrame()
                f=normalized_price_frame(raw)
                days=sorted({d for s in active[code] for d in required[s["id"]]})
                if missing_price_sessions(f,days):
                    if recovery["attempted"]<MAX_PRICE_RETRIES:
                        recovery["attempted"]+=1
                        try:
                            retry=yf.Ticker(code+".T").history(
                                start=min(s["signal_date"] for s in active[code]),
                                end=day.isoformat(),auto_adjust=False,actions=True,
                                repair=False,timeout=15)
                        except Exception:
                            recovery["failed"]+=1
                        else:
                            try:
                                f,added=repair_price_sessions(f,retry,days)
                            except ValueError:
                                recovery["failed"]+=1
                                raise
                            recovery["recovered_sessions"]+=added
                            if not added: recovery["failed"]+=1
                    else:
                        recovery["budget_exhausted"]+=1
                valid=complete_price_rows(f)
                for s in active[code]:
                    dates=required[s["id"]]
                    if any(not bool(valid.get(pd.Timestamp(d),False)) for d in dates):
                        results.append(dict(s,status="data_error",reason="missing_or_invalid_sessions"));continue
                    segment=f.loc[[pd.Timestamp(d) for d in dates]]
                    if (segment["Stock Splits"]!=0).any():
                        results.append(dict(s,status="quarantined_split"));continue
                    bars=[dict(date=str(t.date()),open=float(r.Open),high=float(r.High),low=float(r.Low),close=float(r.Close)) for t,r in segment.iterrows()]
                    results.append(dict(s,**trial(s,bars)))
            except Exception as e:
                ids={s["id"] for s in active[code]}
                results=[r for r in results if r["id"] not in ids]
                results.extend(dict(s,status="data_error",reason=str(e)[:160]) for s in active[code])
    x=dict(version=VERSION,asof=day.isoformat(),price_cutoff=cutoff,cohorts=len(cohorts),
           signal_count=len(signals),status_counts=dict(Counter(r["status"] for r in results)),
           groups=group_report(results),results=results,price_recovery=recovery,
           limitations=["Prospective only; next calendar day or later session, 20bps price-return comparison.",
            "Daily cohorts can overlap and are correlated; not portfolio NAV or independent samples.",
            "Analyst coverage is partial; Kabu-oji excluded from independent overlap count.",
            "No return-based threshold fitting or portfolio drawdown claim; dividends excluded."])
    write(path,x);return x

def run_cycle(root,now):
    """Never manufacture a partial cohort; continue tracking previously frozen cohorts."""
    try:
        c=capture(root,now)
        capture_status=dict(status="CAPTURED_OR_EXISTING",source_session=c["asof"],
            captured_at=c["captured_at"],method_counts=c["method_counts"],unique_codes=len(c["rows"]))
    except CaptureDeferred as exc:
        capture_status=dict(status="DEFERRED_SOURCE",source_session=expected_session(now),reason=str(exc))
    x=forward(root,now)
    x["capture_status"]=capture_status
    write(Path(root)/"forward/performance.json",x)
    return x

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");a=p.parse_args()
    x=run_cycle(a.root,datetime.now(JST))
    print(json.dumps(dict(capture_status=x["capture_status"],signals=x["signal_count"],
        status_counts=x["status_counts"],price_recovery=x.get("price_recovery")),ensure_ascii=False))
