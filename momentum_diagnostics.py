"""Causal momentum and pivot divergence diagnostics."""
import math
import pandas as pd

def _momentum(frame,asof,close_only=False):
    h=frame.copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    columns=['Close'] if close_only else ['Close','High','Low']
    h=h.sort_index().loc[:pd.Timestamp(asof),columns].dropna()
    if h.index.has_duplicates or len(h)<80 or h.index[-1]!=pd.Timestamp(asof):
        raise ValueError('invalid momentum history')
    if not h.apply(lambda x:x.map(math.isfinite)).all().all() or (h.Close<=0).any() or (not close_only and ((h.Low<=0)|(h.Low>h.Close)|(h.High<h.Close)).any()):
        raise ValueError('invalid momentum bars')
    c=h.Close
    d=c.diff()
    gain=d.clip(lower=0); loss=-d.clip(upper=0)
    # Wilder initialization: first 14 changes, then recursive smoothing.
    av_g=float(gain.iloc[1:15].mean()); av_l=float(loss.iloc[1:15].mean())
    vals=[float('nan')]*14
    def rsi(g,l): return 50.0 if g==l==0 else 100.0 if l==0 else 100-100/(1+g/l)
    vals.append(rsi(av_g,av_l))
    for i in range(15,len(c)):
        av_g=(13*av_g+gain.iloc[i])/14; av_l=(13*av_l+loss.iloc[i])/14
        vals.append(rsi(av_g,av_l))
    rs=pd.Series(vals,index=c.index)
    macd=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    sig=macd.ewm(span=9,adjust=False,min_periods=9).mean()
    hist=macd-sig
    def divergence(side,osc):
        if close_only: return None
        p=h.Low if side=='long' else h.High
        piv=[]
        for i in range(max(35,len(p)-70),len(p)-3):
            window=p.iloc[i-3:i+4]
            extreme=window.min() if side=='long' else window.max()
            if p.iloc[i]==extreme and int((window==extreme).sum())==1: piv.append(i)
        if len(piv)<2: return None
        a,b=piv[-2:]
        if not 5<=b-a<=40 or len(p)-1-b>20: return None
        x,y=float(osc.iloc[a]),float(osc.iloc[b])
        if not all(math.isfinite(z) for z in (x,y)): return None
        return bool(p.iloc[b]<p.iloc[a] and y>x) if side=='long' else bool(p.iloc[b]>p.iloc[a] and y<x)
    return dict(rsi14=float(rs.iloc[-1]),macd=float(macd.iloc[-1]),macd_signal=float(sig.iloc[-1]),
                macd_hist=float(hist.iloc[-1]),divergence={side:{'rsi':divergence(side,rs),'macd':divergence(side,macd)} for side in ('long','short')},
                quality='CLOSE_ONLY' if close_only else 'OHLC',decision='diagnostic_only')


def momentum(frame,asof):
    return _momentum(frame,asof)

def close_momentum(frame,asof):
    return _momentum(frame,asof,close_only=True)
