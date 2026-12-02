"""Cross-sectional momentum diagnostics for Fujiko approximation, not proprietary RSR/RSM."""
import math
import pandas as pd
from benchmark_diagnostics import closes

def inputs(frame,asof):
    c=closes(frame,asof)
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[c.index]
    v=h.Volume
    if not v.map(math.isfinite).all() or (v<0).any(): raise ValueError('invalid volume')
    if len(c)<252: raise ValueError('need 252 sessions')
    def rs(i):
        return sum(w*(c.iloc[i]/c.iloc[i-n]-1) for n,w in [(63,.4),(126,.3),(189,.2),(251,.1)])
    now=rs(-1)
    prior=rs(-6) if len(c)>=257 else None
    ema=float(c.ewm(span=20,adjust=False).mean().iloc[-1])
    m50=float(c.tail(50).mean()); m150=float(c.tail(150).mean()); m200=float(c.tail(200).mean())
    stage2=bool(c.iloc[-1]>m50>m150>m200 and m200>c.iloc[:-20].tail(200).mean())
    old=float(v.iloc[-40:-20].mean()); new=float(v.tail(20).mean())
    return dict(momentum_raw=float(now),momentum_prior=None if prior is None else float(prior),
        stage2_proxy=stage2,ema20_gap=float(c.iloc[-1]/ema-1),ma50_gap=float(c.iloc[-1]/m50-1),
        high52_gap=float(c.iloc[-1]/c.tail(252).max()-1),
        volume_ratio20=new/old if old>0 else None,decision='diagnostic_only')

def rank_universe(rows):
    eligible=[r for r in rows if r.get('fujiko_inputs')]
    if not eligible: return 0
    scores=pd.Series([r['fujiko_inputs']['momentum_raw'] for r in eligible])
    ranks=scores.rank(pct=True,method='average')*100
    prior=[r for r in eligible if r['fujiko_inputs']['momentum_prior'] is not None]
    # Compare only on the same eligible cross-section.
    oldrank={}
    if prior:
        a=pd.Series([r['fujiko_inputs']['momentum_prior'] for r in prior]).rank(pct=True)*100
        b=pd.Series([r['fujiko_inputs']['momentum_raw'] for r in prior]).rank(pct=True)*100
        oldrank={r['code']:(float(a.iloc[i]),float(b.iloc[i])) for i,r in enumerate(prior)}
    for i,r in enumerate(eligible):
        f=r['fujiko_inputs']; f['rsr_proxy']=float(ranks.iloc[i])
        pair=oldrank.get(r['code'])
        f['rank_change5']=pair[1]-pair[0] if pair else None
        f['overheated']=f['ema20_gap']>.10 or f['ma50_gap']>.15
        f['research_watch']=bool(f['stage2_proxy'] and f['rsr_proxy']>=65 and
            f['rank_change5'] is not None and f['rank_change5']>0 and not f['overheated'])
        f['official_rank']=None
    return len(eligible)
