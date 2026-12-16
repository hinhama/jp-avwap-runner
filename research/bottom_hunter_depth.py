"""Research only; run after bottom_hunter_data.py. No production writes."""
import pandas as pd
import numpy as np

def main():
    d=pd.read_csv('bottom_hunter_scored.csv',parse_dates=['date'])
    d=d.sort_values('date').reset_index(drop=True)
    dd=d.close/d.close.rolling(60,min_periods=60).max()-1
    rows=[]
    for threshold in (4,5,6):
        sig=d.reduced_score.ge(threshold)
        for i in np.flatnonzero((sig&~sig.shift(fill_value=False)).to_numpy()):
            if i<60 or i+20>=len(d): continue
            past=d.iloc[i-19:i+1]
            w=d.iloc[i+1:i+21]
            entry=w.open.iloc[0]
            if not np.isfinite(entry) or entry<=0 or w[['open','low','close']].isna().any().any(): continue
            low=past.low.min()
            if not np.isfinite(low) or low<=0: continue
            j=past.low.idxmin()
            # Known trailing low, not a retrospectively selected future trough.
            stop=low*.995
            exit_price=w.close.iloc[9]
            stopped=False
            for _,bar in w.iloc[:10].iterrows():
                if bar.open<=stop or bar.low<=stop:
                    exit_price=min(bar.open,stop)
                    stopped=True
                    break
            rows.append(dict(date=d.date.iloc[i],threshold=threshold,
                period='development' if d.date.iloc[i]<pd.Timestamp('2020-01-01') else 'holdout',
                drawdown=dd.iloc[i],recent_drawdown=dd.iloc[i-19:i+1].min(),
                distance=entry/low-1,delay=i+1-j,
                ret10=w.close.iloc[9]/entry-1-.002,
                stop_ret10=exit_price/entry-1-.002,stopped=stopped,
                mae=w.low.min()/entry-1))
    r=pd.DataFrame(rows)
    if r.empty: raise RuntimeError('No evaluable signals')
    r['regime']=np.select([r.recent_drawdown<=-.10,r.recent_drawdown<=-.05],['10%+','5-10%'],default='under5%')
    r.to_csv('bottom_hunter_depth.csv',index=False)
    print(r.groupby(['period','threshold','regime']).agg(n=('ret10','size'),
        distance=('distance','median'),delay=('delay','median'),
        mean10=('ret10','mean'),stop_mean10=('stop_ret10','mean'),
        stop_rate=('stopped','mean'),mae=('mae','mean')).to_string())
if __name__=='__main__': main()
