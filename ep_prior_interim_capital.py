"""Prior interim balance evidence from separate filings; not certified debt."""
import argparse,json,os,time,hashlib
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import Counter
import requests
from ep_interim_source import FIELDS,select
from ep_interim_context_recovery import recover,prev_year
from ep_annual_reconciliation import capital,compare
from ep_primary_annual import assess_period

def attach(current,prior):
    r=current['report']; p=prior['report']
    if not r.get('edinetCode') or r['edinetCode']!=p.get('edinetCode') or r['secCode']!=p['secCode']:raise ValueError('issuer_mismatch')
    target=str(prev_year(date.fromisoformat(r['periodEnd'])))
    start=str(prev_year(date.fromisoformat(r['periodStart'])))
    if p['periodEnd']!=target or p['periodStart']!=start:raise ValueError('prior_period_mismatch')
    if datetime.fromisoformat(p['submitDateTime'])>=datetime.fromisoformat(r['submitDateTime']):raise ValueError('prior_publication_mismatch')
    facts=[f for f in prior['facts'] if f.get('period_verified') is True and f['context']=='CurrentInterimInstant' and f.get('instant')==target]
    if not facts:raise ValueError('missing_prior_balance')
    remapped=[dict(f,context='Prior1InterimInstant',prior_source_doc=p['docID'],prior_source_sha256=prior['sha256'],prior_source_xbrl_sha256=prior['xbrl_sha256']) for f in facts]
    existing=[f for f in current['facts'] if f.get('context')=='Prior1InterimInstant']
    # Existing comparable fields may be present in the latest report; preserve them, never overwrite conflicts.
    merged=current['facts']+remapped
    base=capital(merged,'Prior1Interim')
    assessment=assess_period(merged,base,'Prior1Interim')
    return dict(**{k:v for k,v in current.items() if k!='facts'},facts=merged,prior_interim_doc=p['docID'],prior_interim_sha256=prior['sha256'],
        prior_interim_xbrl_sha256=prior['xbrl_sha256'],prior_interim_publication=p['submitDateTime'],prior_balance_candidate=assessment)

def main():
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('output');a=p.parse_args()
    src=json.loads(Path(a.input).read_text())
    if src.get('context_basis')!='EXACT_XBRL_PERIODS' or src['errors'] or src['usable']!=src['attempted']:raise ValueError('invalid current source')
    rows=src['rows'];codes={r['report']['secCode'][:4] for r in rows}
    start=date.fromisoformat(src['start']).replace(year=date.fromisoformat(src['start']).year-1)-timedelta(days=31)
    end=date.fromisoformat(src['end']).replace(year=date.fromisoformat(src['end']).year-1)
    cutoff=src['end']+'T23:59:59'
    s=requests.Session();key=os.environ['EDINET_API_KEY'];records=[];errors={};day=start
    while day<=end:
        try:
            resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=40)
            resp.raise_for_status();obj=resp.json()
            if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid metadata')
            records.extend({k:r.get(k) for k in FIELDS} for r in obj['results'] if r.get('docTypeCode') in ('160','170') and (r.get('secCode') or '')[:4] in codes)
        except Exception as e:errors[str(day)]=type(e).__name__
        day+=timedelta(days=1);time.sleep(.25)
    if errors:raise ValueError('incomplete prior metadata')
    chosen,blocked=select(records,codes,cutoff)
    index={(r['secCode'],r['periodEnd']):r for r in chosen}
    out=[];missing=Counter()
    for current in rows:
        r=current['report'];target=str(prev_year(date.fromisoformat(r['periodEnd'])))
        old=index.get((r['secCode'],target))
        if old is None:
            out.append(current);missing['no_unambiguous_prior_filing']+=1;continue
        try:
            blobs=[]
            for typ in (5,1):
                resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+old['docID'],params={'type':typ,'Subscription-Key':key},timeout=60)
                resp.raise_for_status();blobs.append(resp.content)
            facts,_,_,_=recover(*blobs,old)
            prior=dict(report=old,sha256=hashlib.sha256(blobs[0]).hexdigest(),xbrl_sha256=hashlib.sha256(blobs[1]).hexdigest(),facts=facts)
            out.append(attach(current,prior))
        except Exception as e:
            errors[r['docID']]=type(e).__name__;out.append(current)
        time.sleep(1)
    result=dict(**{k:v for k,v in src.items() if k not in ('rows','errors')},rows=out,errors=errors,prior_metadata_start=str(start),prior_metadata_end=str(end),
        prior_amendment_blocks=blocked,prior_attached=sum('prior_interim_doc' in r for r in out),prior_capital_available=sum(r.get('prior_balance_candidate',{}).get('capital_candidate') is not None for r in out),prior_missing=dict(missing),
        prior_source_limitations=['prior filing window not complete correction history','merged facts retain conflicts; debt completeness not certified'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Prior interim capital',json.dumps({k:v for k,v in result.items() if k in ('attempted','usable','errors','prior_attached','prior_capital_available','prior_missing','prior_amendment_blocks')},ensure_ascii=False))
    if errors or not result['prior_attached']:raise ValueError('prior evidence incomplete')
if __name__=='__main__':main()
