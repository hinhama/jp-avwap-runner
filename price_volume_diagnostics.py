"""Common price/volume diagnostics for 2W and Pattern-0 research, not formal passes."""
import math
import pandas as pd

def features(frame, asof):
    h=frame.copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)]
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    cols=['Open','High','Low','Close','Volume']
    h=h[cols].dropna()
    if len(h)<205 or h.index[-1]!=pd.Timestamp(asof): raise ValueError('short or stale history')
    if not h.apply(lambda x:x.map(math.isfinite)).all().all(): raise ValueError('nonfinite bars')
    o,hi,lo,c,v=(h[k] for k in cols)
    if ((lo<=0)|(lo>o)|(lo>c)|(hi<o)|(hi<c)|(v<0)).any(): raise ValueError('invalid OHLCV')
    ma={str(n):float(c.tail(n).mean()) for n in (5,20,25,50,60,75,200)}
    prev=c.shift()
    tr=pd.concat([hi-lo,(hi-prev).abs(),(lo-prev).abs()],axis=1).max(axis=1)
    atr=float(tr.tail(14).mean())
    if atr<=0 or v.iloc[-21:-1].mean()<=0: raise ValueError('no price/volume variation')
    close=float(c.iloc[-1])
    resistance=float(hi.iloc[-21:-1].max())
    support=float(lo.iloc[-11:-1].min())
    rvol=float(v.iloc[-1]/v.iloc[-21:-1].mean())
    old_atr=float(tr.iloc[-34:-14].mean())
    return dict(close=close,ma=ma,atr14=atr,atr_contraction=atr/old_atr if old_atr>0 else None,
        return5=float(close/c.iloc[-6]-1),return10=float(close/c.iloc[-11]-1),
        relative_volume=rvol,prior20_high=resistance,prior10_low=support,
        breakout20=bool(close>resistance),distance20_high=close/resistance-1,
        ma25_rising=bool(ma['25']>c.iloc[:-5].tail(25).mean()),
        turnover20=float((c*v).tail(20).mean()),
        decision='diagnostic_only')
