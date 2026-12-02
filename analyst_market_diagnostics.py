"""Bounded analyst collection. Pilot snapshots never overwrite production history."""
import argparse,json,time
from pathlib import Path
import pandas as pd
import yfinance as yf
from analyst_consensus_input import collect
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
            # Until share-basis verification is implemented, target revisions remain unknown.
            d.update(revisions(history.get(row.code,{}),asof,d))
            if d.get('quote_aligned'):
                history[row.code]=append(history.get(row.code,{}),asof,d)
            rows.append(dict(code=row.code,status='ok',observed_at=result['observed_at'],inputs=d,assessment=assess(d)))
        except Exception as e:
            rows.append(dict(code=row.code,status='unavailable',reason=str(e)[:180]))
        time.sleep(.4)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    for name,value in [('rows.json',rows),('history.json',history),('index.json',dict(asof=asof,quality='DIAGNOSTIC_ONLY',universe=len(u),attempted=len(rows),usable=sum(x['status']=='ok' for x in rows),basic_gate=sum(x.get('assessment',{}).get('basic_gate',False) for x in rows),official_pass_count=None,coverage='PILOT' if a.limit else 'ELIGIBLE_ATTEMPT'))]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    if not any(x['status']=='ok' for x in rows): raise RuntimeError('no usable analyst data')
if __name__=='__main__': main()
