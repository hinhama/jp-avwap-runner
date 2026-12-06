"""Descriptive overlap of recorded research signals, not a combined trading strategy."""
import argparse,json,math
from pathlib import Path
from collections import defaultdict
from datetime import date
import exchange_calendars as xc
from research_backtest_report import summary

def compare(snapshots):
    if len(snapshots)<2:raise ValueError('need two methods')
    base=next(iter(snapshots.values()))
    start,end=base['start'],base['end']
    cal=xc.get_calendar('XTKS')
    sessions=[str(x.date()) for x in cal.sessions_in_range(start,end)]
    position={d:i for i,d in enumerate(sessions)}
    events=defaultdict(set); rows_by_method={}
    for method,s in snapshots.items():
        if s.get('quality')!='RESEARCH_ONLY' or (s['start'],s['end'])!=(start,end) or s['attempted']!=base['attempted'] or s['universe']!=base['universe']:
            raise ValueError('incompatible research snapshot')
        rows=s['results']
        if len(rows)!=s['signal_count'] or len({r['id'] for r in rows})!=len(rows):raise ValueError('invalid signals')
        for r in rows:
            if r['signal_date'] not in position or r['status'] not in ('closed','pending','expired','open'):raise ValueError('invalid signal')
            if r['status']=='closed' and (not math.isfinite(r['net_return']) or not r['signal_date']<r['entry_date']<=r['exit_date']<=end):raise ValueError('invalid outcome')
            events[(r['code'],r['signal_date'])].add(method)
        rows_by_method[method]=rows
    out={}
    for method,rows in rows_by_method.items():
        groups={}
        for window in (0,5):
            categories=defaultdict(list)
            for r in rows:
                i=position[r['signal_date']]
                others=set()
                for day in sessions[max(0,i-window):i+1]:
                    others.update(events.get((r['code'],day),set()))
                others.discard(method)
                categories['recorded_other_method' if others else 'no_recorded_other_method'].append(r)
            groups[str(window)]={k:summary(categories[k]) for k in ('recorded_other_method','no_recorded_other_method')}
        out[method]=groups
    return dict(quality='DESCRIPTIVE_RESEARCH_ONLY',start=start,end=end,attempted=base['attempted'],
        unique_code_days=len(events),same_day_multi_method=sum(len(v)>1 for v in events.values()),
        same_day_three_or_more=sum(len(v)>=3 for v in events.values()),methods=out,
        limitations=['sample identity and daily eligibility not fully established by old artifacts','absence of another recorded signal is not proof of no signal','method-specific entry and exit rules retained; not pooled trades or portfolio performance','same-day and preceding 5 exchange sessions only; no future signals','overlap is exploratory, not independent validation'])

def main():
    p=argparse.ArgumentParser();p.add_argument('pattern');p.add_argument('two_week');p.add_argument('fujiko');p.add_argument('output');a=p.parse_args()
    data={k:json.loads(Path(getattr(a,k)).read_text()) for k in ('pattern','two_week','fujiko')}
    r=compare(data)
    Path(a.output).write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    print('Overlap report',json.dumps(r,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':main()
