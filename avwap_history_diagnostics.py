"""Reconstruct anchored price-volume series only when endpoint matches published data."""
import math
import pandas as pd

def anchored_history(frame,anchor,asof,published):
    if not math.isfinite(published) or published<=0: raise ValueError('invalid endpoint')
    h=frame.copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    start=pd.Timestamp(anchor); end=pd.Timestamp(asof)
    h=h.sort_index().loc[start:end,['High','Low','Close','Volume']]
    if h.index.has_duplicates or len(h)<11 or h.index[0]!=start or h.index[-1]!=end:
        raise ValueError('missing anchor or insufficient history')
    if not h.apply(lambda x:x.map(math.isfinite)).all().all() or ((h.Low<=0)|(h.Low>h.Close)|(h.High<h.Close)|(h.Volume<0)).any():
        raise ValueError('invalid bars')
    if (h.Volume.cumsum()<=0).any(): raise ValueError('zero cumulative volume')
    # Do not assert an undocumented pricing convention. Require an endpoint match.
    methods={'close':h.Close,'hlc3':(h.High+h.Low+h.Close)/3}
    matches=[]
    for name,p in methods.items():
        av=(p*h.Volume).cumsum()/h.Volume.cumsum()
        if abs(float(av.iloc[-1])/published-1)<=.001:
            matches.append((name,av))
    if len(matches)!=1: raise ValueError('endpoint mismatch or ambiguous price basis')
    method,av=matches[0]
    gap=h.Close/av-1
    slope=float(av.iloc[-1]/av.iloc[-6]-1)
    # Research retest: cross from below, low-volume return near line, then close rebound.
    cross=[i for i in range(max(1,len(h)-11),len(h)-1) if gap.iloc[i-1]<=0<gap.iloc[i]]
    retest=False
    for i in cross:
        for j in range(i+1,len(h)-1):
            if (h.Low.iloc[j]<=av.iloc[j]*1.01 and h.Close.iloc[j]>=av.iloc[j]
                and h.Volume.iloc[j]<h.Volume.iloc[i] and gap.iloc[j]>=0
                and h.Close.iloc[-1]>h.Close.iloc[j] and (gap.iloc[j:]>=0).all()):
                retest=True
    return dict(method=method,slope5=slope,retest_long=bool(retest),
                quality='ENDPOINT_MATCH_RESEARCH')

def enrich(evidence,row,frame,asof):
    if evidence.get('quality')!='POSITION_ONLY': return evidence
    for k,v in evidence.get('values',{}).items():
        try:
            v.update(anchored_history(frame,row[k+'_anchor'],asof,v['value']))
        except (ValueError,KeyError,TypeError) as e:
            v['history_quality']='UNAVAILABLE'
            v['history_reason']=str(e)[:150]
    return evidence
