"""Second-stage raw-price and earnings-date review. No order permission."""
import argparse,json,math
from collections import Counter
from datetime import datetime,date,timedelta
from pathlib import Path
import pandas as pd
import exchange_calendars as xc
from final_candidate_daily import plan
from screening_readiness_manifest import expected_session,JST

VERSION="EXECUTION_REVIEW_V1"
RAW_COLUMNS=["Open","High","Low","Close","Volume","Stock Splits","Dividends"]
RETRYABLE_RAW_ERRORS={"missing_raw_fields","missing_raw_sessions","empty_raw_response"}
MAX_SINGLE_RETRIES=8
def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def number(x):
    try:
        y=float(x)
        return y if math.isfinite(y) else None
    except (ValueError,TypeError): return None

def raw_features(frame,asof,reference):
    if frame.empty:raise ValueError('empty_raw_response')
    if frame.columns.has_duplicates:raise ValueError('duplicate_raw_fields')
    h=frame.copy();ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)]
    cols=RAW_COLUMNS
    cal=xc.get_calendar("XTKS")
    sessions=pd.DatetimeIndex(cal.sessions_in_range(pd.Timestamp(asof)-pd.Timedelta(days=90),asof))[-35:]
    if sessions.tz is not None: sessions=sessions.tz_localize(None)
    h=h.loc[h.index.isin(sessions)]
    if h.index.has_duplicates:raise ValueError("duplicate_raw_sessions")
    if "Stock Splits" in h and (h["Stock Splits"].dropna()!=0).any():
        raise ValueError("recent_split_quarantine")
    if "Close" in h and pd.Timestamp(asof) in h.index:
        observed=number(h.loc[pd.Timestamp(asof),"Close"])
        ref=number(reference)
        if observed is not None and (ref is None or ref<=0 or abs(observed/ref-1)>.005):
            raise ValueError("raw_vs_screen_close_mismatch")
    if any(k not in h for k in cols):raise ValueError("missing_raw_fields")
    h=h[cols].dropna()
    if len(sessions)<35 or not sessions.isin(h.index).all():
        raise ValueError("missing_raw_sessions")
    h=h.loc[sessions]
    if not h.apply(lambda s:s.map(math.isfinite)).all().all():raise ValueError("nonfinite_raw_bar")
    o,hi,lo,c,v=(h[k] for k in cols[:5])
    if ((lo<=0)|(lo>o)|(lo>c)|(hi<o)|(hi<c)|(v<0)).any():raise ValueError("invalid_raw_bar")
    close=float(c.iloc[-1])
    if number(reference) is None or reference<=0 or abs(close/reference-1)>.005:
        raise ValueError("raw_vs_screen_close_mismatch")
    tr=pd.concat([hi-lo,(hi-c.shift()).abs(),(lo-c.shift()).abs()],axis=1).max(axis=1)
    return dict(close=close,atr14=float(tr.tail(14).mean()),prior10_low=float(lo.iloc[-11:-1].min()),
        prior20_high=float(hi.iloc[-21:-1].max()),ma={"25":float(c.tail(25).mean())},
        turnover20=float((v*c).tail(20).mean()),price_basis="VENDOR_RAW_OHLC",
        dividend_events_35_sessions=int((h.Dividends>0).sum()))

def earnings(calendar,asof,observed):
    """Vendor date/window only. Unknown does not mean no scheduled earnings."""
    out=dict(status="UNKNOWN",source="Yahoo Finance calendar; not primary IR",dates=[],sessions_to_earliest=None)
    if not isinstance(calendar,dict):return out
    dates=calendar.get("Earnings Date")
    if not isinstance(dates,(list,tuple)):dates=[dates]
    day=date.fromisoformat(asof); today=observed.astimezone(JST).date()
    try:
        days=sorted(set(pd.Timestamp(v).date() for v in dates if v is not None and not pd.isna(v)))
    except (ValueError,TypeError):return out
    if not days or any(d<today or d<day or d>day+timedelta(days=180) for d in days):
        return out
    # At most two dates representing a vendor estimate window.
    if len(days)>2:return out
    cal=xc.get_calendar("XTKS")
    n=sum(str(s.date())>asof for s in cal.sessions_in_range(asof,days[0].isoformat()))
    out.update(dates=[d.isoformat() for d in days],sessions_to_earliest=n,
               status="NEAR_EARNINGS" if n<=10 else "VENDOR_DATE_OUTSIDE_10_SESSIONS")
    return out

def assess(r,raw,event,regime):
    lev,reason=plan(raw) if raw else (None,"raw_price_unavailable")
    status="DEFER_MARKET" if regime not in ("A","B") else (
        "WATCH_RAW_PRICE" if not raw or not lev else
        "WATCH_EARNINGS" if event["status"]!="VENDOR_DATE_OUTSIDE_10_SESSIONS" else
        "WATCH_AVWAP" if r["timing"]!="REVIEW_PRIMARY_AND_EXECUTION_PRICE" else
        "REVIEW_PRIMARY_IR_AND_BROKER_QUOTE")
    return dict(code=r["code"],name=r.get("name"),rank_score=r.get("score"),
        raw_price_status="VENDOR_RAW_ALIGNED" if raw else "UNAVAILABLE",
        raw_close=raw.get("close") if raw else None,raw_features=raw,raw_levels=lev,plan_blocker=reason,
        earnings=event,timing=status,buy_permission=False,
        broker_price_verified=False,official_earnings_verified=False)

def resolve_raw(frame,asof,reference,fetch_single):
    """One optional same-window retry, never for a quarantined price series."""
    try:
        return raw_features(frame,asof,reference),"BATCH",None,None
    except Exception as e:
        failure=str(e)[:160]
    if failure not in RETRYABLE_RAW_ERRORS:
        return None,"REJECTED",failure,None
    if fetch_single is None:
        return None,"RETRY_BUDGET_EXHAUSTED",failure,None
    try:
        return raw_features(fetch_single(),asof,reference),"SINGLE_RETRY",None,failure
    except Exception as e:
        return None,"SINGLE_RETRY_FAILED",str(e)[:160],failure

def run(root,now):
    import yfinance as yf
    root=Path(root); x=read(root/"final_candidates/latest.json"); m=read(root/"multi_screen/latest.json")
    asof=expected_session(now)
    if x["asof"]!=asof or m["asof"]!=asof or x["regime"]!=m["regime"]:
        raise ValueError("stale or mismatched candidate snapshots")
    # Evaluate every listed watch candidate; batch raw data; earnings calendar per code.
    rows=x["rows"];codes=[r["code"] for r in rows]
    if len(codes)!=x["watch_count"] or len(codes)!=len(set(codes)):raise ValueError("candidate count mismatch")
    raw={};errors={};intake={};batch_errors={};retry_count=0
    by_code={r["code"]:r for r in rows}
    start=(date.fromisoformat(asof)-timedelta(days=95)).isoformat()
    end=(date.fromisoformat(asof)+timedelta(days=2)).isoformat()
    for i in range(0,len(codes),20):
        batch=codes[i:i+20]
        try:
            h=yf.download([c+".T" for c in batch],start=start,end=end,auto_adjust=False,actions=True,
                group_by="ticker",threads=4,progress=False,timeout=20)
        except Exception:h=pd.DataFrame()
        for c in batch:
            ticker=c+".T"
            if isinstance(h.columns,pd.MultiIndex):
                f=h[ticker] if ticker in h.columns.get_level_values(0) else pd.DataFrame()
            else:
                f=h if len(batch)==1 else pd.DataFrame()
            def retry():
                nonlocal retry_count
                retry_count+=1
                return yf.Ticker(ticker).history(start=start,end=end,auto_adjust=False,actions=True,timeout=12)
            z,method,error,batch_error=resolve_raw(f,asof,by_code[c]["close"],retry if retry_count<MAX_SINGLE_RETRIES else None)
            intake[c]=method
            if z is not None:raw[c]=z
            if error is not None:errors[c]=error
            if batch_error is not None:batch_errors[c]=batch_error
    results=[]
    for r in rows:
        c=r["code"]
        try: ev=earnings(yf.Ticker(c+".T").calendar,asof,now)
        except Exception:ev=earnings({},asof,now)
        z=assess(r,raw.get(c),ev,x["regime"])
        z["raw_intake"]=intake[c]
        if c in errors:z["raw_error"]=errors[c]
        if c in batch_errors:z["raw_batch_error"]=batch_errors[c]
        results.append(z)
    # Keep original ranking; separately surface candidates whose raw plan exists.
    planned=[r for r in results if r["raw_levels"] is not None]
    return dict(version=VERSION,asof=asof,observed_at=now.astimezone(JST).isoformat(),regime=x["regime"],
                attempted=len(rows),raw_usable=len(raw),raw_plan_count=len(planned),
                raw_intake_counts=dict(Counter(intake.values())),raw_retry_attempted=retry_count,
                earnings_counts=dict(Counter(r["earnings"]["status"] for r in results)),
                timing_counts=dict(Counter(r["timing"] for r in results)),
                top5=results[:5],planned_top5=planned[:5],rows=results,
                buy_permission=False,limitations=["Raw OHLC vendor-aligned, not broker-confirmed prices or tick-rounded orders.",
                   "Vendor earnings calendar is not official IR; dates may be estimated or missing.",
                   "No primary evidence, credit exposure or order execution; no automatic buy authorization."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--output",required=True);a=p.parse_args()
    x=run(a.root,datetime.now(JST));f=Path(a.output);f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in x.items() if k not in ("rows","top5","planned_top5")},ensure_ascii=False))
