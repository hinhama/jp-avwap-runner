"""Historical dividend yield and price diagnostics; never a formal Hunter pass.
Yahoo distributions can include special dividends and revised/split-adjusted history.
No company forecast, dividend policy or cash-flow claim is made here.
"""
from collections import Counter
import argparse, json, math, re, time
from pathlib import Path
import pandas as pd
import yfinance as yf
from dividend_forecast_gate import assess as assess_forecast
from dividend_market_overlay import load as load_market, assess as assess_market
from dividend_evidence_join import load as load_candidates, assess as assess_candidates
from dividend_readiness import assess as assess_readiness, summarize as summarize_readiness

def normalize_raw(h, asof):
    h=h.copy()
    if not {'Close','Dividends'}.issubset(h.columns):
        raise ValueError('missing price/distribution fields')
    h=h[['Close','Dividends']]
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)].dropna(subset=['Close'])
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    if h.empty: raise ValueError('empty raw history')
    for col in h:
        h[col]=pd.to_numeric(h[col],errors='coerce')
        if not h[col].map(math.isfinite).all(): raise ValueError('invalid raw data')
    if (h.Close<=0).any() or (h.Dividends<0).any(): raise ValueError('invalid raw data')
    return h

def merge_recent(long, recent, asof):
    """Extend raw history only with overlapping, consistent raw observations."""
    a,b=normalize_raw(long,asof),normalize_raw(recent,asof)
    if b.index[-1]!=pd.Timestamp(asof): raise ValueError('stale close')
    overlap=a.index.intersection(b.index)
    if len(overlap)<3 or a.index[-1] not in overlap:
        raise ValueError('insufficient recent overlap')
    for col in ('Close','Dividends'):
        if not ((a.loc[overlap,col]-b.loc[overlap,col]).abs()<=1e-6*(1+a.loc[overlap,col].abs())).all():
            raise ValueError('raw overlap conflict')
    import exchange_calendars as xc
    cal=xc.get_calendar('XTKS')
    expected=pd.DatetimeIndex(cal.sessions_in_range(a.index[-1],pd.Timestamp(asof)))
    if expected.tz is not None: expected=expected.tz_localize(None)
    if not expected.isin(b.index).all(): raise ValueError('missing recent session')
    return pd.concat([a,b.loc[b.index>a.index[-1]]])

def download_raw(codes, **window):
    return yf.download([code+'.T' for code in codes], interval='1d',
                       auto_adjust=False, actions=True, group_by='ticker',
                       threads=4, progress=False, timeout=20, **window)

def recover_recent(long_batch, codes, asof, long_single=False):
    # Try the same explicitly bounded chart window used by the price pipeline.
    # A relative range is a separate vendor request and can have different cache freshness.
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    windows=(
        ('raw_recent_exact_session', dict(start=str((end-pd.Timedelta(days=45)).date()), end=str(end.date()))),
        ('raw_recent_relative_range', dict(period='1mo')),
    )
    pending=list(codes)
    recovered, reasons, observations = {}, {}, Counter()
    for source,window in windows:
        if not pending: break
        requested=pending
        pending=[]
        try:
            recent=download_raw(requested, **window)
        except Exception as exc:
            for code in requested: reasons[code]='recent request failed: '+type(exc).__name__
            pending=requested
            continue
        for code in requested:
            try:
                frame=ticker_frame(recent,code,len(requested)==1)
                raw=normalize_raw(frame,asof)
                observations[(source,str(raw.index[-1].date()))]+=1
                recovered[code]=(merge_recent(ticker_frame(long_batch,code,long_single),raw,asof),source)
                reasons.pop(code,None)
            except (KeyError,TypeError,ValueError) as exc:
                reasons[code]=str(exc)
                pending.append(code)
    return recovered, reasons, observations

def ticker_frame(h, code, single=False):
    return h[code+'.T'] if isinstance(h.columns,pd.MultiIndex) and code+'.T' in h.columns.get_level_values(0) else (h if single and not isinstance(h.columns,pd.MultiIndex) else pd.DataFrame())

def metrics(h, asof):
    end=pd.Timestamp(asof)
    h=h.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:end]
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    if not {'Close','Dividends'}.issubset(h.columns): raise ValueError('missing price/distribution fields')
    h=h.dropna(subset=['Close'])
    if h.empty or h.index[-1]!=end: raise ValueError('stale close')
    c=pd.to_numeric(h.Close,errors='coerce')
    d=pd.to_numeric(h.Dividends,errors='coerce')
    if not c.map(math.isfinite).all() or (c<=0).any() or not d.map(math.isfinite).all() or (d<0).any():
        raise ValueError('invalid price/distribution')
    if len(c)<252 or (end-c.index[0]).days<365: raise ValueError('short price history')
    close=float(c.iloc[-1])
    trailing=d.rolling('365D').sum()
    # A historical yield observation needs a complete preceding distribution window.
    yields=(trailing/c).loc[c.index[0]+pd.Timedelta(days=365):]
    if yields.empty: raise ValueError('short yield history')
    current=float(yields.iloc[-1])
    averages={}
    for years in (1,2,3,5):
        start=end-pd.DateOffset(years=years)
        q=yields.loc[start:]
        if len(q)>=years*220 and yields.index[0]<=start+pd.Timedelta(days=7):
            averages[str(years)]=float(q.mean())
    if not averages: raise ValueError('no complete annual yield window')
    avg=max(averages.values())
    high=float(yields.quantile(.9))
    dist=float(trailing.iloc[-1])
    # Diagnostic prices use trailing distributions, not official forecast ordinary dividends.
    start_price=dist/avg if avg>0 else None
    strong_price=dist/high if high>=avg and high>0 else None
    low=float(c.tail(252).min())
    ma={str(n):float(c.tail(n).mean()) for n in (5,25,75,200)}
    return dict(status='ok',close=close,distribution_365d=dist,
                trailing_yield=current,historical_mean_yields=averages,
                historical_yield_p90=high,proxy_start_price=start_price,
                proxy_strong_price=strong_price,
                near_52w_close_low=close/low-1,ma=ma,
                watch=bool(dist>0 and avg>0 and current>=avg),
                decision='diagnostic_only')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('universe');p.add_argument('index');p.add_argument('output')
    p.add_argument('--limit',type=int,default=0)
    a=p.parse_args()
    idx=json.loads(Path(a.index).read_text())
    asof=idx['price_date']
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig')
    if len(u)!=idx['total_rows'] or u.code.duplicated().any() or not u.code.map(lambda x:isinstance(x,str) and bool(re.fullmatch(r'[0-9A-Z]{4}',x))).all():
        raise ValueError('invalid universe')
    u=u.sort_values('code')
    if a.limit: u=u.head(a.limit)
    evidence_path=Path('data/dividend_evidence/verified.json')
    evidence=json.loads(evidence_path.read_text()) if evidence_path.exists() else {}
    market={}; technical={}; market_error=None
    try: market,technical=load_market('shared_technical',asof,idx['total_rows'])
    except (OSError,ValueError,KeyError,TypeError) as e: market_error=str(e)[:180]
    candidate_data,candidate_coverage,candidate_errors=load_candidates('shared_dividend_tdnet','shared_dividend_edinet')
    rows=[]
    history_dir=Path(a.output)/'history'/asof
    history_dir.mkdir(parents=True,exist_ok=True)
    observed_dates=Counter()
    recent_observed=Counter()
    consecutive_empty=0
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    start=end-pd.DateOffset(years=6,days=14)
    for i in range(0,len(u),40):
        batch=u.iloc[i:i+40]
        try:
            h=download_raw(batch.code,start=str(start.date()),end=str(end.date()))
        except Exception:
            h=pd.DataFrame()
        consecutive_empty=consecutive_empty+1 if h.empty or h.dropna(how='all').empty else 0
        if consecutive_empty>=3:
            print('DATA_PROVIDER_OUTAGE: three empty batches; stopping rather than publishing misleading results',flush=True)
            break
        # A separate short-range request can be fresher than a cached six-year response.
        # Never synthesize a raw close or assume a missing dividend is zero.
        needs=[]
        for code in batch.code:
            try:
                raw=normalize_raw(ticker_frame(h,code,len(batch)==1),asof)
                if raw.index[-1]!=pd.Timestamp(asof): needs.append(code)
            except (ValueError,KeyError,TypeError): pass
        recovered,recovery_errors,recent_dates=recover_recent(h,needs,asof,len(batch)==1)
        recent_observed.update(recent_dates)
        for _,r in batch.iterrows():
            row=dict(code=r.code,name=str(r.get('name','')),decision='diagnostic_only')
            try:
                frame=ticker_frame(h,r.code,len(batch)==1)
                if 'Close' in frame and frame.Close.notna().any():
                    observed_dates[str(frame.Close.dropna().index[-1].date())]+=1
                try:
                    row.update(metrics(frame,asof))
                    row['history_source']='batch_explicit_range'
                except ValueError as exc:
                    if str(exc)!='stale close': raise
                    if r.code not in recovered:
                        raise ValueError(recovery_errors.get(r.code,'stale close')) from exc
                    frame,source=recovered[r.code]
                    row.update(metrics(frame,asof))
                    row['history_source']=source
                saved=frame[['Close','Dividends']].copy()
                ix=pd.DatetimeIndex(saved.index)
                if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
                saved.index=ix.normalize()
                saved=saved.sort_index().loc[:asof].dropna(subset=['Close'])
                saved.to_csv(history_dir/(r.code+'.csv.gz'),index_label='Date',compression='gzip')
            except Exception as e: row.update(status='unavailable',reason=str(e)[:180],watch=False)
            row['forecast_research']=assess_forecast(row,evidence.get(r.code),asof)
            row['market_overlay']=assess_market(technical.get(r.code),market,asof)
            row['evidence_candidates']=assess_candidates(r.code,candidate_data,asof,row.get('close') if row.get('status')=='ok' else None)
            row['readiness']=assess_readiness(row)
            rows.append(row)
        print('attempted',len(rows),'of',len(u),flush=True)
        time.sleep(1)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    ok=sum(r['status']=='ok' for r in rows)
    watch=sorted([r for r in rows if r['watch']],key=lambda r:(-r['trailing_yield'],r['code']))
    result=dict(asof=asof,quality='DIAGNOSTIC_ONLY',universe=idx['total_rows'],
                attempted=len(rows),usable=ok,unavailable=len(rows)-ok,
                watch_count=len(watch),official_pass_count=None,
                forecast_usable=sum('forecast_ordinary_yield' in r['forecast_research'] for r in rows),
                verified_evidence_rows=len(evidence),
                basis='historical distributions incl possible special dividends; no forecast or CF validation',
                coverage='FULL_ATTEMPT' if len(rows)==idx['total_rows'] else 'PILOT')
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (out/'all.json').write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False))
    for i in range(0,len(watch),50):
        (out/f'part-{i//50:03d}.json').write_text(json.dumps(watch[i:i+50],ensure_ascii=False,allow_nan=False))
    result['failure_reasons']=dict(Counter(r.get('reason','unknown') for r in rows if r['status']!='ok'))
    result['provider_outage']=consecutive_empty>=3
    result['market_overlay_error']=market_error
    result['market_overlay_counts']=dict(Counter(r['market_overlay']['timing_research'] for r in rows))
    result['candidate_source_coverage']=candidate_coverage
    result['candidate_source_errors']=candidate_errors
    result['candidate_join_counts']={k:sum(bool(r['evidence_candidates'].get(k)) for r in rows) for k in ('tdnet_documents','annual_documents','annual_candidate','forecast_conflict','component_candidates')}
    result['candidate_join_counts']['forecast_total_dps_candidate']=sum(r['evidence_candidates'].get('forecast_total_dps_candidate') is not None for r in rows)
    queue,readiness_summary=summarize_readiness(rows)
    (out/'verification_queue.json').write_text(json.dumps(queue,ensure_ascii=False,allow_nan=False))
    result['readiness']=readiness_summary
    result['history_saved']=len(list(history_dir.glob('*.csv.gz')))
    result['history_basis']='Yahoo auto_adjust=False close and vendor distributions; revised history, not point-in-time'
    result['observed_batch_last_dates']=dict(observed_dates)
    result['recent_windows_observed_dates']={source+' '+day:n for (source,day),n in recent_observed.items()}
    result['history_sources']=dict(Counter(r.get('history_source','unavailable') for r in rows))
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
    if consecutive_empty>=3: raise RuntimeError('data provider outage; incomplete scan')
    if not ok: raise RuntimeError('no usable historical data')
if __name__=='__main__': main()
