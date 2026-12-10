"""Small raw-price vendor probe, never a trading signal or full-market result."""
import argparse,json
from datetime import timedelta,datetime
from pathlib import Path
import pandas as pd
import yfinance as yf
from screening_readiness_manifest import expected_session,JST

def run(asof):
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    codes=["4712","7239","1961","3563","3626","3687","4258","4418","6055","6327"]
    windows={"long":dict(start=str((end-pd.Timedelta(days=365*6+14)).date()),end=str(end.date())),
             "execution_95d":dict(start=str((end-pd.Timedelta(days=96)).date()),end=str((end+pd.Timedelta(days=1)).date())),
             "exact_95d":dict(start=str((end-pd.Timedelta(days=96)).date()),end=str(end.date())),
             "exact_7d":dict(start=str((end-pd.Timedelta(days=7)).date()),end=str(end.date())),
             "forward_2d":dict(start=str((end-pd.Timedelta(days=2)).date()),end=str(end.date())),
             "period_5d":dict(period="5d")}
    result={}
    def inspect(h):
        cols=["Open","High","Low","Close","Volume","Dividends","Stock Splits"]
        if not set(cols).issubset(h.columns):return dict(status="missing_fields")
        h=h[cols].dropna()
        ix=pd.DatetimeIndex(h.index)
        if ix.tz is not None:ix=ix.tz_convert("Asia/Tokyo").tz_localize(None)
        h.index=ix.normalize()
        h=h.sort_index().loc[:asof]
        if h.empty:return dict(status="empty")
        last=str(h.index[-1].date())
        return dict(status="fresh" if last==asof else "stale",last=last,rows=len(h),close=float(h.Close.iloc[-1]))
    for name,w in windows.items():
        try:
            h=yf.download([c+".T" for c in codes],auto_adjust=False,actions=True,group_by="ticker",threads=4,progress=False,timeout=20,**w)
            result[name]={c:inspect(h[c+".T"]) if isinstance(h.columns,pd.MultiIndex) and c+".T" in h.columns.get_level_values(0) else dict(status="missing_ticker") for c in codes}
        except Exception as e:result[name]=dict(error=str(e)[:160])
    result["ticker_history_7d"]={}
    for c in codes:
        try:result["ticker_history_7d"][c]=inspect(yf.Ticker(c+".T").history(auto_adjust=False,actions=True,raise_errors=True,**windows["exact_7d"]))
        except Exception as e:result["ticker_history_7d"][c]=dict(error=str(e)[:160])
    return dict(asof=asof,observed_at=datetime.now(JST).isoformat(),quality="PILOT_ONLY",codes=codes,windows=result)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--asof");p.add_argument("--output",default="raw_probe.json");a=p.parse_args()
    x=run(a.asof or expected_session(datetime.now(JST)))
    Path(a.output).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps(x,ensure_ascii=False))
