"""Research only. Open-to-open index exposure, not actual margin account.
Proxy macro inputs and no financing; weights are fractions of A exposure,
not percentages of capital. Missing gate or bottom score cannot authorize.
"""
import pandas as pd
import numpy as np

def main():
    d=pd.read_csv("credit_gate_v11_proxy.csv",parse_dates=["date"]).sort_values("date")
    s=pd.read_csv("bottom_hunter_scored.csv",parse_dates=["date"]).sort_values("date")
    # On a decision morning, use strictly preceding JP signal session.
    s=s[["date","reduced_score"]].rename(columns={"date":"signal_date"})
    d=pd.merge_asof(d,s,left_on="date",right_on="signal_date",direction="backward",
                    allow_exact_matches=False,tolerance=pd.Timedelta(days=7))
    d["ret"]=d.open.shift(-1)/d.open-1
    d["exit_date"]=d.date.shift(-1)
    # Missing prices break the series rather than filling returns.
    d=d[d.ret.notna()&np.isfinite(d.ret)&d.open.gt(0)].copy()
    d["period"]=np.where(d.date<pd.Timestamp("2020-01-01"),"development","holdout")
    d=d[~((d.period=="development")&(d.exit_date>=pd.Timestamp("2020-01-01")))]
    # Compare fixed exposure with risk scaling and one proposed entry policy.
    gate=d.grade.map({"A":1.0,"B":2/3,"C":1/3}).fillna(0)
    combined=gate.copy()
    # Existing C exposure is represented by its reduced target, not new buying.
    # In B, permit increases only with >=5; immediate reductions always apply.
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
    strategies={"full_exposure":pd.Series(1.,index=d.index),"gate_scaled":gate,"gate_bottom":combined}
    rows=[]
    for period,part in d.groupby("period"):
        for label,w in strategies.items():
            x=w.loc[part.index]
            # 20 bp one-way turnover; no cost charged on unchanged holdings.
            turnover=x.diff().abs()
            turnover.iloc[0]=abs(x.iloc[0])
            pnl=x*part.ret-.002*turnover
            equity=(1+pnl).cumprod()
            dd=equity/equity.cummax().clip(lower=1)-1
            rows.append(dict(period=period,strategy=label,n=len(part),mean_exposure=x.mean(),
                  total_return=equity.iloc[-1]-1,max_drawdown=dd.min(),
                  annual_vol=pnl.std()*np.sqrt(245),turnover=turnover.sum()))
    out=pd.DataFrame(rows)
    out.to_csv("credit_gate_combined_summary.csv",index=False)
    print("PROXY EXPOSURE RESEARCH ONLY")
    print(out.to_string(index=False))
if __name__=="__main__":main()
