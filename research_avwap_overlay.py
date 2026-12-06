"""Historical Y/S AVWAP overlay; never a formal Y/E/S gate."""
import argparse,json,math
from pathlib import Path
from collections import defaultdict,Counter
import pandas as pd
import yfinance as yf
import exchange_calendars as xc
from research_backtest_report import summary

def assess(frame,day):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None:ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:day,['High','Low','Close','Volume']]
    if h.index.has_duplicates or h.empty or h.index[-1]!=pd.Timestamp(day):raise ValueError('stale or duplicate history')
    cal=xc.get_calendar('XTKS')
    year_sessions=cal.sessions_in_range(day[:4]+'-01-01',day)
    expected=pd.DatetimeIndex([pd.Timestamp(x.date()) for x in year_sessions])
    if not len(expected):raise ValueError('no year sessions')
    year=h.loc[expected[0]:]
    if not year.index.equals(expected):raise ValueError('incomplete year history')
    tail=h.tail(121)
    sessions=cal.sessions_in_range(str(tail.index[0].date()),day)
    if len(tail)!=121 or not tail.index.equals(pd.DatetimeIndex([pd.Timestamp(x.date()) for x in sessions])):raise ValueError('incomplete swing history')
    used=h.loc[min(year.index[0],tail.index[0]):]
    if not used.apply(lambda x:x.map(math.isfinite)).all().all() or (used.Low<=0).any() or (used.High<used.Close).any() or (used.Low>used.Close).any() or (used.Volume<=0).any():raise ValueError('invalid bars')
    swing=tail.iloc[:-1].Low.idxmin()
    close=float(h.Close.iloc[-1])
    values={}
    for k,anchor in [('y',year.index[0]),('s',swing)]:
        s=h.loc[anchor:]
        def weighted(a):
            return float((((a.High+a.Low+a.Close)/3)*a.Volume).sum()/a.Volume.sum())
        v=weighted(s)
        slope=v/weighted(s.iloc[:-5])-1 if len(s)>5 else None
        values[k]=dict(anchor=str(anchor.date()),value=v,gap=close/v-1,slope5=slope)
    return dict(quality='YS_RESEARCH_ONLY',values=values,above_both=all(v['gap']>0 for v in values.values()),
        rising_both=all(v['slope5'] is not None and v['slope5']>0 for v in values.values()),e=None,official_grade=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('pattern');p.add_argument('two_week');p.add_argument('fujiko');p.add_argument('output');a=p.parse_args()
    data={k:json.loads(Path(getattr(a,k)).read_text()) for k in ('pattern','two_week','fujiko')}
    base=data['pattern']
    for s in data.values():
        if s.get('quality')!='RESEARCH_ONLY' or (s['start'],s['end'])!=(base['start'],base['end']):raise ValueError('incompatible source')
    requests=defaultdict(set)
    for s in data.values():
        for r in s['results']:requests[r['code']].add(r['signal_date'])
    evidence={};errors=Counter()
    start=str((pd.Timestamp(base['start'])-pd.Timedelta(days=550)).date());end=str((pd.Timestamp(base['end'])+pd.Timedelta(days=1)).date())
    for code,days in sorted(requests.items()):
        try:
            h=yf.Ticker(code+'.T').history(start=start,end=end,auto_adjust=True,timeout=25)
        except Exception as e:
            errors['fetch:'+type(e).__name__]+=len(days);continue
        for day in sorted(days):
            try:evidence[(code,day)]=assess(h,day)
            except (ValueError,KeyError,IndexError,TypeError) as e:errors[str(e)[:100]]+=1
    results={};details=[]
    for name,s in data.items():
        rows=s['results']
        known=[r for r in rows if (r['code'],r['signal_date']) in evidence]
        ab=[r for r in known if r['regime'] in ('A','B')]
        def ev(r):return evidence[(r['code'],r['signal_date'])]
        variants={'all_covered':known,'AB_covered':ab,'AB_above_both':[r for r in ab if ev(r)['above_both']],
            'AB_not_above_both':[r for r in ab if not ev(r)['above_both']],
            'AB_above_rising_both':[r for r in ab if ev(r)['above_both'] and ev(r)['rising_both']]}
        results[name]=dict(total=len(rows),covered=len(known),variants={k:summary(v) for k,v in variants.items()})
        details.extend(dict(method=name,id=r['id'],code=r['code'],signal_date=r['signal_date'],evidence=ev(r)) for r in known)
    result=dict(quality='YS_RESEARCH_ONLY',start=base['start'],end=base['end'],unique_requested=sum(map(len,requests.values())),
        unique_covered=len(evidence),errors=dict(errors),methods=results,official_grade=None,
        limitations=['Y and S only, historical earnings anchor unavailable','vendor-adjusted histories downloaded separately from original replay','comparison within covered subset; no historical universe or official AVWAP grade'],details=details)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    print('YS AVWAP research',json.dumps({k:v for k,v in result.items() if k!='details'},ensure_ascii=False))
    if not evidence:raise ValueError('no usable AVWAP evidence')
if __name__=='__main__':main()
