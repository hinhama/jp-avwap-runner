import argparse
from pathlib import Path
import pandas as pd
import yfinance as yf

def prices(ticker):
    d = yf.download(ticker, start="2016-11-01", end="2026-01-01", auto_adjust=False, progress=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    return d.dropna(subset=["Close"]).sort_index()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--universe", default="benefit_december_universe.csv")
    p.add_argument("--start-year", type=int, default=2021)
    p.add_argument("--out", default="benefit_results")
    a = p.parse_args()
    u = pd.read_csv(a.universe, dtype={"code":str})
    benchmark = prices("1306.T")
    rows, errors = [], []
    for code in u.code.unique():
        try:
            d = prices(code+".T")
            for year in range(a.start_year, 2026):
                b = benchmark.loc[str(year)+"-12"]
                # T+2 settlement: third-last exchange session is cum-rights day.
                entry, exit = b.index[0], b.index[-3]
                if entry not in d.index or exit not in d.index:
                    errors.append((code,year,"missing endpoint")); continue
                w = d.loc[entry:exit]
                if len(w) != len(b.loc[entry:exit]):
                    errors.append((code,year,"missing sessions")); continue
                start = float(w.Close.iloc[0])
                ret = float(w.Close.iloc[-1])/start-1
                br = float(b.loc[exit,"Close"])/float(b.loc[entry,"Close"])-1
                rows.append(dict(code=code,year=year,entry=str(entry.date()),exit=str(exit.date()),entry_close=start,exit_close=float(w.Close.iloc[-1]),return_pct=100*ret,excess_pct=100*(ret-br),mae_pct=100*(float(w.Low.iloc[1:].min())/start-1)))
        except Exception as e:
            errors.append((code,None,str(e)))
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(errors,columns=["code","year","error"]).to_csv(out/"errors.csv",index=False)
    df=pd.DataFrame(rows)
    df.to_csv(out/"trades.csv",index=False)
    if df.empty: raise RuntimeError("No valid observations")
    s=df.groupby("code").agg(n=("year","count"),win_rate=("return_pct",lambda x:100*(x>0).mean()),mean_return=("return_pct","mean"),median_return=("return_pct","median"),mean_excess=("excess_pct","mean"),worst_mae=("mae_pct","min")).reset_index()
    s["candidate"]=(s.n>=5)&(s.win_rate>=80)&(s.mean_return>=2)&(s.mean_excess>0)
    s.sort_values(["candidate","mean_excess"],ascending=False).to_csv(out/"ranking.csv",index=False)
    print(s.to_string(index=False))

if __name__=="__main__": main()
