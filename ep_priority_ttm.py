"""Candidate-focused original interim evidence and TTM EP review; no formal grade."""
import argparse,json,os,time,hashlib
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import Counter,defaultdict
import requests
from ep_interim_source import FIELDS,select
from ep_interim_context_recovery import recover
from ep_prior_interim_capital import attach
from ep_ttm_operating_bridge import bridge
from ep_ttm_capital_bridge import calculate

def target_rows(priority):
    if priority['quality']!='EP_PRIORITY_EVIDENCE_ONLY' or priority['errors']:raise ValueError('invalid priority source')
    return [r for r in priority['rows'] if r['history_complete_candidate'] and r['increasing_positive_ep'] is True and r['operating_cf_all_positive'] is True]

def metadata(session,key,codes,year,cutoff):
    day=date(year,10,1);end=min(date(year,12,31),cutoff.date());rows=[]
    while day<=end:
        resp=session.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=40)
        resp.raise_for_status();obj=resp.json()
        if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid metadata')
        rows.extend({k:r.get(k) for k in FIELDS} for r in obj['results'] if r.get('docTypeCode') in ('160','170') and (r.get('secCode') or '')[:4] in codes)
        day+=timedelta(days=1);time.sleep(.25)
    eligible,blocked=select(rows,codes,cutoff.isoformat())
    chosen=[r for r in eligible if r['periodEnd']==f'{year}-09-30' and r['periodStart']==f'{year}-04-01']
    details=[{k:r.get(k) for k in FIELDS} for r in rows]
    print('Priority interim metadata',year,json.dumps(details,ensure_ascii=False),flush=True)
    return {r['secCode'][:4]:r for r in chosen},dict(rows=len(rows),selected=len(chosen),eligible_before_period_filter=len(eligible),blocked=blocked,metadata=details)

def retrieve(s,key,r):
    blobs=[]
    for typ in (5,1):
        resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['docID'],params={'type':typ,'Subscription-Key':key},timeout=60)
        resp.raise_for_status();blobs.append(resp.content)
    facts,_,_,_=recover(*blobs,r)
    time.sleep(1)
    return dict(report=r,sha256=hashlib.sha256(blobs[0]).hexdigest(),xbrl_sha256=hashlib.sha256(blobs[1]).hexdigest(),facts=facts)

def main():
    p=argparse.ArgumentParser();p.add_argument('priority');p.add_argument('primary');p.add_argument('annual');p.add_argument('output');a=p.parse_args()
    priority,primary,annual=[json.loads(Path(x).read_text()) for x in (a.priority,a.primary,a.annual)]
    if primary['quality']!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary['errors'] or primary['usable']!=primary['attempted']:raise ValueError('invalid primary')
    cutoff=datetime.fromisoformat(priority['asof']+'T23:59:59')
    targets=target_rows(priority);codes={r['code'] for r in targets}
    if len(codes)!=len(targets) or not targets:raise ValueError('no unique targets')
    aa={r['code']:r for r in primary['rows']};annual_docs={r['report']['docID']:r for r in annual if r.get('status')=='facts_found'}
    s=requests.Session();key=os.environ['EDINET_API_KEY']
    curr,cm=metadata(s,key,codes,cutoff.year,cutoff)
    prev,pm=metadata(s,key,codes,cutoff.year-1,cutoff)
    out=[];errors=Counter()
    for t in targets:
        code=t['code'];r=dict(code=code,annual_ep_ev=t['ep_ev'],five_year_ep=[h['ep_candidate'] for h in t['history']],five_year_cf=[h['operating_cf'] for h in t['history']],official_grade=None,official_pass=None)
        try:
            if code not in curr:raise ValueError('missing_unambiguous_current_interim')
            a1=aa[code];h=retrieve(s,key,curr[code]);b=bridge(annual_docs[a1['doc_id']],h,cutoff)
            r['ttm_operating_bridge']=b
            if code not in prev:raise ValueError('missing_prior_interim')
            h=attach(h,retrieve(s,key,prev[code]))
            r['ttm_capital_bridge']=calculate(b,a1,h)
            latest=r['ttm_capital_bridge'];snap=latest['capital_snapshots']['CurrentInterim']
            ev=t['market_cap']+snap['debt_candidate']-snap['cash_equivalents']
            r['ttm_ep_ev_candidate']=latest['ttm_ep_candidate']/ev if ev>0 else None
            old=t['history'][-1]['ep_candidate']
            r['ttm_vs_last_annual_ep_change']=latest['ttm_ep_candidate']/old-1 if old>0 else None
            # This comparison is not TTM year-over-year growth.
            r['ttm_status']='CANDIDATE_ONLY'
        except (KeyError,ValueError,TypeError,requests.RequestException) as e:
            r['ttm_status']='NOT_EVALUABLE';r['reason']=str(e)[:100] if not isinstance(e,requests.RequestException) else type(e).__name__;errors[r['reason']]+=1
        out.append(r)
    result=dict(asof=priority['asof'],quality='EP_PRIORITY_TTM_EVIDENCE_ONLY',selected=len(targets),codes=sorted(codes),
        current_metadata=cm,prior_metadata=pm,ttm_operating_usable=sum('ttm_operating_bridge' in r for r in out),
        ttm_ep_usable=sum(r['ttm_status']=='CANDIDATE_ONLY' for r in out),errors=dict(errors),official_pass_count=None,rows=out,
        blockers=['debt completeness','prior-year TTM EP','official forecast EP','PER PBR and FCF verification','AI/semiconductor exposure','TOPIX and AVWAP','official grade policy'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Priority TTM',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    for r in out:print('EP candidate',json.dumps({k:v for k,v in r.items() if k not in ('ttm_capital_bridge','ttm_operating_bridge')},ensure_ascii=False))
if __name__=='__main__':main()
