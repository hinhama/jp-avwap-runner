"""Research proxy only: Brent futures daily close != ICE settlement;
Yahoo USDJPY daily close != BOJ 17:00 JST. No BOJ policy-event component.
US-labelled observations strictly prior to Japanese decision date.
Overlapping returns are descriptive, not independent trade observations.
"""
import pandas as pd
import numpy as np
from bottom_hunter_data import download
from credit_gate_v11_candidate import assess, advance

def main():
    start="2007-01-01"
    # Exclude current calendar date; completed Japanese sessions only.
    end=str(pd.Timestamp.now(tz="Asia/Tokyo").date())
    jp=download("^N225",start,end)
    sp=download("^GSPC",start,end)
    br=download("BZ=F",start,end)
    bond=download("^TNX",start,end)
    fx=download("JPY=X",start,end)
    d=jp[["Open","Close"]].rename(columns=str.lower).rename_axis("date").reset_index()
    for name,s in {
        "sp_close":sp.Close,"sp_sma200":sp.Close.rolling(200).mean(),
        "sp_high60":sp.Close.rolling(60).max(),"brent":br.Close,
        "us10y":bond.Close,"fx_return5":fx.Close/fx.Close.shift(5)-1
    }.items():
        u=s.rename(name).rename_axis("source_date").reset_index()
        d=pd.merge_asof(d,u,left_on="date",right_on="source_date",direction="backward",
                        allow_exact_matches=False,tolerance=pd.Timedelta(days=4))
        d=d.rename(columns={"source_date":name+"_date"})
    raw=[]
    grade=[]
    previous=None
    streak=[]
    for r in d.itertuples(index=False):
        result=assess(r.brent,r.us10y,r.sp_close,r.sp_sma200,r.sp_high60,r.fx_return5)
        g=result["raw_grade"]
        raw.append(g)
        if g is None:
            streak=[]
            grade.append(None)
            previous=None
            continue
        streak.append(g)
        # Start conservatively after missing data. A promotion requires
        # new consecutive observations, not an old grade from before a gap.
        previous=advance(previous or "C",streak)
        grade.append(previous)
    d["raw"]=raw
    d["grade"]=grade
    d["ret10"]=d.close.shift(-9)/d.open-1-.002
    d["exit_date"]=d.date.shift(-9)
    d["period"]=np.where(d.date<pd.Timestamp("2020-01-01"),"development","holdout")
    valid=d[d.exit_date.notna()&d.ret10.notna()&
        ~((d.period=="development")&(d.exit_date>=pd.Timestamp("2020-01-01")))]
    print("PROXY RESEARCH ONLY; no formal grade")
    print("coverage",d.grade.notna().sum(),"/",len(d))
    print(valid.groupby(["period","grade"]).agg(n=("ret10","size"),
        mean10=("ret10","mean"),win10=("ret10",lambda x:(x>0).mean()),
        worst10=("ret10","min")).to_string())
    d.to_csv("credit_gate_v11_proxy.csv",index=False)
if __name__=="__main__": main()
