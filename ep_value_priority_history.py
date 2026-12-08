"""Value-first EP evidence, limited to same-period March-year-end primary cohort."""
import argparse,json,os,time,hashlib
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import Counter,defaultdict
import requests
from ep_priority_history import prioritize,select_reports,calculate,finite
from ep_priority_valuation import net_facts,NET,ratios
from ep_annual_reconciliation import unique
from financial_shared_reader import load

def pbr_candidates(primary,refs):
    rows,total=prioritize(primary,refs,len(primary))
    by={r['code']:r for r in primary}
    result=[];counts=Counter()
    for r in rows:
        a=by[r['code']];ref=refs[r['code']]
        if not finite(a['current'].get('equity')) or a['current']['equity']<=0:
            counts['pbr_missing']+=1;continue
        pbr=r['market_cap']/a['current']['equity']
        if pbr>1.2:
            counts['pbr_above_1_2']+=1;continue
        if ref.get('shares_source')!='dated_share_series':
            counts['shares_not_dated']+=1;continue
        result.append(dict(r,annual_pbr=pbr,annual_sha256=a['new_sha256']))
    return result,total,dict(counts)

def get_blob(session,key,doc):
    r=session.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+doc,params={'type':5,'Subscription-Key':key},timeout=60)
    r.raise_for_status()
    return r.content

def check_per(row,blob):
    if hashlib.sha256(blob).hexdigest()!=row['annual_sha256']:raise ValueError('archive_hash_mismatch')
    n,status=unique(net_facts(blob),NET,'CurrentYearDuration')
    if status!='unique' or not finite(n) or n<=0:return None
    return row['market_cap']/n

def summarize(c,h):
    h=sorted(h,key=lambda r:r['report']['periodEnd'])
    eps=[r['ep_candidate'] for r in h]
    expected=[str(int(c['period'][:4])-i)+'-03-31' for i in range(4,-1,-1)]
    complete=[r['report']['periodEnd'] for r in h]==expected and all(finite(x) for x in eps)
    continuity=[]
    for prev,cur in zip(h,h[1:]):
        x,y=prev['current']['capital_candidate'],cur['prior']['capital_candidate']
        continuity.append(abs(x-y)<=max(abs(x)*.01,1) if finite(x) and finite(y) else None)
    return dict(**c,history=h,history_complete_candidate=complete,capital_continuity=continuity,
        increasing_positive_ep=all(x>0 for x in eps) and all(b>a for a,b in zip(eps,eps[1:])) if complete else None,
        operating_cf_all_positive=all(r['operating_cf']>0 for r in h) if complete and all(finite(r['operating_cf']) for r in h) else None,
        annual_ep_growth=eps[-1]/eps[-2]-1 if complete and eps[-2]>0 else None,
        official_grade=None,blockers=['unverified_debt_completeness','annual_corrections_outside_window','TTM_and_forecast_EP','unconfirmed_official_grade_thresholds'])

def main():
    p=argparse.ArgumentParser();p.add_argument('primary');p.add_argument('financial');p.add_argument('prior');p.add_argument('output');p.add_argument('--limit',type=int,default=40);a=p.parse_args()
    primary,prior=[json.loads(Path(x).read_text()) for x in (a.primary,a.prior)]
    idx=json.loads((Path(a.financial)/'index.json').read_text());asof=idx['asof'];cutoff=datetime.fromisoformat(asof+'T23:59:59')
    if primary['quality']!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary['coverage']!='FULL_MATCHED_COHORT_ATTEMPT' or primary['errors'] or primary['usable']!=primary['attempted']:raise ValueError('invalid primary')
    if prior['quality']!='EP_PRIORITY_EVIDENCE_ONLY' or prior['errors'] or prior['asof']!=asof:raise ValueError('invalid prior')
    if not 0<=(date.fromisoformat(asof)-date.fromisoformat(primary['asof'])).days<=7 or not 1<=a.limit<=50:raise ValueError('invalid cutoff/limit')
    rows,total,pbr_rejected=pbr_candidates(primary['rows'],load(a.financial,asof));key=os.environ['EDINET_API_KEY'];s=requests.Session()
    values=[];per_rejected=Counter();errors={};latest_blobs={}
    for r in rows:
        try:
            blob=get_blob(s,key,r['doc_id']);per=check_per(r,blob)
            if per is None:per_rejected['missing_or_nonpositive_net_income']+=1
            elif per>12:per_rejected['per_above_12']+=1
            else:
                values.append(dict(r,annual_per=per));latest_blobs[r['code']]=blob
        except Exception as e:errors[r['code']]=type(e).__name__
        time.sleep(.5)
    selected=values[:a.limit];codes={r['code'] for r in selected}
    print('Value-first EP selection',json.dumps(dict(annual_ep_candidates=total,pbr_pass=len(rows),pbr_rejected=pbr_rejected,per_pbr_pass=len(values),per_rejected=dict(per_rejected),selected=len(selected),codes=sorted(codes),errors=errors),ensure_ascii=False),flush=True)
    if not selected:raise ValueError('no value candidates')
    # Reuse previously validated history only for the same source session and selected codes.
    cache={r['code']:{h['report']['periodEnd']:h for h in r['history']} for r in prior['rows']}
    history=defaultdict(list);metadata={};reused=0
    fields=('docID','secCode','edinetCode','periodStart','periodEnd','submitDateTime','docTypeCode','parentDocID','withdrawalStatus','disclosureStatus','csvFlag','docInfoEditStatus')
    year=int(selected[0]['period'][:4])
    for y in range(year-4,year+1):
        period=f'{y}-03-31';records=[];day=date(y,5,1);end=date(y,7,31);failed=False
        needed=set(codes)
        # The previously completed collection has the same window, cutoff and selection logic.
        for code in codes:
            h=cache.get(code,{}).get(period)
            if h and prior['metadata'].get(str(y),{}).get('complete_window') is True:
                history[code].append(h);needed.remove(code);reused+=1
        if needed:
            while day<=end:
                try:
                    resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=40)
                    resp.raise_for_status();obj=resp.json()
                    if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid metadata')
                    records.extend({k:r.get(k) for k in fields} for r in obj['results'] if (r.get('secCode') or '')[:4] in needed and r.get('docTypeCode') in ('120','130'))
                except Exception as e:errors[str(day)]=type(e).__name__;failed=True
                day+=timedelta(days=1);time.sleep(.25)
            chosen=select_reports(records,needed,y,cutoff) if not failed else {}
            for code,r in chosen.items():
                try:
                    candidate=next(v for v in selected if v['code']==code)
                    blob=latest_blobs[code] if y==year and r['docID']==candidate['doc_id'] else get_blob(s,key,r['docID'])
                    history[code].append(calculate(blob,r))
                except Exception as e:errors[r['docID']]=type(e).__name__
                time.sleep(.5)
        else:chosen={}
        metadata[str(y)]=dict(records=len(records),selected=len(chosen),reused=len(codes)-len(needed),complete_window=not failed)
        print('Value-first history year',y,metadata[str(y)],flush=True)
    out=[summarize(c,history[c['code']]) for c in selected]
    summary=dict(asof=asof,quality='EP_PRIORITY_EVIDENCE_ONLY',selection='ANNUAL_VALUE_FIRST',eligible_before_limit=total,pbr_pass=len(rows),per_pbr_pass=len(values),selected=len(out),
        five_annual_filings=sum(len(r['history'])==5 for r in out),five_ep_candidates=sum(r['history_complete_candidate'] for r in out),
        increasing_positive_ep=sum(r['increasing_positive_ep'] is True for r in out),all_cf_positive=sum(r['operating_cf_all_positive'] is True for r in out),
        growth_cf_value_intersection=sum(r['increasing_positive_ep'] is True and r['operating_cf_all_positive'] is True and r['annual_ep_growth']>=.10 for r in out),
        reused_filings=reused,metadata=metadata,errors=errors,official_pass_count=None,rows=out)
    Path(a.output).write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
    print('Value-first EP history',json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False))
    for r in out:
        if r['increasing_positive_ep'] is True and r['operating_cf_all_positive'] is True:print('Value-first EP candidate',json.dumps({k:v for k,v in r.items() if k not in ('history','blockers')},ensure_ascii=False))
    if errors:raise ValueError('incomplete evidence')
if __name__=='__main__':main()
