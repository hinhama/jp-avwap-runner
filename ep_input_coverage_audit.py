"""Read-only comparison of two same-session annual EP inputs."""
import csv,json,sys
from collections import Counter
from pathlib import Path
from ep_hunter_daily import annual,annual_source_issue,load_annual_period_records,number

KEYS=('ep','ep_previous','ep_two_years_ago','ep_growth','ep_ev','ev','capital',
      'spread','ep_wacc8','close','turnover20')

def reason(r,asof,records):
    if r['status']=='ok':
        issue=annual_source_issue(r,asof,records)
        if issue:return 'NOT_EVALUABLE',issue
    state,_=annual(r,asof)
    if state!='NOT_EVALUABLE':return state,state
    if r['status']!='ok':return state,'source_status:'+r['status']
    if r.get('price_date')!=asof:return state,'price_date'
    if r.get('shares_source')!='dated_share_series':return state,'share_history'
    if r.get('cf_complete','').lower()!='true':return state,'cash_flow'
    if not r.get('financial_date') or r['financial_date']>asof:return state,'financial_date'
    for k in ('ev','capital'):
        if number(r.get(k)) is None or number(r[k])<=0:return state,k
    missing=[k for k in KEYS if number(r.get(k)) is None]
    if missing:return state,'missing:'+','.join(missing)
    if r.get('base_pass','').lower() not in ('true','false'):return state,'base_pass'
    return state,'other'

def read(directory):
    directory=Path(directory)
    s=json.loads((directory/'summary.json').read_text())
    with (directory/'ep_latest.csv').open(encoding='utf-8-sig',newline='') as f:
        us=list(csv.DictReader(f))
    assert not s.get('issues') and s['shards']==20 and len(us)==s['attempted']
    assert Counter(x['status'] for x in us)==s['status']
    us=[x for x in us if len(x['code'])==4 and x['code'].isalnum() and x['code']==x['code'].upper()]
    rows={x['code']:x for x in us}
    assert len(rows)==len(us)
    return s['asof'][0],rows

def main(a,b):
    day,x=read(a); day2,y=read(b)
    assert day==day2 and x.keys()==y.keys(),'must match session and universe'
    records=load_annual_period_records()
    p={k:reason(v,day,records) for k,v in x.items()}
    q={k:reason(v,day,records) for k,v in y.items()}
    result={'session':day,'universe':len(p),'earlier_states':Counter(a for a,_ in p.values()),
            'later_states':Counter(a for a,_ in q.values()),
            'earlier_reasons':Counter(b for _,b in p.values()),
            'later_reasons':Counter(b for _,b in q.values()),
            'newly_not_evaluable':Counter(q[k][1] for k in p
                if p[k][0] in ('PASS','FAIL') and q[k][0]=='NOT_EVALUABLE'),
            'former_pass_to_not_evaluable':Counter(q[k][1] for k in p
                if p[k][0]=='PASS' and q[k][0]=='NOT_EVALUABLE'),
            'transitions':Counter(p[k][0]+' -> '+q[k][0] for k in p)}
    print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=='__main__':main(*sys.argv[1:])
