"""Daily diagnostic only; never authorizes credit trades."""
import json
import math
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import exchange_calendars as xc

d=pd.read_csv('bottom_hunter_scored.csv',parse_dates=['date']).sort_values('date')
now=datetime.now(ZoneInfo('Asia/Tokyo'))
d=d[d.date<pd.Timestamp(now.date())]
if d.empty: raise RuntimeError('No completed prior Japanese session')
d=d.dropna(subset=['open','high','low','close'])
if d.empty: raise RuntimeError('No valid completed session')
r=d.iloc[-1]
def previous_session(calendar, date):
    end=pd.Timestamp(date)-pd.Timedelta(days=1)
    sessions=xc.get_calendar(calendar).sessions_in_range(end-pd.Timedelta(days=30),end)
    return str(sessions[-1].date())
expected_jp=previous_session('XTKS',now.date())
expected_us=previous_session('XNYS',pd.Timestamp(expected_jp))
fresh=(str(r.date.date())==expected_jp and str(r.sp_low_date)[:10]==expected_us and str(r.vix_date)[:10]==expected_us)
source_path=Path('bottom_hunter_source.json')
source_detail=json.loads(source_path.read_text()) if source_path.exists() else None
if source_detail and (source_detail.get('target')!=expected_jp or not source_detail.get('complete')): fresh=False
keys=['p1','p2','p3','p4','p5','p8','p9']
points={k:None if pd.isna(r[k]) else int(r[k]) for k in keys}
dd=d.close/d.close.rolling(60).max()-1
cross=d.reduced_score.ge(4)&d.reduced_score.shift().lt(4)
idx=[i for i,x in enumerate(cross) if x]
out=dict(rule_version='BOTTOM_HUNTER_V1_2_DIAGNOSTIC',observed_at=now.isoformat(),
    jp_date=str(r.date.date()),sp_date=str(r.sp_low_date),vix_date=str(r.vix_date),
    source='Yahoo Finance via yfinance',source_detail=source_detail,points=points,
    expected_jp_date=expected_jp,expected_us_date=expected_us,fresh=fresh,
    status='fresh' if fresh and None not in points.values() else 'hold',
    score=None if not fresh or None in points.values() else sum(points.values()),
    historical_reference_score=None if None in points.values() else sum(points.values()),
    recent_drawdown=float(dd.tail(20).min()),distance=float(r.close/d.low.tail(20).min()-1),
    sessions_since_four=len(d)-1-idx[-1] if idx else None,
    credit_authorization=False)
def clean(x):
    if isinstance(x,dict): return {k:clean(v) for k,v in x.items()}
    if isinstance(x,float) and not math.isfinite(x): return None
    return x
print(json.dumps(clean(out),ensure_ascii=False,allow_nan=False))
