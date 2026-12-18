"""Exploratory individual-stock reversal filters on proxy B mornings.
Fixed large-cap survivor basket; not formal v1.0 or production authorization.
All signals use the exact preceding JP session. AVWAP is daily typical-price
times volume, anchored at latest lowest low of prior 20 sessions; not intraday
true VWAP or existing Y/E/S gate. Price-only returns, 20bp round-trip plus
hypothetical 3% annual funding. 10-day outcomes, not portfolio or stop exits.
"""
import numpy as np
import pandas as pd
from credit_gate_swing import TICKERS, SPLIT, HORIZON

def flags(x,index_close,i):
    # i is entry session; signal at j=i-1. No future rows read.
    j=i-1
    if j<20:
        return None
    window=x.iloc[j-20:j+1]
    z=window[["High","Low","Close","Volume"]].to_numpy()
    if not np.isfinite(z).all() or not (z>0).all():
        return None
    ix=index_close.iloc[j-5:j+1].to_numpy()
    if len(ix)!=6 or not np.isfinite(ix).all() or not (ix>0).all():
        return None
    lows=window.Low.to_numpy()
    higher=bool(lows[-1]>lows[-2]>lows[-3])
    close=window.Close.to_numpy()
    rs=bool(close[-1]/close[-6]>ix[-1]/ix[0])
    # Anchor chosen using only sessions before signal, including most recent
    # of tied minima. Recompute both yesterday and today from same anchor.
    anchor=int(np.flatnonzero(lows[:-1]==lows[:-1].min())[-1])
    t=window.iloc[anchor:]
    typ=(t.High+t.Low+t.Close)/3
    w=t.Volume
    avwap=float((typ*w).sum()/w.sum())
    prev=float((typ.iloc[:-1]*w.iloc[:-1]).sum()/w.iloc[:-1].sum())
    above=bool(close[-1]>avwap)
    reclaim=bool(close[-2]<=prev and above)
    return dict(higher=higher,rs=rs,reclaim=reclaim,above=above,
                score=int(higher)+int(rs)+int(reclaim))

def build(g,prices):
    if g.date.duplicated().any():
        raise ValueError("Duplicate index sessions")
    g=g.sort_values("date").reset_index(drop=True)
    good=np.isfinite(g.open)&np.isfinite(g.close)&g.open.gt(0)&g.close.gt(0)
    if not good.any(): raise ValueError("No valid index")
    g=g.iloc[:np.flatnonzero(good.to_numpy())[-1]+1].copy()
    if not good.iloc[:len(g)].all(): raise ValueError("Index interior missing")
    g["previous"]=g.grade.shift()
    dates=pd.DatetimeIndex(g.date)
    aligned={k:v.reindex(dates) for k,v in prices.items()}
    records=[]; possible={}
    for i,r in g.iterrows():
        if r.grade!="B" or i+HORIZON>len(g):
            continue
        exit_date=dates[i+HORIZON-1]
        if r.date<SPLIT<=exit_date: continue
        period="development" if r.date<SPLIT else "holdout"
        possible[period]=possible.get(period,0)+1
        cost=.002+.03*((exit_date-r.date).days+1)/365
        day=[]
        for ticker,x in aligned.items():
            f=flags(x,g.close,i)
            trade=x.iloc[i:i+HORIZON]
            z=trade[["Open","Low","Close"]].to_numpy()
            if f is None or not np.isfinite(z).all() or not (z>0).all():
                break
            entry=trade.Open.iloc[0]
            day.append(dict(date=r.date,period=period,c_to_b=r.previous=="C",
                ticker=ticker,net10=trade.Close.iloc[-1]/entry-1-cost,
                mae=trade.Low.min()/entry-1,**f))
        # Keep complete same-date basket for fair matched comparisons only.
        if len(day)==len(aligned):
            records.extend(day)
    return pd.DataFrame(records),possible

def summarize(events):
    rows=[]
    for period,part in events.groupby("period"):
        for sample,b in (("B_all",part),("C_to_B",part[part.c_to_b])):
            if b.empty: continue
            base=b.groupby("date").net10.mean()
            masks={"all":b.score.ge(0),"higher_lows":b.higher,"relative_strength":b.rs,
                   "AVWAP_above":b.above,"AVWAP_reclaim":b.reclaim,
                   "score_ge2":b.score.ge(2),"score_3":b.score.eq(3)}
            for label,m in masks.items():
                x=b[m]
                daily=x.groupby("date").agg(net=("net10","mean"),mae=("mae","mean"))
                excess=daily.net-base.reindex(daily.index)
                rows.append(dict(period=period,sample=sample,filter=label,
                    eligible_dates=len(base),traded_dates=len(daily),stock_entries=len(x),
                    mean_net10=daily.net.mean(),mean_matched_all=base.reindex(daily.index).mean(),
                    mean_excess=excess.mean(),basket_win=(daily.net>0).mean(),
                    mean_stock_mae=daily.mae.mean()))
    return pd.DataFrame(rows)

def main():
    from bottom_hunter_data import download
    g=pd.read_csv("credit_gate_v11_proxy.csv",parse_dates=["date"])
    start=str(g.date.min().date())
    end=str((g.date.max()+pd.Timedelta(days=1)).date())
    prices={ticker:download(ticker,start,end) for ticker in TICKERS}
    events,possible=build(g,prices)
    if events.empty: raise RuntimeError("No complete basket entry windows")
    out=summarize(events)
    print("RESEARCH ONLY: 12 fixed long-listed stocks; same-date basket benchmark")
    print("Possible B dates",possible,"valid",events.groupby("period").date.nunique().to_dict())
    print("MAIN: stock score >=2; remaining filters diagnostic; overlapping outcomes")
    print(out.to_string(index=False))
    events.to_csv("credit_gate_stock_reversal_events.csv",index=False)
    out.to_csv("credit_gate_stock_reversal_summary.csv",index=False)

if __name__=="__main__": main()
