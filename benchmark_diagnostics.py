"""Same-session Nikkei comparison; research only, no official regime hysteresis."""
import math
import pandas as pd

def closes(frame,asof):
    c=frame['Close'].copy()
    idx=pd.DatetimeIndex(c.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    c.index=idx.normalize()
    c=c.sort_index().loc[:pd.Timestamp(asof)].dropna()
    if c.index.has_duplicates or len(c)<205 or c.index[-1]!=pd.Timestamp(asof) or not c.map(math.isfinite).all() or (c<=0).any():
        raise ValueError('invalid benchmark/stock history')
    return c

def benchmark(frame,asof):
    c=closes(frame,asof)
    ma={str(n):float(c.tail(n).mean()) for n in (5,25,75,200)}
    slope={str(n):float(c.tail(n).mean()/c.iloc[:-5].tail(n).mean()-1) for n in (5,25,75,200)}
    last=float(c.iloc[-1])
    strong=last>ma['25']>ma['75']>ma['200'] and slope['25']>0 and slope['75']>0
    weak=last<ma['25'] and last<ma['75'] and slope['25']<0
    return dict(asof=asof,close=last,ma=ma,slope5=slope,
                raw_grade='A' if strong else 'C' if weak else 'B',
                prior20_high=float(c.iloc[-21:-1].max()),prior20_low=float(c.iloc[-21:-1].min()),
                official_grade=None,quality='PRICE_ONLY_NO_HYSTERESIS')

def relative(stock,index,asof):
    a=closes(stock,asof); b=closes(index,asof)
    h=pd.concat([a.rename('stock'),b.rename('index')],axis=1,join='inner')
    # Reject missing sessions in the comparison window, rather than silently compressing time.
    if len(h)<61 or not h.index[-61:].equals(b.index[-61:]) or not h.index[-61:].equals(a.index[-61:]):
        raise ValueError('unaligned relative strength sessions')
    q=h.stock/h['index']
    return {str(n):float(q.iloc[-1]/q.iloc[-n-1]-1) for n in (5,20,60)}
