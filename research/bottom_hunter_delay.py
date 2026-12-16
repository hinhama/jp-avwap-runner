"""Delay sensitivity only, NOT historical credit gate reconstruction."""
import pandas as pd
import numpy as np

d=pd.read_csv('bottom_hunter_scored.csv',parse_dates=['date']).sort_values('date').reset_index(drop=True)
dd=d.close/d.close.rolling(60).max()-1
rows=[]
last=-100
for i in range(60,len(d)-26):
    if i-last<20 or dd.iloc[i-19:i+1].min()>-.10 or not d.reduced_score.iloc[i]>=4: continue
    last=i
    low=d.low.iloc[i-19:i+1].min()
    if not np.isfinite(low) or low<=0: continue
    # Same event cohort, including absence of a 5-point signal.
    five=next((j for j in range(i,i+6) if d.reduced_score.iloc[j]>=5),None)
    for label,j in [('4_immediate',i),('4_delay2',i+2),('4_delay3',i+3),('4_delay5',i+5),('5_within5',five)]:
        if j is None:
            rows.append(dict(event=d.date.iloc[i],model=label,filled=False))
            continue
        entry=d.open.iloc[j+1]
        w=d.iloc[j+1:j+11]
        if not np.isfinite(entry) or entry<=0 or w[['low','close']].isna().any().any(): continue
        rows.append(dict(event=d.date.iloc[i],model=label,filled=True,delay=j-i,
            distance=entry/low-1,ret10=w.close.iloc[-1]/entry-1-.002,
            mae=w.low.min()/entry-1,common_exit=d.close.iloc[i+10]/entry-1-.002))
r=pd.DataFrame(rows)
if r.empty: raise RuntimeError('No events')
r['period']=np.where(r.event<pd.Timestamp('2020-01-01'),'development','holdout')
r.to_csv('bottom_hunter_delay.csv',index=False)
print(r.groupby(['period','model']).agg(events=('filled','size'),filled=('filled','sum'),distance=('distance','median'),ret10=('ret10','mean'),common_exit=('common_exit','mean'),mae=('mae','mean')).to_string())
