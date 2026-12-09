"""Completion tracking uses a previously known trigger, not today's fitted boundary."""
import math
import pandas as pd

def completed(previous,frame,asof):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof),['Close','Volume']].dropna()
    if h.index.has_duplicates or len(h)<21 or h.index[-1]!=pd.Timestamp(asof): raise ValueError('invalid completion history')
    if not h.apply(lambda x:x.map(math.isfinite)).all().all() or (h.Close<=0).any() or (h.Volume<0).any(): raise ValueError('invalid bars')
    out=[]
    for pat in previous:
        if pat.get('side') not in ('long','short'): continue
        try: trigger=float(pat['trigger']); invalid=float(pat['invalidation'])
        except (KeyError,TypeError,ValueError): continue
        if not all(math.isfinite(x) and x>0 for x in (trigger,invalid)): continue
        sign=1 if pat['side']=='long' else -1
        before=float(h.Close.iloc[-2]); close=float(h.Close.iloc[-1])
        if sign*(trigger-invalid)<=0 or sign*(before-invalid)<=0: continue
        if sign*(before-trigger)<=0<sign*(close-trigger):
            avg=float(h.Volume.iloc[-21:-1].mean())
            out.append(dict(pattern=pat['pattern'],side=pat['side'],anchor=pat.get('anchor'),
                trigger=trigger,invalidation=invalid,geometry_research=pat.get('geometry_research'),
                confirmation_date=asof,close=close,
                relative_volume=float(h.Volume.iloc[-1]/avg) if avg>0 else None,
                research_stage='P5_RESEARCH',official_pass=False,decision='diagnostic_only'))
    return out

def previous_session(frame,asof):
    ix=pd.DatetimeIndex(frame.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    dates=ix.normalize().sort_values()
    dates=dates[dates<pd.Timestamp(asof)]
    if not len(dates): raise ValueError('missing previous session')
    return str(dates[-1].date())
