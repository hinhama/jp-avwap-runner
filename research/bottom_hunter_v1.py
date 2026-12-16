"""Experimental bottom hunter. Offline CSV input; no production gate writes.
Required columns: date,open,high,low,close,sp_low,vix,advancers,decliners,
turnover,advance25,decline25. US columns must be aligned as-of Japan morning
by the data preparer; Japanese columns are prior completed session.
For backtest use rows indexed by Japanese signal session, with Japanese
OHLC from that session and US data available by that session close.
"""
import argparse
import pandas as pd
import numpy as np

def score(d):
    d=d.copy()
    c=d.close
    ma=c.rolling(5).mean()
    delta=c.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=100-100/(1+gain/loss)
    macd=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    hist=macd-macd.ewm(span=9,adjust=False,min_periods=9).mean()
    ratio=100*d.advance25/d.decline25.replace(0,np.nan)
    breadth=d.advancers/(d.advancers+d.decliners).replace(0,np.nan)
    peak=d.vix.rolling(5).max()
    avg=d.turnover.shift().rolling(20).mean()
    def two(s): return (s.diff()>0)&(s.diff().shift()>0)
    tests=[
      (two(d.low),d.low.rolling(3).count()==3),
      ((c>ma)&(c.shift()<=ma.shift()),ma.shift().notna()&c.notna()),
      ((ma.diff()>0)&(ma.diff().shift()<=0),ma.diff().shift().notna()&ma.notna()),
      ((rsi>30)&(rsi.shift()<=30),rsi.notna()&rsi.shift().notna()),
      (two(hist),hist.rolling(3).count()==3),
      ((ratio.shift()<=80)&(ratio>ratio.shift()),ratio.notna()&ratio.shift().notna()),
      (breadth>=.7,breadth.notna()),
      (d.vix<=.85*peak,peak.notna()),
      (two(d.sp_low),d.sp_low.rolling(3).count()==3),
      ((c>c.shift())&(d.turnover>=1.2*avg),avg.notna()&d.turnover.notna()&c.notna()&c.shift().notna())]
    for i,(passed,known) in enumerate(tests,1):
        d[f'p{i}']=passed.astype(float).where(known)
    cols=[f'p{i}' for i in range(1,11)]
    d['known']=d[cols].count(axis=1)
    d['score_min']=d[cols].sum(axis=1)
    d['score_max']=d.score_min+10-d.known
    d['score']=d.score_min.where(d.known==10)
    return d

def evaluate(d,cost=.002):
    rows=[]
    for threshold in (6,7,8):
        signal=d.score.ge(threshold)
        for i in np.flatnonzero((signal&~signal.shift(fill_value=False)).to_numpy()):
            if i+20>=len(d): continue
            entry=d.open.iloc[i+1]
            window=d.iloc[i+1:i+21]
            if not np.isfinite(entry) or entry<=0 or window[['low','close']].isna().any().any(): continue
            rows.append(dict(threshold=threshold,date=d.date.iloc[i],entry=entry,
                ret5=window.close.iloc[4]/entry-1-cost,
                ret10=window.close.iloc[9]/entry-1-cost,
                ret20=window.close.iloc[19]/entry-1-cost,
                mae=window.low.min()/entry-1,
                rebreak=window.low.min()<d.low.iloc[max(0,i-4):i+1].min()))
    return pd.DataFrame(rows)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv')
    p.add_argument('--cost',type=float,default=.002)
    p.add_argument('--output',default='bottom_hunter_trades.csv')
    a=p.parse_args()
    d=pd.read_csv(a.csv)
    d['date']=pd.to_datetime(d.date,errors='raise')
    d=d.sort_values('date').reset_index(drop=True)
    if d.date.duplicated().any(): raise ValueError('duplicate dates')
    result=evaluate(score(d),a.cost)
    result.to_csv(a.output,index=False)
    if result.empty: print('No evaluable signals; no performance conclusion.')
    else: print(result.groupby('threshold').agg(n=('ret10','size'),mean5=('ret5','mean'),mean10=('ret10','mean'),mean20=('ret20','mean'),mae=('mae','mean'),rebreak=('rebreak','mean')).to_string())
