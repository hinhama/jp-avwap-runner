"""Same-session EP timing evidence, not formal grade or order permission."""
import argparse,json,math
from pathlib import Path
import pandas as pd
import yfinance as yf
from benchmark_diagnostics import relative
from shared_price_history import load
from nikkei_history import acquire

def technical_row(r):
    if r.get('status')!='ok':return dict(status='UNAVAILABLE',official_grade=None)
    a=r.get('avwap',{});values=a.get('values',{})
    anchors={k:{x:values.get(k,{}).get(x) for x in ('value','gap','above','slope5','quality','verified','event_verified')} for k in ('y','e','s')}
    slopes=[v['slope5'] for v in anchors.values() if v['quality']=='ENDPOINT_MATCH_RESEARCH' and isinstance(v['slope5'],(int,float)) and math.isfinite(v['slope5'])]
    gaps=[v['gap'] for v in anchors.values() if isinstance(v['gap'],(int,float)) and math.isfinite(v['gap'])]
    event=a.get('tdnet_event',{})
    return dict(status='RESEARCH_ONLY',close=r.get('close'),avwap=anchors,above_count=sum(x>0 for x in gaps) if len(gaps)==3 else None,
        rising_count=sum(x>0 for x in slopes) if len(slopes)==3 else None,
        avwap_research_grade=a.get('grade_diagnostics',{}).get('research_grade'),
        e_event_verified=event.get('event_verified'),latest_release_verified=event.get('latest_release_verified'),
        nikkei_relative=r.get('relative_strength'),official_grade=None)

def join(fin,idx,rows,price_root,topix=None,proxy=None):
    if fin['quality']!='EP_FINANCIAL_COMPLETION_RESEARCH_ONLY' or idx['quality']!='DIAGNOSTIC_ONLY' or fin['asof']!=idx['asof'] or idx['coverage']!='FULL_ATTEMPT' or idx['provider_outage'] or idx['attempted']!=idx['universe'] or len(rows)!=idx['universe']:raise ValueError('incomplete or stale source')
    lookup={r['code']:r for r in rows}
    if len(lookup)!=len(rows):raise ValueError('duplicate technical rows')
    asof=fin['asof'];market=idx['market'].get('hysteresis',{})
    regime=market.get('research_grade') if market.get('asof')==asof else None
    out=[]
    for f in fin['rows']:
        code=f['code'];t=technical_row(lookup.get(code,{}))
        for name,b in [('topix_relative',topix),('topix_etf_proxy_relative',proxy)]:
            t[name]=None
            if b is None:continue
            try:
                h=load(price_root,code,asof)
                if t.get('close') is None or abs(float(h.Close.iloc[-1])/t['close']-1)>.001:raise ValueError('price basis mismatch')
                t[name]=relative(h,b,asof)
            except (KeyError,ValueError,TypeError,OSError) as e:t[name+'_error']=str(e)[:120]
        # A provisional C regime can defer entry, not certify an investment grade.
        t['research_market_regime']=regime
        t['timing_status']='DEFER_NEW_BUY_RESEARCH' if regime=='C' else 'WATCH_ONLY'
        out.append(dict(code=code,**t,official_pass=None,official_buy_permission=None))
    return dict(asof=asof,quality='EP_MARKET_EVIDENCE_ONLY',selected=len(out),topix_usable=sum(r['topix_relative'] is not None for r in out),
        topix_etf_proxy_usable=sum(r['topix_etf_proxy_relative'] is not None for r in out),avwap_position_usable=sum(r.get('above_count') is not None for r in out),
        avwap_slope_usable=sum(r.get('rising_count') is not None for r in out),market_regime=regime,official_pass_count=None,rows=out)

def main():
    p=argparse.ArgumentParser();p.add_argument('financial');p.add_argument('technical');p.add_argument('prices');p.add_argument('output');a=p.parse_args()
    fin=json.loads(Path(a.financial).read_text());root=Path(a.technical);idx=json.loads((root/'index.json').read_text());rows=json.loads((root/'all.json').read_text())
    topix=proxy=None;errors={}
    for ticker in ('^TOPX','1306.T'):
        try:
            h,source=acquire(yf.Ticker(ticker),fin['asof'])
            if ticker=='^TOPX':topix=h
            else:proxy=h
        except Exception as e:errors[ticker]=str(e)[:120]
    result=join(fin,idx,rows,a.prices,topix,proxy);result['benchmark_errors']=errors
    result['benchmark_note']='TOPIX index ^TOPX; 1306 ETF separately labeled proxy; Nikkei comparison is not TOPIX.'
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP market join',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    for r in result['rows']:print('EP timing row',json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
