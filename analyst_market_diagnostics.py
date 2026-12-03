"""Bounded analyst collection. Pilot snapshots never overwrite production history."""
import argparse,json,time
from pathlib import Path
import pandas as pd
import yfinance as yf
from analyst_consensus_input import collect
from analyst_split_evidence import collect_split_evidence
from analyst_vendor_revisions import collect_revisions
from analyst_revision_history import revisions,append
from analyst_hunter_diagnostics import assess

def main():
    p=argparse.ArgumentParser()
    p.add_argument('universe');p.add_argument('index');p.add_argument('output')
    p.add_argument('--history',default='data/analyst/history.json')
    p.add_argument('--limit',type=int,default=20)
    a=p.parse_args()
    idx=json.loads(Path(a.index).read_text()); asof=idx['price_date']
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig')
    if len(u)!=idx['total_rows'] or u.code.duplicated().any(): raise ValueError('universe mismatch')
    eligible=u[(u.price_date==asof)&(u.stale_sessions==0)&(u.close_adjusted>0)].sort_values('code')
    eligible_count=len(eligible)
    if a.limit: eligible=eligible.head(a.limit)
    h=Path(a.history)
    history=json.loads(h.read_text()) if h.exists() else {}
    rows=[]
    for row in eligible.itertuples():
        try:
            ticker=yf.Ticker(row.code+'.T')
            result=collect(ticker,float(row.close_adjusted))
            d=result['inputs']
            d.update(collect_revisions(ticker,asof))
            if d.get('target_mean') is not None:
                d.update(collect_split_evidence(ticker,asof))
            # Vendor split evidence is research only; formal revisions remain unknown.
            d.update(revisions(history.get(row.code,{}),asof,d))
            if d.get('quote_aligned') and d.get('target_mean') is not None:
                d['observed_at']=result['observed_at']
                history[row.code]=append(history.get(row.code,{}),asof,d)
            rows.append(dict(code=row.code,status='ok',observed_at=result['observed_at'],inputs=d,assessment=assess(d)))
        except Exception as e:
            rows.append(dict(code=row.code,status='unavailable',reason=str(e)[:180]))
        time.sleep(.4)
    fields=['analyst_count','consensus_5_bullish','target_mean','target_revision_1m','target_revision_3m','eps_revision_1m','upgrades','downgrades']
    coverage={k:sum(x.get('inputs',{}).get(k) is not None for x in rows) for k in fields}
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    for name,value in [('rows.json',rows),('history.json',history),('index.json',dict(asof=asof,quality='DIAGNOSTIC_ONLY',universe=len(u),eligible=eligible_count,attempted=len(rows),history_codes=len(history),history_observations=sum(len(v) for v in history.values()),usable=sum(x['status']=='ok' for x in rows),basic_gate=sum(x.get('assessment',{}).get('basic_gate',False) for x in rows),official_pass_count=None,field_coverage=coverage,split_evidence_usable=sum(x.get('inputs',{}).get('corporate_actions_checked',False) for x in rows),consensus_usable=sum(x.get('inputs',{}).get('analyst_count',0) is not None and x.get('inputs',{}).get('analyst_count',0)>0 and x.get('inputs',{}).get('consensus_5_bullish') is not None for x in rows),coverage='PILOT' if a.limit else 'ELIGIBLE_ATTEMPT'))]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    if not any(x.get('inputs',{}).get('analyst_count') and x.get('inputs',{}).get('consensus_5_bullish') is not None for x in rows): raise RuntimeError('no usable analyst data')
if __name__=='__main__': main()
