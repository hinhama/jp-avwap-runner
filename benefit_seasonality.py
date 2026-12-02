import argparse
from pathlib import Path
import re
import pandas as pd
import yfinance as yf

def prices(ticker):
    d=yf.download(ticker,start="2016-10-01",end="2026-01-01",auto_adjust=False,progress=False)
    if isinstance(d.columns,pd.MultiIndex): d.columns=d.columns.get_level_values(0)
    return d.dropna(subset=["Close"]).sort_index()

def universe():
    # Current universe only; historical benefit eligibility is not established.
    tables=pd.read_html("https://www.invest-jp.net/yuutai")
    for t in tables:
        if "コード" in t.columns and "銘柄名" in t.columns:
            u=t.rename(columns={"コード":"code","銘柄名":"name"})[["code","name"]].copy()
            u.code=u.code.astype(str).str.strip()
            u=u[u.code.str.fullmatch(r"[0-9]{3}[0-9A-Z]")].drop_duplicates("code")
            if len(u)>=150: return u
    raise RuntimeError("December universe source unavailable or incomplete")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--universe",default="auto")
    p.add_argument("--out",default="benefit_results")
    a=p.parse_args()
    u=universe() if a.universe=="auto" else pd.read_csv(a.universe,dtype={"code":str})
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    u.to_csv(out/"universe.csv",index=False)
    b=prices("1306.T")
    rows,errors=[],[]
    for code in u.code:
        try:
            d=prices(code+".T")
            for year in range(2016,2026):
                cal=b.loc[str(year)+"-10":str(year)+"-12"]
                dec=cal[cal.index.month==12]
                # Japan changed T+3 to T+2 in July 2019.
                rights=dec.index[-(4 if year<2019 else 3)]
                for label,month,day in [("Oct",10,1),("Nov",11,1),("Nov15",11,15),("Dec",12,1)]:
                    entry=cal.index[(cal.index.month==month)&(cal.index.day>=day)][0]
                    for lag in (10,5,1,0):
                        exit=cal.index[cal.index.get_loc(rights)-lag]
                        if exit<=entry: continue
                        w=d.reindex(cal.loc[entry:exit].index)
                        if w[["Close","Low"]].isna().any().any():
                            errors.append((code,year,label,lag,"missing sessions")); continue
                        start=float(w.Close.iloc[0])
                        ret=100*(float(w.Close.iloc[-1])/start-1)-0.2
                        br=100*(float(b.loc[exit,"Close"])/float(b.loc[entry,"Close"])-1)
                        rows.append(dict(code=code,year=year,window=label,lag=lag,entry=str(entry.date()),exit=str(exit.date()),return_pct=ret,excess_pct=ret-br,mae_pct=min(0,100*(float(w.Low.iloc[1:].min())/start-1))))
        except Exception as e: errors.append((code,None,None,None,str(e)))
    pd.DataFrame(errors,columns=["code","year","window","lag","error"]).to_csv(out/"errors.csv",index=False)
    df=pd.DataFrame(rows); df.to_csv(out/"trades.csv",index=False)
    if df.empty: raise RuntimeError("No valid observations")
    def stats(x):
        return x.groupby(["code","window","lag"]).agg(n=("year","count"),win_rate=("return_pct",lambda z:100*(z>0).mean()),mean_return=("return_pct","mean"),mean_excess=("excess_pct","mean"),worst_mae=("mae_pct","min")).reset_index()
    train=stats(df[df.year<=2020])
    test=stats(df[df.year>=2021])
    # Freeze one window per stock using training only.
    pick=train[(train.n==5)&(train.win_rate>=80)&(train.mean_return>=2)&(train.mean_excess>0)].sort_values(["mean_excess","window","lag"],ascending=[False,True,True]).drop_duplicates("code")
    s=pick.merge(test,on=["code","window","lag"],suffixes=("_train","_test"),how="left")
    s["candidate"]=(s.n_test==5)&(s.win_rate_test>=80)&(s.mean_return_test>=2)&(s.mean_excess_test>0)
    s=s.merge(u,on="code",how="left").sort_values(["candidate","mean_excess_test"],ascending=False)
    s.to_csv(out/"ranking.csv",index=False)
    test[test.window=="Dec"].query("lag == 0").sort_values("mean_excess",ascending=False).to_csv(out/"december_fixed.csv",index=False)
    print("Universe:",len(u),"observations:",len(df),"holdout passes:",int(s.candidate.sum()))
    print(s.head(30).to_string(index=False))

if __name__=="__main__": main()
