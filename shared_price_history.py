"""Read private AVWAP adjusted histories; never substitute for raw dividend prices."""
from pathlib import Path
import pandas as pd
import re

def load(root,code,asof):
    if not re.fullmatch('[0-9A-Z]{4}',code): raise ValueError('invalid code')
    paths=list(Path(root).glob('market-result-*/adjusted_history/'+code+'.csv.gz'))
    if len(paths)!=1: raise ValueError('missing or duplicate shared history')
    h=pd.read_csv(paths[0],index_col='Date',parse_dates=True)
    h=h[['Open','High','Low','Close','Volume']]
    if h.index.has_duplicates or not h.index.is_monotonic_increasing: raise ValueError('invalid dates')
    if len(h)<200 or h.index[-1]!=pd.Timestamp(asof): raise ValueError('short or stale shared history')
    if h.isna().any().any() or (h[['Open','High','Low','Close']]<=0).any().any() or (h.Volume<0).any(): raise ValueError('invalid OHLCV')
    return h
