"""Nikkei index only; ETF proxies never count as index evidence."""
from io import BytesIO
from urllib.request import urlopen
import exchange_calendars as xc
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

def fred_close(asof):
    """FRED's Nikkei-origin closing index, with an exact JPX session window."""
    end=pd.Timestamp(asof)
    start=end-pd.Timedelta(days=440)
    url=('https://fred.stlouisfed.org/graph/fredgraph.csv?id=NIKKEI225'
         f'&cosd={start.date()}&coed={end.date()}')
    with urlopen(url,timeout=15) as response:
        body=response.read(65_537)
    if len(body)>65_536:
        raise ValueError('FRED response too large')
    raw=pd.read_csv(BytesIO(body),dtype=str,keep_default_na=False)
    if list(raw.columns) not in (['observation_date','NIKKEI225'],['DATE','NIKKEI225']):
        raise ValueError('invalid FRED series schema')
    days=pd.DatetimeIndex(pd.to_datetime(raw.iloc[:,0],format='%Y-%m-%d',errors='raise'))
    if days.has_duplicates or not days.is_monotonic_increasing or (days>end).any():
        raise ValueError('invalid FRED observation dates')
    values=pd.to_numeric(raw.NIKKEI225.replace({'.':None,'':None}),errors='raise')
    h=pd.DataFrame({'Close':values.to_numpy()},index=days).dropna()
    expected=xc.get_calendar('XTKS').sessions_in_range(start,end)[-225:]
    if expected.tz is not None:
        expected=expected.tz_localize(None)
    if len(expected)!=225 or len(h)<225 or not h.index[-225:].equals(expected):
        raise ValueError('FRED missing or misaligned JPX close')
    return validated_frame(h,asof)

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
    try:
        return fred_close(asof),'FRED_NIKKEI225_CLOSE_ONLY'
    except Exception as e:
        raise ValueError('Nikkei unavailable: FRED: '+str(e)[:110]+'; '+'; '.join(errors)) from e
