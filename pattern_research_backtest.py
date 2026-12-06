"""Research-only rolling Pattern-0 backtest with next-session limit fills.
Current universe and vendor-adjusted histories imply survivorship/revision bias.
No official signal snapshots are written.
"""
import argparse,json,math
from pathlib import Path
import pandas as pd
import yfinance as yf
from pattern_swing_diagnostics import detect
from pattern_scorecard import levels
from price_volume_diagnostics import features
from signal_performance import evaluate,aggregate
from regime_hysteresis import history as regime_history
from benchmark_diagnostics import relative
from research_backtest_report import report

def replay(code,frame,start,end,step=1,*,benchmark=None,regimes=None):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(end)].dropna(subset=['Open','High','Low','Close','Volume'])
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    rows=[]; seen=set()
    for i in range(204,len(h),step):
        day=str(h.index[i].date())
        if day<start: continue
        past=h.iloc[:i+1]
        f=features(past,day)
        for pat in detect(past,day):
            if pat.get('side')!='long' or not 0<pat.get('gap',1)<=.02: continue
            lev=levels(pat,f['close'],f['atr14'])
            if lev is None or not lev['rr_at_least_2']: continue
            key=(pat['pattern'],pat.get('anchor'))
            if key in seen: continue
            seen.add(key)
            grade=(regimes or {}).get(day,'unknown')
            rs=None
            if benchmark is not None:
                try:rs=relative(past,benchmark,day)
                except (KeyError,ValueError):pass
            signal=dict(id=f'{code}:{day}:{key[0]}:{key[1]}',code=code,signal_date=day,
                methods=['Pattern-0-price-only-research'],regime=grade,relative_strength=rs,pattern=key[0],
                limit=lev['entry_proxy'],stop=lev['sl_proxy'],target=lev['tp1_proxy'],
                entry_sessions=5,hold_sessions=20)
            bars=[dict(date=str(d.date()),open=float(b.Open),high=float(b.High),
                        low=float(b.Low),close=float(b.Close)) for d,b in h.iloc[i+1:i+25].iterrows()]
            rows.append({**signal,**evaluate(signal,bars)})
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('universe');p.add_argument('output');p.add_argument('--start',required=True)
    p.add_argument('--end',required=True);p.add_argument('--limit',type=int,default=40)
    a=p.parse_args()
    if a.start>a.end or a.limit<1: raise ValueError('invalid range/limit')
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig').sort_values('code')
    if u.code.duplicated().any(): raise ValueError('duplicate universe')
    # Spread pilot across the sorted universe rather than only first industry.
    n=min(a.limit,len(u)); selected=u.iloc[[i*len(u)//n for i in range(n)]] if n else u
    start=pd.Timestamp(a.start)-pd.Timedelta(days=440)
    end=pd.Timestamp(a.end)+pd.Timedelta(days=1)
    rows=[];errors={};usable=0
    benchmark=None;regimes={};benchmark_error=None
    try:
        candidate=yf.Ticker('^N225').history(start=str(start.date()),end=str(end.date()),auto_adjust=False,timeout=25)
        if candidate.empty:raise ValueError('missing index history')
        last=str(candidate.Close.dropna().index[-1].date())
        if last<a.end:raise ValueError('stale index history')
        hist=regime_history(candidate,last,full_history=True)
        regimes={r['date']:r['grade'] for r in hist['history']}
        benchmark=candidate
    except Exception as e:benchmark_error=str(e)[:180]
    for code in selected.code:
        try:
            h=yf.Ticker(code+'.T').history(start=str(start.date()),end=str(end.date()),auto_adjust=True,timeout=20)
            if len(h)<205: raise ValueError('insufficient history')
            rows.extend(replay(code,h,a.start,a.end,benchmark=benchmark,regimes=regimes))
            usable+=1
        except Exception as e: errors[code]=str(e)[:180]
    gated=[r for r in rows if r['regime'] in ('A','B')]
    gated_rs=[r for r in gated if r['relative_strength'] is not None and r['relative_strength']['20']>0]
    result=dict(regime_coverage=sum(r['regime']!='unknown' for r in rows),rs_coverage=sum(r['relative_strength'] is not None for r in rows),benchmark_error=benchmark_error,
        variants={'all':aggregate(rows).get('ALL',{}),'AB_only':aggregate(gated).get('ALL',{}),'AB_positive_RS20':aggregate(gated_rs).get('ALL',{})},quality='RESEARCH_ONLY',start=a.start,end=a.end,attempted=n,usable=usable,
        universe=len(u),errors=errors,signal_count=len(rows),groups=aggregate(rows),results=rows,
        limitations=['current universe survivorship bias','vendor adjusted OHLC revisions','price-only P4 proxy','price-only historical regime and RS, no historical AVWAP/TDnet or formal score filter','no portfolio capital constraints'])
    result['validation_report']=report(rows)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('results','errors')},ensure_ascii=False))
    if not usable: raise RuntimeError('no usable backtest data')
if __name__=='__main__': main()
