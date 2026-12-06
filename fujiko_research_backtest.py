"""Sample-relative Fujiko proxy research; not proprietary full-market ranks."""
import argparse,json
from pathlib import Path
import pandas as pd
import yfinance as yf
from fujiko_momentum_diagnostics import inputs,rank_universe
from price_volume_diagnostics import features
from benchmark_diagnostics import relative
from regime_hysteresis import history as regime_history
from signal_performance import evaluate,aggregate
from research_backtest_report import report

def normalize(h,end):
    h=h.copy(); ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None:ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:end].dropna(subset=['Open','High','Low','Close','Volume'])
    if h.index.has_duplicates:raise ValueError('duplicate dates')
    return h

def replay(frames,benchmark,regimes,start,end,min_coverage=.8):
    # Benchmark trading dates define continuity. A missing day breaks phase onset.
    dates=sorted(d for d in regimes if start<=d<=end)
    previous={}; rows=[]; coverage=[]; failures=0
    for day in dates:
        candidates=[]; past_by_code={}
        for code,h in frames.items():
            try:
                past=h.loc[:day]
                if len(past)<257 or str(past.index[-1].date())!=day:continue
                candidates.append(dict(code=code,fujiko_inputs=inputs(past,day)))
                past_by_code[code]=past
            except (ValueError,KeyError,IndexError):failures+=1
        fraction=len(candidates)/len(frames) if frames else 0
        coverage.append(dict(date=day,eligible=len(candidates),fraction=fraction))
        if fraction<min_coverage:
            previous={}
            continue
        rank_universe(candidates)
        current={}
        for r in candidates:
            code=r['code']; f=r['fujiko_inputs']; phase=f['research_phase']
            current[code]=phase
            if not phase or code not in previous or previous[code]==phase:continue
            past=past_by_code[code]
            try:
                feat=features(past,day); entry=feat['close']; stop=entry-1.5*feat['atr14']
                if stop<=0:continue
                try:rs=relative(past,benchmark,day)
                except (ValueError,KeyError):rs=None
                s=dict(id=f'{code}:{day}:Fujiko',code=code,signal_date=day,methods=['Fujiko-sample-rank-research'],
                    regime=regimes[day],relative_strength=rs,phase=phase,sample_rank=f['rsr_proxy'],
                    pg_a_proxy=f['pg_a_proxy'],limit=entry,stop=stop,target=entry+2*(entry-stop),
                    entry_sessions=3,hold_sessions=20)
                bars=[dict(date=str(t.date()),open=float(b.Open),high=float(b.High),low=float(b.Low),close=float(b.Close)) for t,b in frames[code].loc[day:].iloc[1:24].iterrows()]
                rows.append({**s,**evaluate(s,bars)})
            except (ValueError,KeyError,IndexError):failures+=1
        previous=current
    return rows,coverage,failures

def main():
    p=argparse.ArgumentParser();p.add_argument('universe');p.add_argument('output');p.add_argument('--start',default='2025-01-01');p.add_argument('--end',default='2026-11-30');p.add_argument('--limit',type=int,default=160);a=p.parse_args()
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig').sort_values('code')
    if u.empty or u.code.duplicated().any() or a.limit<1 or a.start>a.end:raise ValueError('invalid universe/range')
    n=min(a.limit,len(u)); selected=u.iloc[[i*len(u)//n for i in range(n)]]
    start=str((pd.Timestamp(a.start)-pd.Timedelta(days=550)).date()); end=str((pd.Timestamp(a.end)+pd.Timedelta(days=1)).date())
    benchmark=yf.Ticker('^N225').history(start=start,end=end,auto_adjust=False,timeout=25)
    last=str(benchmark.Close.dropna().index[-1].date())
    if last<a.end:raise ValueError('stale benchmark')
    regimes={r['date']:r['grade'] for r in regime_history(benchmark,last,full_history=True)['history']}
    frames={};errors={}
    for code in selected.code:
        try:
            h=normalize(yf.Ticker(code+'.T').history(start=start,end=end,auto_adjust=True,timeout=20),a.end)
            if len(h)<257:raise ValueError('insufficient history')
            frames[code]=h
        except Exception as e:errors[code]=str(e)[:180]
    if len(frames)<n*.7:raise ValueError('insufficient sample acquisition')
    rows,coverage,failures=replay(frames,benchmark,regimes,a.start,a.end)
    r=dict(quality='RESEARCH_ONLY',start=a.start,end=a.end,attempted=n,usable=len(frames),universe=len(u),
        signal_count=len(rows),groups=aggregate(rows),validation_report=report(rows),
        phase_groups={phase:aggregate([r for r in rows if r['phase']==phase]).get('ALL',{}) for phase in ('ACE_PROXY','K_PLUS_PROXY')},
        coverage_days=len(coverage),eligible_days=sum(x['fraction']>=.8 for x in coverage),evaluation_errors=failures,
        limitations=['current universe survivorship bias','vendor adjusted OHLC revisions','sample relative ranks not full-market RSR/RSM','research phase proxies only','experimental 1.5 ATR stop, 2R target, 3-session entry and 20-session hold','no portfolio capital constraints'],
        daily_coverage=coverage,errors=errors,results=rows)
    Path(a.output).write_text(json.dumps(r,ensure_ascii=False,allow_nan=False,indent=2))
    print(json.dumps({k:v for k,v in r.items() if k not in ('results','errors','daily_coverage')},ensure_ascii=False))
if __name__=='__main__':main()
