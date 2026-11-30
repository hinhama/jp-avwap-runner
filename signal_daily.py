"""Evaluate frozen signals using completed daily bars. Split events are quarantined."""
import json, re
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import yfinance as yf
import exchange_calendars as xc
from signal_performance import evaluate,aggregate
def main():
    today=datetime.now(ZoneInfo('Asia/Tokyo')).date()
    cal=xc.get_calendar('XTKS')
    signals=[]
    snapshots=sorted(Path('data/signals').glob('*.json'))
    for p in snapshots:
        batch=json.loads(p.read_text())
        for s in batch:
            if s['signal_date']!=p.stem: raise ValueError('snapshot date mismatch')
        signals.extend(batch)
    if len({s['id'] for s in signals})!=len(signals): raise ValueError('duplicate IDs')
    p=Path('data/performance/latest.json')
    previous=json.loads(p.read_text()) if p.exists() else {}
    frozen={r['id']:r for r in previous.get('results',[]) if r['status'] in ('closed','expired')}
    rows=[]; errors={}
    active=[]
    for s in signals:
        old=frozen.get(s['id'])
        if old is None: active.append(s); continue
        if any(old.get(k)!=v for k,v in s.items()): raise ValueError('frozen signal changed: '+s['id'])
        rows.append(old)
    for code in sorted({s['code'] for s in active}):
        ss=[s for s in active if s['code']==code]
        try:
            if not re.fullmatch(r'[0-9A-Z]{4}',code): raise ValueError('invalid code')
            start=min(s['signal_date'] for s in ss)
            h=yf.Ticker(code+'.T').history(start=start,end=today.isoformat(),auto_adjust=False,actions=True)
            if h.empty: raise ValueError('no prices')
            if 'Stock Splits' not in h: raise ValueError('missing split metadata')
            bars=[dict(date=i.date().isoformat(),open=float(r.Open),high=float(r.High),low=float(r.Low),close=float(r.Close)) for i,r in h.iterrows()]
            expected={x.date().isoformat() for x in cal.sessions_in_range(start,(today-timedelta(days=1)).isoformat())}
            if not expected.issubset({b['date'] for b in bars}): raise ValueError('missing sessions')
            for s in ss:
                if any(i.date().isoformat()>=s['signal_date'] and r['Stock Splits']!=0 for i,r in h.iterrows()):
                    rows.append({**s,'status':'quarantined_split'});continue
                rows.append({**s,**evaluate(s,bars)})
        except Exception as e:
            errors[code]=str(e)
            rows=[r for r in rows if r['id'] not in {s['id'] for s in ss}]
            rows.extend({**s,'status':'data_error'} for s in ss)
    p=Path('data/performance/latest.json');p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(dict(asof=today.isoformat(),price_cutoff='previous calendar day',signal_count=len(signals),snapshot_count=len(snapshots),quality_status='NO_SIGNALS' if not signals else ('PARTIAL' if errors or any(r['status']=='quarantined_split' for r in rows) else 'OK'),errors=errors,results=rows,groups=aggregate(rows)),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
