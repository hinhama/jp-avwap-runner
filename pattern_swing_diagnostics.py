"""Causal swing-based pattern research. Not official Pattern-0 stages or orders."""
import math
import pandas as pd

def detect(frame, asof):
    h=frame.copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)]
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    h=h[['High','Low','Close','Volume']].dropna().tail(120)
    if len(h)<60 or h.index[-1]!=pd.Timestamp(asof): raise ValueError('short or stale history')
    hi,lo,c,v=([float(x) for x in h[k]] for k in ('High','Low','Close','Volume'))
    if any(not all(math.isfinite(z) for z in (a,b,d,e)) or not 0<b<=d<=a or e<0 for a,b,d,e in zip(hi,lo,c,v)):
        raise ValueError('invalid bars')
    # A pivot is known only after three subsequent completed sessions.
    lows=[i for i in range(3,len(h)-3) if lo[i]==min(lo[i-3:i+4]) and lo[i-3:i+4].count(lo[i])==1]
    highs=[i for i in range(3,len(h)-3) if hi[i]==max(hi[i-3:i+4]) and hi[i-3:i+4].count(hi[i])==1]
    close=c[-1]; out=[]
    def add(kind,side,anchor,level,invalid):
        if level<=0 or invalid<=0: return
        gap=(level-close)/level if side=='long' else (close-level)/level
        if not 0<=gap<=.06: return
        if (side=='long' and not invalid<close<=level) or (side=='short' and not level<=close<invalid): return
        out.append(dict(pattern=kind,side=side,anchor=str(h.index[anchor].date()),
                        trigger=level,invalidation=invalid,gap=gap,decision='diagnostic_only'))
    for pivots,side in [(lows,'long'),(highs,'short')]:
        vals=lo if side=='long' else hi
        opposite=hi if side=='long' else lo
        if len(pivots)>=2:
            a,b=pivots[-2:]
            if 8<=b-a<=50 and len(h)-1-b<=25 and abs(vals[a]/vals[b]-1)<=.035:
                level=(max if side=='long' else min)(opposite[a+1:b])
                depth=(level/min(vals[a],vals[b])-1) if side=='long' else (max(vals[a],vals[b])/level-1)
                if depth>=.05:
                    add('double_bottom' if side=='long' else 'double_top',side,b,level,(min if side=='long' else max)(vals[a],vals[b]))
        if len(pivots)>=3:
            a,b,d=pivots[-3:]
            if 5<=b-a<=40 and 5<=d-b<=40 and len(h)-1-d<=25 and abs(vals[a]/vals[d]-1)<=.05:
                head=vals[b]
                deep=head<min(vals[a],vals[d])*.97 if side=='long' else head>max(vals[a],vals[d])*1.03
                if deep:
                    x=(max if side=='long' else min)(opposite[a+1:b]); y=(max if side=='long' else min)(opposite[b+1:d])
                    if abs(x/y-1)<=.04:
                        add('inverse_head_shoulders' if side=='long' else 'head_shoulders',side,d,(x+y)/2,vals[d])
    return out
