"""Fixed-basket Japanese swing experiment, research only.
Not point-in-time constituents: current long-listed survivors; no delisted stocks.
Yahoo price-only OHLC, proxy macro grades (v1.1 candidate), no formal authorization.
For each B morning, prior JP signal only; buy open, sell tenth JP close.
Round-trip 20bp and hypothetical 3% annual financing on full notional.
Fixed-horizon event tests, NOT a portfolio simulation or stop/downgrade execution.
"""
import numpy as np
import pandas as pd

TICKERS=("7203.T","7267.T","6501.T","6758.T","8058.T","8031.T",
         "8306.T","8316.T","9432.T","9433.T","4502.T","2914.T")
HORIZON=10
SPLIT=pd.Timestamp("2020-01-01")

def build_events(g,s,prices):
    if g.date.duplicated().any() or s.date.duplicated().any():
        raise ValueError("Duplicate JP session dates")
    g=g.sort_values("date").reset_index(drop=True)
    g["signal_date"]=g.date.shift()
    g=g.merge(s[["date","reduced_score"]].rename(columns={"date":"signal_date"}),
              on="signal_date",how="left",validate="many_to_one")
    # Exploratory: remember the last five strictly lagged JP daily scores.
    g["score_max5"]=g.reduced_score.rolling(5,min_periods=5).max()
    g["prev_grade"]=g.grade.shift()
    g["episode"]=g.grade.ne(g.prev_grade).cumsum()
    g["period"]=np.where(g.date<SPLIT,"development","holdout")
    valid_index=np.isfinite(g.open)&np.isfinite(g.close)&g.open.gt(0)&g.close.gt(0)
    # Only completed daily rows; never bridge missing internal index dates.
    if not valid_index.any():
        raise ValueError("No valid index sessions")
    last=np.flatnonzero(valid_index.to_numpy())[-1]
    g=g.iloc[:last+1].copy()
    if not valid_index.iloc[:last+1].all():
        raise ValueError("Missing interior index OHLC")
    calendar=pd.DatetimeIndex(g.date)
    # No substitute when a stock is missing a session.
    p={t:x[["Open","Low","Close"]].reindex(calendar) for t,x in prices.items()}
    rows=[]
    for i,r in g.iterrows():
        if r.grade!="B" or i+HORIZON>len(g):
            continue
        dates=calendar[i:i+HORIZON]
        end=dates[-1]
        if r.date<SPLIT<=end:
            continue
        returns=[]; mae=[]
        # Includes entry and exit calendar days, conservative funding proxy.
        cost=.002+.03*((end-r.date).days+1)/365
        for t,x in p.items():
            window=x.iloc[i:i+HORIZON]
            arr=window.to_numpy()
            if len(window)!=HORIZON or not np.isfinite(arr).all() or not (arr>0).all():
                break
            entry=window.Open.iloc[0]
            returns.append(window.Close.iloc[-1]/entry-1-cost)
            mae.append(window.Low.min()/entry-1)
        row=dict(date=r.date,period=r.period,episode=r.episode,prior=r.prev_grade,
                 row=i,score=r.reduced_score,score_max5=r.score_max5,exit_date=end,
                 valid=len(returns)==len(p),stocks=len(returns))
        if row["valid"]:
            row.update(net10=np.mean(returns),stock_win=np.mean(np.array(returns)>0),
                       avg_stock_mae=np.mean(mae))
        rows.append(row)
    return pd.DataFrame(rows),g

def report(events):
    rows=[]
    for period,group in events.groupby("period"):
        d=group[group.valid & group.score.notna()].copy()
        selectors={"B_all_scored":d.score.notna(),"B_0_to_3":d.score.le(3),
                   "B_4":d.score.eq(4),"B_5_plus":d.score.ge(5)}
        for label,mask in selectors.items():
            x=d[mask]
            rows.append(dict(period=period,group=label,dates=len(x),episodes=x.episode.nunique(),
                mean_net10=x.net10.mean(),basket_win=(x.net10>0).mean(),
                avg_stock_win=x.stock_win.mean(),avg_stock_mae=x.avg_stock_mae.mean()))
    return pd.DataFrame(rows)

def episode_report(events,g):
    rows=[]; coverage=[]
    for period,part in g[g.grade.eq("B")].groupby("period"):
        for ep,block in part.groupby("episode",sort=False):
            first=block.iloc[0]
            ready=block[block.reduced_score.ge(5)]
            base=events[events.date.eq(first.date)]
            if base.empty or not bool(base.valid.iloc[0]):
                continue
            first_b=base.iloc[0]
            origin="C_to_B" if first.prev_grade=="C" else "other_to_B"
            record=dict(period=period,episode=ep,origin=origin,entry=first.date,
                        eligible5=not ready.empty,matched=False)
            if not ready.empty:
                signal=ready.iloc[0]
                late=events[events.date.eq(signal.date)]
                if not late.empty and bool(late.valid.iloc[0]):
                    second=late.iloc[0]
                    record["matched"]=True
                    rows.append(dict(period=period,episode=ep,origin=origin,
                         first_date=first.date,ready_date=signal.date,
                         delay_sessions=int(second.row-first_b.row),
                         first_net10=first_b.net10,ready_net10=second.net10,
                         difference=second.net10-first_b.net10,
                         first_mae=first_b.avg_stock_mae,ready_mae=second.avg_stock_mae))
            coverage.append(record)
    pairs=pd.DataFrame(rows,columns=["period","episode","origin","first_date","ready_date",
          "delay_sessions","first_net10","ready_net10","difference","first_mae","ready_mae"])
    cov=pd.DataFrame(coverage,columns=["period","episode","origin","entry","eligible5","matched"])
    return pairs,cov

def recent_report(events):
    # First C-to-B session only: prior 5 scores are all known at decision time.
    d=events[events.prior.eq("C")&events.valid&events.score_max5.notna()]
    rows=[]
    for period,x in d.groupby("period"):
        masks={"all_C_to_B":x.score.notna(),"same_day_5":x.score.ge(5),
               "recent5_ge5":x.score_max5.ge(5),"recent5_eq4":x.score_max5.eq(4),
               "recent5_le3":x.score_max5.le(3)}
        for label,mask in masks.items():
            a=x[mask]
            rows.append(dict(period=period,group=label,dates=len(a),
                mean_net10=a.net10.mean(),basket_win=(a.net10>0).mean(),
                avg_stock_mae=a.avg_stock_mae.mean()))
    return pd.DataFrame(rows)

def main():
    from bottom_hunter_data import download
    g=pd.read_csv("credit_gate_v11_proxy.csv",parse_dates=["date"])
    s=pd.read_csv("bottom_hunter_scored.csv",parse_dates=["date"])
    start=str(g.date.min().date())
    end=str((g.date.max()+pd.Timedelta(days=1)).date())
    prices={t:download(t,start,end) for t in TICKERS}
    events,g=build_events(g,s,prices)
    if events.empty or not events.valid.any():
        raise RuntimeError("No evaluable B dates")
    summary=report(events)
    pairs,cov=episode_report(events,g)
    events.to_csv("credit_gate_swing_events.csv",index=False)
    summary.to_csv("credit_gate_swing_summary.csv",index=False)
    pairs.to_csv("credit_gate_swing_pairs.csv",index=False)
    cov.to_csv("credit_gate_swing_coverage.csv",index=False)
    print("EXPLORATORY: first C-to-B entry and maximum of last five lagged daily scores")
    print(recent_report(events).to_string(index=False))
    print("RESEARCH ONLY; fixed current-survivor basket",",".join(TICKERS))
    print("Complete basket required; B dates with valid windows / possible")
    print(events.groupby("period").valid.agg(["sum","size"]).to_string())
    print("Date-level descriptive results; overlapping horizons, not independent trials")
    print(summary.to_string(index=False))
    print("First B vs first 5+ during same B episode; fixed 10 sessions from respective entries")
    print(cov.groupby(["period","origin"]).agg(episodes=("episode","size"),
          signal5=("eligible5","sum"),matched=("matched","sum")).to_string())
    if pairs.empty:
        print("No matched episodes; cannot evaluate delayed entry")
    else:
        print(pairs.groupby(["period","origin"]).agg(n=("episode","size"),
              delay=("delay_sessions","mean"),first_net10=("first_net10","mean"),
              ready_net10=("ready_net10","mean"),difference=("difference","mean"),
              first_mae=("first_mae","mean"),ready_mae=("ready_mae","mean")).to_string())
        print("Matched holdout rows")
        print(pairs[pairs.period.eq("holdout")].to_string(index=False))

if __name__=="__main__":
    main()
