"""Full-universe technical research diagnostics. Not an order or formal pass."""
from collections import Counter
from shared_price_history import load as load_shared_price
import argparse,json,re,time,math
from pathlib import Path
import pandas as pd
import yfinance as yf
from price_volume_diagnostics import features
from pattern_swing_diagnostics import detect
from pattern_completion import completed, previous_session
from pattern_scorecard import assess, operational as pattern_operational, OPERATIONAL_VERSION as PATTERN_VERSION
from two_week_diagnostics import assess as assess_two_week, operational as two_week_operational, OPERATIONAL_VERSION as TWO_WEEK_VERSION
from financial_shared_reader import load as load_financial
from kabuoji_quality_diagnostics import assess as assess_quality, long_term as kabuoji_weekly, operational as kabuoji_operational, OPERATIONAL_VERSION as KABUOJI_VERSION
from fujiko_momentum_diagnostics import inputs as fujiko_inputs, rank_universe, operational as fujiko_operational, OPERATIONAL_VERSION
from fujiko_phase_history import update as update_phases, load as load_phases
from momentum_diagnostics import momentum, close_momentum
from benchmark_diagnostics import benchmark, relative
from nikkei_history import acquire as acquire_nikkei
from pattern_evidence import avwap_evidence
from avwap_history_diagnostics import enrich as enrich_avwap
from avwap_grade_diagnostics import grade_avwap
from regime_hysteresis import history as regime_history
from tdnet_evidence import load as load_tdnet, match as match_tdnet, apply as apply_tdnet

def classify(f):
    m=f['ma']; c=f['close']
    contraction=f['atr_contraction']
    return dict(
        breakout_watch=bool(f['breakout20'] and f['relative_volume']>=1.5 and c>m['25'] and f['ma25_rising']),
        compression_watch=bool(-.05<=f['distance20_high']<=0 and contraction is not None and contraction<=.8 and c>m['25']),
        trend_watch=bool(c>m['50']>m['200'] and f['ma25_rising']),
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
    end=pd.Timestamp(asof)+pd.Timedelta(days=1)
    start=end-pd.Timedelta(days=440)
    benchmark_frame=None
    market={'quality':'UNAVAILABLE','official_grade':None}
    try:
        candidate,source=acquire_nikkei(yf.Ticker('^N225'),asof)
        market=benchmark(candidate,asof)
        market['history_request']=source
        benchmark_frame=candidate
        try:
            market['momentum']=momentum(candidate,asof)
        except (KeyError,ValueError) as e:
            try:
                market['momentum']=close_momentum(candidate,asof)
                market['momentum']['ohlc_unavailable_reason']=str(e)[:180]
            except (KeyError,ValueError) as exc:
                market['momentum']={'quality':'UNAVAILABLE','reason':str(exc)}
        try:
            market['hysteresis']=regime_history(candidate,asof)
        except ValueError as e:
            market['hysteresis']={'quality':'UNAVAILABLE','reason':str(e)}
    except Exception as e:
        market={'quality':'UNAVAILABLE','official_grade':None,'reason':str(e)[:180]}
    tdnet={}; tdnet_run=None
    try:
        ti,tdnet=load_tdnet('data/tdnet/index.json','data/tdnet/avwap_verification.csv')
        tdnet_run=ti['run_id']
    except (OSError,ValueError,KeyError) as e:
        print('TDnet unavailable:',str(e),flush=True)
    rows=[]
    consecutive_empty=0
    for i in range(0,len(u),40):
        batch=u.iloc[i:i+40]
        shared={}
        for code in batch.code:
            try: shared[code]=load_shared_price('shared_price_artifacts',code,asof)
            except (OSError,ValueError,KeyError): pass
        missing=[c+'.T' for c in batch.code if c not in shared]
        try:
            h=yf.download(missing,start=str(start.date()),end=str(end.date()),
                          auto_adjust=False,group_by='ticker',threads=4,progress=False,timeout=20) if missing else pd.DataFrame()
        except Exception:
            h=pd.DataFrame()
        consecutive_empty=consecutive_empty+1 if not shared and (h.empty or h.dropna(how='all').empty) else 0
        if consecutive_empty>=3:
            print('DATA_PROVIDER_OUTAGE: three empty batches; stopping rather than publishing misleading results',flush=True)
            break
        for _,r in batch.iterrows():
            row=dict(code=r.code,name=str(r.get('name','')),decision='diagnostic_only')
            try:
                frame=shared.get(r.code)
                row['price_basis']='AVWAP_ADJUSTED_RESEARCH' if frame is not None else 'YAHOO_UNADJUSTED'
                if frame is None: frame=h[r.code+'.T'] if isinstance(h.columns,pd.MultiIndex) else (h if len(missing)==1 else pd.DataFrame())
                f=features(frame,asof)
                row.update(status='ok',**f)
                row.update(classify(f))
                try:
                    row['kabuoji_weekly']=kabuoji_weekly(frame,asof)
                except (ValueError,KeyError,TypeError) as e:
                    row['kabuoji_weekly_error']=str(e)[:180]
                try:
                    row['two_week_research']=assess_two_week(frame,asof,f)
                except (ValueError,KeyError,TypeError) as e:
                    row['two_week_error']=str(e)[:180]
                try:
                    row['fujiko_inputs']=fujiko_inputs(frame,asof)
                except (ValueError,KeyError,TypeError) as e:
                    row['fujiko_error']=str(e)[:180]
                f['avwap']=enrich_avwap(avwap_evidence(r,asof,f['close']),r,frame,asof)
                f['avwap']=apply_tdnet(f['avwap'],match_tdnet(r,tdnet,asof))
                f['avwap']['grade_diagnostics']=grade_avwap(f['avwap'])
                row['avwap']=f['avwap']
                try:
                    f['momentum']=momentum(frame,asof)
                    row['momentum']=f['momentum']
                except (ValueError,KeyError,TypeError) as e:
                    row['momentum_error']=str(e)[:180]
                if benchmark_frame is not None:
                    try:
                        f['relative_strength']=relative(frame,benchmark_frame,asof)
                        f['market']=market
                        row['relative_strength']=f['relative_strength']
                    except (ValueError,KeyError,TypeError) as e:
                        row['relative_strength_error']=str(e)[:180]
                try:
                    row['patterns']=[{**pat,'assessment':assess(pat,f)} for pat in detect(frame,asof)]
                    prior=previous_session(frame.dropna(subset=['Close','Volume']),asof)
                    row['completed_patterns']=completed(detect(frame,prior),frame,asof)
                    # Use the already known recent structural support; no future bar.
                    for pat in row['completed_patterns']:
                        pat['recent_support']=f['prior10_low']
                    row['pattern_status']='ok'
                except (ValueError,KeyError,TypeError) as e:
                    row['patterns']=[]
                    row['pattern_status']='unavailable'
                    row['pattern_error']=str(e)[:180]
            except Exception as e:
                row.update(status='unavailable',reason=str(e)[:180])
            rows.append(row)
        print('attempted',len(rows),'of',len(u),flush=True)
        time.sleep(1)
    ok=[r for r in rows if r['status']=='ok']
    fujiko_usable=rank_universe(ok)
    phase_state=update_phases(ok,asof,load_phases('data/technical_diagnostics/phase_state.json'),len(rows)==idx['total_rows'])
    fujiko_op_usable=fujiko_operational(ok,len(rows)==idx['total_rows'] and not consecutive_empty>=3,market.get('hysteresis',{}).get('research_grade'))
    full_run=len(rows)==idx['total_rows'] and consecutive_empty<3
    for row in ok:
        if row.get('pattern_status')!='ok': continue
        for pat in row.get('patterns',[]):
            pat['operational']=pattern_operational(pat,{**row,'market':market},full_run)
        for pat in row.get('completed_patterns',[]):
            pat['operational']=pattern_operational(pat,{**row,'market':market},full_run,True)
        candidates=[p['operational'] for p in row.get('patterns',[])+row.get('completed_patterns',[])
                    if p.get('operational',{}).get('status')=='PASS']
        if candidates:
            row['pattern_operational']=max(candidates,key=lambda p:(p['score'],p['stage'],p['levels']['rr_proxy']))
        else:
            row['pattern_operational']=dict(rule_version=PATTERN_VERSION,status='NO_PASS' if full_run else 'NOT_EVALUABLE',
                                            buy_permission=False)
    financial={}; financial_error=None
    try:
        financial=load_financial('data/shared_financial',asof)
    except (OSError,ValueError,KeyError,TypeError) as e:
        financial_error=str(e)[:180]
    for row in ok:
        row['kabuoji_research']=assess_quality(financial.get(row['code']),row,asof)
        row['kabuoji_operational']=kabuoji_operational(financial.get(row['code']),row,asof,full_run,market.get('hysteresis',{}).get('research_grade'))
        row['two_week_operational']=two_week_operational(financial.get(row['code']),row,asof,full_run,market.get('hysteresis',{}).get('research_grade'))
    keys=['breakout_watch','compression_watch','trend_watch']
    watch=[r for r in ok if any(r[k] for k in keys) or r.get('patterns') or r.get('completed_patterns') or r.get('fujiko_inputs',{}).get('research_watch') or r.get('fujiko_operational',{}).get('status')=='PASS' or r.get('kabuoji_research',{}).get('research_overlap') or r.get('kabuoji_operational',{}).get('status')=='PASS' or r.get('two_week_research',{}).get('research_watch') or r.get('two_week_operational',{}).get('status')=='PASS']
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    (out/'phase_state.json').write_text(json.dumps(phase_state,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    result=dict(asof=asof,quality='DIAGNOSTIC_ONLY',universe=idx['total_rows'],attempted=len(rows),
                shared_price_usable=sum(r.get('price_basis')=='AVWAP_ADJUSTED_RESEARCH' for r in ok),
                usable=len(ok),unavailable=len(rows)-len(ok),watch_count=len(watch),
                categories={**{k:sum(r[k] for r in ok) for k in keys},
                            'swing_pattern_watch':sum(bool(r.get('patterns')) for r in ok),
                            'p5_research':sum(bool(r.get('completed_patterns')) for r in ok)},
                market=market,tdnet_run_id=tdnet_run,tdnet_event_verified=sum(r.get('avwap',{}).get('tdnet_event',{}).get('event_verified',False) for r in ok),avwap_history_usable=sum(any(v.get('quality')=='ENDPOINT_MATCH_RESEARCH' for v in r.get('avwap',{}).get('values',{}).values()) for r in ok),avwap_position_usable=sum(r.get('avwap',{}).get('quality')=='POSITION_ONLY' for r in ok),relative_strength_usable=sum('relative_strength' in r for r in ok),
                two_week_operational_version=TWO_WEEK_VERSION,
                two_week_operational_counts=dict(Counter(r.get('two_week_operational',{}).get('status','NOT_EVALUABLE') for r in rows)),
                two_week_operational_grades=dict(Counter(r['two_week_operational']['grade'] for r in ok if r.get('two_week_operational',{}).get('status')=='PASS')),
                two_week_operational_timing=dict(Counter(r['two_week_operational']['timing'] for r in ok if r.get('two_week_operational',{}).get('status')=='PASS')),
                two_week_usable=sum('two_week_research' in r for r in ok),
                two_week_watch=sum(bool(r.get('two_week_research',{}).get('research_watch')) for r in ok),
                financial_rows=len(financial),financial_error=financial_error,
                kabuoji_operational_version=KABUOJI_VERSION,
                kabuoji_operational_counts=dict(Counter(r.get('kabuoji_operational',{}).get('status','NOT_EVALUABLE') for r in rows)),
                kabuoji_operational_grades=dict(Counter(r['kabuoji_operational']['grade'] for r in ok if r.get('kabuoji_operational',{}).get('status')=='PASS')),
                kabuoji_operational_timing=dict(Counter(r['kabuoji_operational']['timing'] for r in ok if r.get('kabuoji_operational',{}).get('status')=='PASS')),
                kabuoji_usable=sum(r['kabuoji_research']['financial_research'] is not None for r in ok),
                kabuoji_fujiko_overlap=sum(bool(r['kabuoji_research'].get('research_overlap')) for r in ok),
                fujiko_operational_version=OPERATIONAL_VERSION,fujiko_operational_usable=fujiko_op_usable,
                fujiko_operational_counts=dict(Counter(r.get('fujiko_operational',{}).get('status','NOT_EVALUABLE') for r in rows)),
                fujiko_operational_grades=dict(Counter(r['fujiko_operational']['grade'] for r in ok if r.get('fujiko_operational',{}).get('status')=='PASS')),
                fujiko_operational_timing=dict(Counter(r['fujiko_operational']['timing'] for r in ok if r.get('fujiko_operational',{}).get('status')=='PASS')),
                fujiko_usable=fujiko_usable,fujiko_fresh=sum(r.get('fujiko_inputs',{}).get('freshness')=='FRESH' for r in ok),fujiko_watch=sum(bool(r.get('fujiko_inputs',{}).get('research_phase')) for r in ok),
                pattern_operational_version=PATTERN_VERSION,
                pattern_operational_counts=dict(Counter(r.get('pattern_operational',{}).get('status','NOT_EVALUABLE') for r in rows)),
                pattern_operational_stages=dict(Counter(r['pattern_operational']['stage'] for r in ok if r.get('pattern_operational',{}).get('status')=='PASS')),
                pattern_operational_timing=dict(Counter(r['pattern_operational']['timing'] for r in ok if r.get('pattern_operational',{}).get('status')=='PASS')),
                pattern_usable=sum(r.get('pattern_status')=='ok' for r in ok),official_pass_count=None,
                coverage='FULL_ATTEMPT' if len(rows)==idx['total_rows'] else 'PILOT',
                basis='OHLCV proxies; not 2W, Pattern-0 or Fujiko formal conditions',parts=[])
    (out/'all.json').write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    for i in range(0,len(watch),50):
        name=f'part-{i//50:03d}.json'
        (out/name).write_text(json.dumps(watch[i:i+50],ensure_ascii=False,allow_nan=False),encoding='utf-8')
        result['parts'].append(name)
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    result['failure_reasons']=dict(Counter(r.get('reason','unknown') for r in rows if r['status']!='ok'))
    result['provider_outage']=consecutive_empty>=3
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
    if consecutive_empty>=3: raise RuntimeError('data provider outage; incomplete scan')
    if not ok: raise RuntimeError('no usable technical data')
if __name__=='__main__': main()
