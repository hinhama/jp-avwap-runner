"""Point-in-time target consensus history. Never backfill current forecasts."""
from datetime import date,timedelta
import math

def positive(x):
    try:
        v=float(x)
        return v if math.isfinite(v) and v>0 else None
    except (TypeError,ValueError): return None

def revisions(history,asof,current):
    day=date.fromisoformat(asof)
    target=positive(current.get('target_mean'))
    out={'target_revision_1m':None,'target_revision_3m':None,'revision_basis':{}}
    if target is None or current.get('currency')!='JPY' or not current.get('quote_aligned'):
        return out
    # A prior observation is admissible only near the requested historical date.
    for key,days in [('target_revision_1m',30),('target_revision_3m',90)]:
        anchor=day-timedelta(days=days)
        eligible=[]
        for stamp,item in history.items():
            d=date.fromisoformat(stamp)
            t=positive(item.get('target_mean'))
            if anchor-timedelta(days=7)<=d<=anchor and t is not None and item.get('currency')=='JPY' and item.get('quote_aligned'):
                eligible.append((d,t,item))
        if not eligible: continue
        d,t,item=max(eligible,key=lambda x:x[0])
        # A verified common share basis is required across snapshots.
        if not current.get('split_basis_verified') or not item.get('split_basis_verified'):
            continue
        if not current.get('share_basis_id') or current.get('share_basis_id')!=item.get('share_basis_id'):
            continue
        out[key]=target/t-1
        out['revision_basis'][key]=d.isoformat()
    return out

def append(history,asof,current):
    date.fromisoformat(asof)
    result=dict(history)
    if asof not in result:
        result[asof]=dict(current)
    return result
