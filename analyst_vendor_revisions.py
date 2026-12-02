"""Vendor EPS trend and recommendation changes, with missing-data isolation."""
from datetime import datetime
import pandas as pd
from analyst_hunter_diagnostics import number

def eps_revision(trend):
    if not isinstance(trend,pd.DataFrame) or '0y' not in trend.index or not {'current','30daysAgo'}.issubset(trend.columns):
        return None
    now=number(trend.loc['0y','current']); old=number(trend.loc['0y','30daysAgo'])
    if now is None or old is None or old<=0: return None
    return now/old-1

def rating_changes(frame,asof):
    if not isinstance(frame,pd.DataFrame) or frame.empty or 'Action' not in frame.columns:
        return None,None
    dates=pd.to_datetime(frame.index,errors='coerce',utc=True)
    if dates.isna().any(): return None,None
    end=pd.Timestamp(asof,tz='Asia/Tokyo')+pd.Timedelta(days=1)
    start=end-pd.Timedelta(days=90)
    # Do not infer no changes from a truncated history.
    if dates.min()>start: return None,None
    subset=frame.loc[(dates>=start)&(dates<end)]
    if subset.empty: return 0,0
    actions=subset.Action.astype(str).str.strip().str.lower()
    if not actions.isin(['up','down','main','init','reit','upgrade','downgrade']).all(): return None,None
    return int(actions.isin(['up','upgrade']).sum()),int(actions.isin(['down','downgrade']).sum())

def collect_revisions(ticker,asof):
    out=dict(eps_revision_1m=None,upgrades=None,downgrades=None,revision_errors={})
    try: out['eps_revision_1m']=eps_revision(ticker.get_eps_trend())
    except Exception as e: out['revision_errors']['eps']=str(e)[:180]
    try: out['upgrades'],out['downgrades']=rating_changes(ticker.get_upgrades_downgrades(),asof)
    except Exception as e: out['revision_errors']['ratings']=str(e)[:180]
    return out
