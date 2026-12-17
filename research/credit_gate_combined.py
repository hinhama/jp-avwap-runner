"""Research only: open-to-open index exposure, not actual margin account.
Proxy inputs; weights fraction of A exposure, NOT portfolio leverage.
Equal-mean exposure is an ex-post diagnostic, not a tradable rule.
Funding scenario charges all exposure at a hypothetical annual rate.
"""
import pandas as pd
import numpy as np

def summarize(part, x, funding):
    turnover=x.diff().abs()
    turnover.iloc[0]=abs(x.iloc[0])
    # Rebalance at stated open; cost is 20bp one-way on exposure changes.
    pnl=x*part.ret-.002*turnover-x*funding*part.days/365
    equity=(1+pnl).cumprod()
    dd=equity/equity.cummax().clip(lower=1)-1
    return dict(n=len(part), mean_exposure=x.mean(),
                total_return=equity.iloc[-1]-1,max_drawdown=dd.min(),
                annual_vol=pnl.std()*np.sqrt(245),turnover=turnover.sum())

def main():
    d=pd.read_csv("credit_gate_v11_proxy.csv",parse_dates=["date"]).sort_values("date")
    s=pd.read_csv("bottom_hunter_scored.csv",parse_dates=["date"]).sort_values("date")
    if d.date.duplicated().any() or s.date.duplicated().any():
        raise ValueError("Duplicate Japanese dates")
    # Exact previous available Japanese source session, never older score fallback.
    d["signal_date"]=d.date.shift()
    s=s[["date","reduced_score"]].rename(columns={"date":"signal_date"})
    d=d.merge(s,on="signal_date",how="left",validate="many_to_one")
    valid=np.isfinite(d.open)&d.open.gt(0)
    if not valid.any():
        raise ValueError("No valid opening prices")
    # Remove unavailable tails only; fail rather than silently bridge interior gaps.
    indices=np.flatnonzero(valid.to_numpy())
    d=d.iloc[indices[0]:indices[-1]+1].copy()
    if not (np.isfinite(d.open)&d.open.gt(0)).all():
        raise ValueError("Interior price gaps: cannot simulate continuous exposure")
    d["ret"]=d.open.shift(-1)/d.open-1
    d["exit_date"]=d.date.shift(-1)
    d["days"]=(d.exit_date-d.date).dt.days
    d=d.iloc[:-1].copy()
    if not np.isfinite(d.ret).all() or (d.days<=0).any():
        raise ValueError("Invalid return intervals")
    print("Observed source session range",d.date.min().date(),d.exit_date.max().date(),
          "missing bottom scores",int(d.reduced_score.isna().sum()),
          "missing proxy grade",int(d.grade.isna().sum()))
    d["period"]=np.where(d.date<pd.Timestamp("2020-01-01"),"development","holdout")
    d=d[~((d.period=="development")&(d.exit_date>=pd.Timestamp("2020-01-01")))]
    gate=d.grade.map({"A":1.0,"B":2/3,"C":1/3}).fillna(0)
    weights=[]
    prev=0.
    for g,w,score in zip(d.grade,gate,d.reduced_score):
        if g=="B" and (pd.isna(score) or score<5):
            w=min(w,prev)
        elif g=="C":
            w=min(w,prev)
        weights.append(w)
        prev=w
    combined=pd.Series(weights,index=d.index)
    rows=[]
    for period,part in d.groupby("period"):
        g=gate.loc[part.index]
        b=combined.loc[part.index]
        strategies={"full_exposure":pd.Series(1.,index=part.index),
                    "fixed_two_thirds":pd.Series(2/3,index=part.index),
                    "gate_scaled":g,"gate_bottom":b,
                    "equal_mean_gate_ex_post":pd.Series(g.mean(),index=part.index),
                    "equal_mean_bottom_ex_post":pd.Series(b.mean(),index=part.index)}
        for funding in (0.,.03):
            for label,x in strategies.items():
                rows.append(dict(period=period,strategy=label,funding=funding,
                                 **summarize(part,x,funding)))
    out=pd.DataFrame(rows)
    out.to_csv("credit_gate_combined_summary.csv",index=False)
    print("PROXY EXPOSURE RESEARCH ONLY; equal_mean is ex-post, not tradeable")
    print("Funding scenarios: 0 and hypothetical 3% on entire exposure; not actual costs")
    print(out.to_string(index=False))

if __name__=="__main__":main()
