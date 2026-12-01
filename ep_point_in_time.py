"""Point-in-time annual financial selection. Input must retain original filing vintages."""
from datetime import datetime
import math

def select_vintages(records, cutoff):
    cutoff=datetime.fromisoformat(cutoff)
    if cutoff.tzinfo is None: raise ValueError('timezone required')
    selected={}
    for r in records:
        pub=datetime.fromisoformat(r['published_at'])
        if pub.tzinfo is None: raise ValueError('timezone required')
        if pub>cutoff: continue
        if not r.get('document_id'): raise ValueError('missing source document')
        if datetime.fromisoformat(r['period_end']).date()>pub.date(): raise ValueError('invalid period')
        k=(r['code'],r['period_end'])
        old=selected.get(k)
        if old and pub==datetime.fromisoformat(old['published_at']) and r!=old: raise ValueError('conflicting vintages')
        if not old or pub>datetime.fromisoformat(old['published_at']): selected[k]=r
    return sorted(selected.values(),key=lambda r:(r['code'],r['period_end']))

def classify_ep(values):
    """Chronological annual EP values; provisional descriptive classes."""
    v=[float(x) for x in values]
    if len(v)<5 or not all(math.isfinite(x) for x in v): return 'insufficient'
    if v[-1]<=0: return 'negative'
    if v[-2]<=0: return 'turnaround'
    if v[-1]<v[-2]<v[-3]: return 'deteriorating'
    if all(x>0 for x in v[-5:]) and all(b>a for a,b in zip(v[-5:],v[-4:])): return 'persistent_growth'
    if all(x>0 for x in v[-5:]) and min(v[-5:])/max(v[-5:])>=.7: return 'stable'
    return 'mixed'
