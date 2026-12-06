"""Deterministic price-only regime hysteresis, separate from official market grades."""
from benchmark_diagnostics import closes
import pandas as pd

def transition(previous,raw,pending=None,count=0):
    if previous not in ('A','B','C') or raw not in ('A','B','C'):
        raise ValueError('invalid regime')
    order={'C':0,'B':1,'A':2}
    if order[raw]<=order[previous]:
        return raw,None,0
    target='B' if previous=='C' else 'A'
    count=count+1 if pending==target else 1
    threshold=2 if target=='B' else 3
    return (target,None,0) if count>=threshold else (previous,target,count)

def history(frame,asof,*,full_history=False):
    c=closes(frame,asof)
    if len(c)<225: raise ValueError('insufficient regime warmup')
    ma={n:c.rolling(n).mean() for n in (25,75,200)}
    slope={n:ma[n]-ma[n].shift(5) for n in (25,75)}
    grade='C';pending=None;count=0;rows=[]
    for i in range(199,len(c)):
        if pd.isna(slope[25].iloc[i]) or pd.isna(slope[75].iloc[i]): continue
        last=c.iloc[i]; a,b,d=(ma[n].iloc[i] for n in (25,75,200))
        strong=last>a>b>d and slope[25].iloc[i]>0 and slope[75].iloc[i]>0
        weak=last<a and last<b and slope[25].iloc[i]<0
        raw='A' if strong else 'C' if weak else 'B'
        grade,pending,count=transition(grade,raw,pending,count)
        rows.append(dict(date=str(c.index[i].date()),raw=raw,grade=grade,pending=pending,count=count))
    return dict(asof=asof,quality='PRICE_ONLY_HYSTERESIS',research_grade=grade,
                official_grade=None,history=rows if full_history else rows[-10:])
