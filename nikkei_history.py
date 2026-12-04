"""Nikkei index only; ETF proxies never count as index evidence."""
import pandas as pd
from pathlib import Path
from benchmark_diagnostics import closes
def acquire(ticker,asof):
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    errors=[]
    cache=Path('shared_nikkei/nikkei_history.csv')
    if cache.is_file():
        try:
            h=pd.read_csv(cache,index_col='Date',parse_dates=['Date'])
            c=closes(h,asof)
            if len(c)<225: raise ValueError('insufficient warmup')
            return c.to_frame('Close'),'same_session_probe_artifact'
        except Exception as e: errors.append('probe: '+str(e)[:160])
    for kwargs in [dict(period='2y'),dict(start=str((end-pd.Timedelta(days=730)).date()),end=str(end.date()))]:
        try:
            h=ticker.history(**kwargs,auto_adjust=False,timeout=25)
            c=closes(h,asof)
            if len(c)<225: raise ValueError('insufficient warmup')
            return c.to_frame('Close'),('period_2y' if 'period' in kwargs else 'explicit_range')
        except Exception as e: errors.append(str(e)[:160])
    raise ValueError('Nikkei unavailable: '+'; '.join(errors))
