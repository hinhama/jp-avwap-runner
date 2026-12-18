"""Cross-sectional replication of daily swing AVWAP reclaim, research only.
55 new long-listed tickers selected before this run, excluding original 12.
Not a historical point-in-time universe; same historical macro dates;
no delisted stocks, no formal v1.0 source or trading authorization.
Per-date coverage >=90% of prespecified names; missing rows not filled.
"""
import math
import numpy as np
import pandas as pd
from credit_gate_stock_reversal import flags
from credit_gate_swing import TICKERS as ORIGINAL, SPLIT, HORIZON

NEW=tuple(c+".T" for c in """1332 1605 1801 1802 1925 1928 2002 2502 2503 2801
2802 3382 3402 3405 3407 4005 4063 4183 4452 4503 4519 4523 4568 4901 4911
5108 5201 5333 5401 5713 5802 5901 6301 6326 6367 6503 6861 6954 6981
7011 7012 7270 7733 7751 7974 8001 8002 8267 8604 8766 9020 9022 9101 9501 9503""".split())
MIN_REQUIRED=math.ceil(.9*len(NEW))

def get_prices(start,end):
    import yfinance as yf
    from bottom_hunter_data import download
    assert len(NEW)==55 and len(set(NEW))==len(NEW) and not set(NEW)&set(ORIGINAL)
    out={}
    required=["Open","High","Low","Close","Volume"]
    for pos in range(0,len(NEW),11):
        group=list(NEW[pos:pos+11])
        bulk=yf.download(group,start=start,end=end,auto_adjust=False,group_by="ticker",threads=4,progress=False)
        for ticker in group:
            x=bulk[ticker].copy() if isinstance(bulk.columns,pd.MultiIndex) and ticker in bulk.columns.get_level_values(0) else pd.DataFrame()
            if x.empty or not set(required).issubset(x.columns) or not x[required].notna().all(axis=1).any():
                try:
                    x=download(ticker,start,end)
                except Exception as exc:
                    print("SOURCE_MISSING",ticker,type(exc).__name__)
                    continue
            if not set(required).issubset(x.columns):
                print("SOURCE_MISSING",ticker,"required_columns")
                continue
            x.index=pd.to_datetime(x.index).tz_localize(None).normalize()
            if x.index.duplicated().any():
                raise ValueError("Duplicate prices "+ticker)
            out[ticker]=x.sort_index()
            print("SOURCE",ticker,"valid_rows",int(x[required].notna().all(axis=1).sum()))
    if len(out)<MIN_REQUIRED:
        raise RuntimeError("Insufficient fetched names")
    return out

def build(g,prices,min_required=MIN_REQUIRED):
    if g.date.duplicated().any(): raise ValueError("Duplicate index dates")
    g=g.sort_values("date").reset_index(drop=True)
    valid=np.isfinite(g.open)&np.isfinite(g.close)&g.open.gt(0)&g.close.gt(0)
    if not valid.any(): raise ValueError("No index")
    g=g.iloc[:np.flatnonzero(valid.to_numpy())[-1]+1].copy()
    if not valid.iloc[:len(g)].all(): raise ValueError("Missing interior index OHLC")
    g["prev_grade"]=g.grade.shift()
    dates=pd.DatetimeIndex(g.date)
    aligned={k:v.reindex(dates) for k,v in prices.items()}
    records=[]; cov=[]
    for i,r in g.iterrows():
        if r.grade!="B" or i+HORIZON>len(g): continue
        end=dates[i+HORIZON-1]
        if r.date<SPLIT<=end: continue
        period="development" if r.date<SPLIT else "holdout"
        c_to_b=r.prev_grade=="C"
        day=[]; signal_valid=0
        cost=.002+.03*((end-r.date).days+1)/365
        for ticker,x in aligned.items():
            f=flags(x,g.close,i)
            if f is None: continue
            signal_valid+=1
            w=x.iloc[i:i+HORIZON]
            z=w[["Open","Low","Close"]].to_numpy()
            if not np.isfinite(z).all() or not (z>0).all(): continue
            entry=w.Open.iloc[0]
            day.append(dict(date=r.date,period=period,c_to_b=c_to_b,ticker=ticker,
                net10=w.Close.iloc[-1]/entry-1-cost,mae=w.Low.min()/entry-1,**f))
        cov.append(dict(date=r.date,period=period,c_to_b=c_to_b,signal_valid=signal_valid,
                        complete=len(day),accepted=len(day)>=min_required))
        if len(day)>=min_required: records.extend(day)
    return pd.DataFrame(records),pd.DataFrame(cov)

def block_interval(excess):
    # Date-weighted cluster bootstrap; approximate 60-calendar-day blocks.
    # Diagnostic only: crossing block boundaries and repeated historical dates
    # can still induce dependence; not an independent out-of-time confirmation.
    if excess.empty: return (0,np.nan,np.nan)
    dates=pd.DatetimeIndex(excess.index)
    block=(dates-pd.Timestamp("2000-01-01")).days//60
    clusters=[x.to_numpy() for _,x in excess.groupby(block)]
    n=len(clusters)
    if n<5: return (n,np.nan,np.nan)
    rng=np.random.default_rng(631)
    vals=[np.concatenate([clusters[j] for j in rng.integers(n,size=n)]).mean() for _ in range(2000)]
    return (n,*np.quantile(vals,[.025,.975]))

def summary(events):
    rows=[]
    for period,part in events.groupby("period"):
        for name,b in (("B_all",part),("C_to_B",part[part.c_to_b])):
            if b.empty: continue
            base=b.groupby("date").net10.mean()
            selected=b[b.reclaim]
            daily=selected.groupby("date").agg(net=("net10","mean"),mae=("mae","mean"))
            excess=daily.net-base.reindex(daily.index)
            non=b[~b.reclaim].groupby("date").net10.mean()
            delta_unselected=(daily.net-non.reindex(daily.index)).dropna()
            blocks,lo,hi=block_interval(excess)
            rows.append(dict(period=period,sample=name,eligible_dates=len(base),traded_dates=len(daily),
                        stock_entries=len(selected),avg_net10=daily.net.mean(),
                        matched_all=base.reindex(daily.index).mean(),excess=excess.mean(),
                        excess_vs_unselected=delta_unselected.mean(),basket_win=(daily.net>0).mean(),
                        avg_stock_mae=daily.mae.mean(),blocks=blocks,block_ci_lo=lo,block_ci_hi=hi))
    return pd.DataFrame(rows)

def main():
    g=pd.read_csv("credit_gate_v11_proxy.csv",parse_dates=["date"])
    start=str(g.date.min().date())
    end=str((g.date.max()+pd.Timedelta(days=1)).date())
    prices=get_prices(start,end)
    events,cov=build(g,prices)
    if events.empty: raise RuntimeError("No event dates meet coverage")
    print("REPLICATION: new symbols",len(NEW),"fetched",len(prices),
          "minimum/date",MIN_REQUIRED,"exclude original",len(ORIGINAL))
    print("UNIVERSE",",".join(NEW))
    print("COVERAGE",cov.groupby("period").agg(possible=("accepted","size"),accepted=("accepted","sum"),
          min_available=("complete","min"),mean_available=("complete","mean"),
          missing_future=("signal_valid",lambda x:int(x.sum()-cov.loc[x.index,"complete"].sum()))).to_string())
    out=summary(events)
    print("REPLICATION RESULTS: primary C_to_B reclaim; same-date matched all; 60d block diagnostic")
    print(out.to_string(index=False))
    events.to_csv("credit_gate_avwap_replication_events.csv",index=False)
    cov.to_csv("credit_gate_avwap_replication_coverage.csv",index=False)
    out.to_csv("credit_gate_avwap_replication_summary.csv",index=False)

if __name__=="__main__": main()
