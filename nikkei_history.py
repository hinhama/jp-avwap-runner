"""Nikkei index only; ETF proxies never count as index evidence."""
import pandas as pd
from pathlib import Path
from benchmark_diagnostics import closes
from momentum_diagnostics import momentum
def validated_frame(h,asof):
    c=closes(h,asof)
    if len(c)<225: raise ValueError('insufficient warmup')
    h=h.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.loc[c.index]
    return h

def acquire(ticker,asof):
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    errors=[]
    partial=None
    def consider(h,source):
        nonlocal partial
        h=validated_frame(h,asof)
        try:
            momentum(h,asof)
            return h,source
        except (KeyError,ValueError) as e:
            if partial is None: partial=(h,source)
            errors.append(source+': '+str(e)[:120])
            return None
    cache=Path('shared_nikkei/nikkei_history.csv')
    if cache.is_file():
        try:
            h=pd.read_csv(cache,index_col='Date',parse_dates=['Date'])
            candidate=consider(h,'same_session_probe_artifact')
            if candidate is not None: return candidate
        except Exception as e: errors.append('probe: '+str(e)[:160])
    for kwargs in [dict(period='2y'),dict(start=str((end-pd.Timedelta(days=730)).date()),end=str(end.date()))]:
        try:
            h=ticker.history(**kwargs,auto_adjust=False,timeout=25)
            candidate=consider(h,'period_2y' if 'period' in kwargs else 'explicit_range')
            if candidate is not None: return candidate
        except Exception as e: errors.append(str(e)[:160])
    if partial is not None: return partial
    raise ValueError('Nikkei unavailable: '+'; '.join(errors))
