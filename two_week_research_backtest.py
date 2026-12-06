"""Research-only 2W replay; no formal gate 1/3/4 certification."""
import argparse,json
from pathlib import Path
import pandas as pd
import yfinance as yf
from price_volume_diagnostics import features
from two_week_diagnostics import assess
from regime_hysteresis import history as regime_history
from benchmark_diagnostics import relative
from signal_performance import evaluate,aggregate
from research_backtest_report import report

def replay(code,frame,start,end,benchmark=None,regimes=None):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None:ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:end].dropna(subset=['Open','High','Low','Close','Volume'])
    if h.index.has_duplicates:raise ValueError('duplicate dates')
    rows=[];previous=False
    for i in range(251,len(h)):
        day=str(h.index[i].date())
        if day<start:continue
        past=h.iloc[:i+1];f=features(past,day)
        d=assess(past,day,f);watch=d['research_watch']
        fresh=watch and not previous
        previous=watch
        if not fresh:continue
        # Experimental risk model, not registered 2W entry/exit rules.
        entry=f['close'];stop=entry-1.5*f['atr14']
        if stop<=0:continue
        rs=None
        if benchmark is not None:
            try:rs=relative(past,benchmark,day)
            except (ValueError,KeyError):pass
        s=dict(id=f'{code}:{day}:2W',code=code,signal_date=day,methods=['2W-price-only-research'],
            regime=(regimes or {}).get(day,'unknown'),relative_strength=rs,limit=entry,stop=stop,
            target=entry+2*(entry-stop),entry_sessions=3,hold_sessions=10)
        bars=[dict(date=str(t.date()),open=float(b.Open),high=float(b.High),low=float(b.Low),close=float(b.Close)) for t,b in h.iloc[i+1:i+14].iterrows()]
        rows.append({**s,**evaluate(s,bars)})
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('universe');p.add_argument('output');p.add_argument('--start',default='2025-01-01');p.add_argument('--end',default='2026-11-30');p.add_argument('--limit',type=int,default=160);a=p.parse_args()
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig').sort_values('code')
    if u.code.duplicated().any() or a.limit<1 or a.start>a.end:raise ValueError('invalid universe or range')
    n=min(a.limit,len(u));selected=u.iloc[[i*len(u)//n for i in range(n)]]
    start=str((pd.Timestamp(a.start)-pd.Timedelta(days=550)).date());end=str((pd.Timestamp(a.end)+pd.Timedelta(days=1)).date())
    benchmark=None;regimes={};errors={};rows=[];usable=0
    try:
        h=yf.Ticker('^N225').history(start=start,end=end,auto_adjust=False,timeout=25)
        last=str(h.Close.dropna().index[-1].date())
        if last<a.end:raise ValueError('stale benchmark')
        regimes={r['date']:r['grade'] for r in regime_history(h,last,full_history=True)['history']}
        benchmark=h
    except Exception as e:errors['benchmark']=str(e)[:180]
    for code in selected.code:
        try:
            h=yf.Ticker(code+'.T').history(start=start,end=end,auto_adjust=True,timeout=20)
            if len(h)<252:raise ValueError('insufficient history')
            rows.extend(replay(code,h,a.start,a.end,benchmark,regimes));usable+=1
        except Exception as e:errors[code]=str(e)[:180]
    r=dict(quality='RESEARCH_ONLY',start=a.start,end=a.end,attempted=n,usable=usable,universe=len(u),
        signal_count=len(rows),regime_coverage=sum(x['regime']!='unknown' for x in rows),
        groups=aggregate(rows),validation_report=report(rows),errors=errors,results=rows,
        limitations=['current universe survivorship bias','vendor adjusted OHLC revisions','price-only research_watch, missing fundamental, catalyst, support and session VWAP gates','experimental 1.5 ATR stop / 2R target, 3-day entry and 10-day hold','no portfolio capital constraints'])
    Path(a.output).write_text(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2))
    print(json.dumps({k:v for k,v in r.items() if k not in ('errors','results')},ensure_ascii=False))
    if not usable:raise ValueError('no usable data')
if __name__=='__main__':main()
