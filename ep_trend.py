"""Experimental annual EP trend classification; chronological, oldest first."""
import math

def classify(values):
    v=[float(x) for x in values]
    if len(v)<5 or not all(math.isfinite(x) for x in v):
        return 'insufficient_history'
    recent=v[-5:]
    if recent[-1]>0 and recent[-2]<=0:
        return 'B_turnaround'
    if all(x>0 for x in recent) and all(b>a for a,b in zip(recent,recent[1:])) and recent[-1]>=1.1*recent[-2]:
        return 'A_growth'
    if recent[-1]<recent[-2]<recent[-3]:
        return 'D_deteriorating'
    if all(x>0 for x in recent) and min(recent)>=.7*max(recent):
        return 'C_stable'
    return 'mixed_review'

def from_annual_frames(inc,bs,wacc=.06,tax=.30):
    from ep_market_v8 import val,debt,equity
    dates=sorted(set(inc.columns)&set(bs.columns))
    if len(dates)<6: raise ValueError('need six annual balance sheets for five EP observations')
    if any(not 330<=(b-a).days<=400 for a,b in zip(dates,dates[1:])):
        raise ValueError('nonconsecutive annual periods')
    def cap(d): return equity(bs,d)+debt(bs,d)-val(bs,['Cash And Cash Equivalents'],d)
    rows=[]
    for a,b in zip(dates,dates[1:]):
        c=(cap(a)+cap(b))/2
        if not math.isfinite(c) or c<=0: raise ValueError('invalid capital')
        n=val(inc,['Operating Income'],b)*(1-tax)
        rows.append(dict(period=str(b.date()),ep=n-wacc*c,ep_stress=n-.08*c))
    return dict(history=rows,classification=classify([r['ep'] for r in rows]),basis='annual fixed tax/WACC; publication dates unverified; diagnostic only')
