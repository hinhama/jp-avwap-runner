"""Priority evidence packets, not an approved EP grade or buy signal."""
import argparse,json,math,os,time,hashlib
from datetime import date,datetime,timedelta
from pathlib import Path
from collections import Counter,defaultdict
import requests
from financial_shared_reader import load
from edinet_history_facts import extract as extract_annual,TAGS
from ep_cash_debt_source_audit import extract as extract_balance
from ep_annual_reconciliation import capital,unique
from ep_primary_annual import assess_period

def finite(v):
    try:return math.isfinite(float(v))
    except (TypeError,ValueError):return False

def prioritize(primary,refs,limit=40):
    out=[]
    for r in primary:
        code=r['code'];ref=refs.get(code,{})
        if ref.get('status')!='ok' or ref.get('financial_date')!=r['period'] or not r['period'].endswith('-03-31'):continue
        if not r.get('same_archive_hash'):continue
        ep=r.get('annual_ep_candidate');stress=r.get('annual_ep_wacc8_candidate');spread=r.get('annual_spread_candidate')
        cur=r['current'];mcap=ref.get('market_cap');debt=cur.get('debt_candidate');cash=cur.get('cash_equivalents')
        if not all(finite(x) for x in (ep,stress,spread,mcap,debt,cash,ref.get('turnover20'),ref.get('close'))):continue
        ev=mcap+debt-cash
        if ev<=0 or ep<=0 or stress<=0 or spread<.03 or ep/ev<.03 or ref['turnover20']<1e8 or ref['close']<300:continue
        out.append(dict(code=code,period=r['period'],ep=ep,ep_ev=ep/ev,spread=spread,ep_stress=stress,market_cap=mcap,
            vendor_ep_growth=ref.get('ep_growth') if finite(ref.get('ep_growth')) else None,doc_id=r['doc_id'],official_pass=None))
    return sorted(out,key=lambda x:(-x['ep_ev'],x['code']))[:limit],len(out)

def select_reports(records,codes,year,cutoff):
    by=defaultdict(dict);blocked=set()
    for r in records:
        code=(r.get('secCode') or '')[:4]
        if code not in codes or r.get('docTypeCode') not in ('120','130'):continue
        if datetime.fromisoformat(r['submitDateTime'])>cutoff:continue
        period=r.get('periodEnd')
        if r['docTypeCode']=='130':
            if period in (None,'',f'{year}-03-31'):blocked.add(code)
            continue
        if period!=f'{year}-03-31':continue
        if r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0' or r.get('csvFlag')!='1':continue
        start=r.get('periodStart')
        if not start or not 350<=(date.fromisoformat(period)-date.fromisoformat(start)).days<=380:continue
        old=by[code].get(r['docID'])
        if old is not None and old!=r:blocked.add(code)
        by[code][r['docID']]=r
    return {c:next(iter(v.values())) for c,v in by.items() if len(v)==1 and c not in blocked}

def calculate(blob,report):
    facts=extract_annual(blob)
    # Use broader balance-sheet extraction for revised cash and current-bond aliases.
    broad=[dict(element=f['tag'],context=f['context'],unit='JPY',value=f['value']) for f in extract_balance(blob)]
    periods=[]
    for prefix in ('Prior1Year','CurrentYear'):
        base=capital(facts,prefix)
        periods.append(assess_period(broad,base,prefix))
    op,status=unique(facts,TAGS['op'],'CurrentYearDuration')
    cf,cfstatus=unique(facts,TAGS['cf'],'CurrentYearDuration')
    caps=[r['capital_candidate'] for r in periods]
    avg=sum(caps)/2 if all(finite(x) and x>0 for x in caps) else None
    ep=.7*op-.06*avg if finite(op) and avg is not None else None
    return dict(report=report,sha256=hashlib.sha256(blob).hexdigest(),prior=periods[0],current=periods[1],operating_income=op,
        operating_cf=cf,average_capital_candidate=avg,ep_candidate=ep,ep_wacc8_candidate=.7*op-.08*avg if ep is not None else None,
        official_pass=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('primary');p.add_argument('financial');p.add_argument('output');p.add_argument('--limit',type=int,default=40);a=p.parse_args()
    primary=json.loads(Path(a.primary).read_text());idx=json.loads((Path(a.financial)/'index.json').read_text())
    asof=idx['asof'];cutoff=datetime.fromisoformat(asof+'T23:59:59')
    if primary['quality']!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary['coverage']!='FULL_MATCHED_COHORT_ATTEMPT' or primary['errors'] or primary['attempted']!=primary['usable'] or not 1<=a.limit<=50:raise ValueError('invalid primary')
    if not 0<=(date.fromisoformat(asof)-date.fromisoformat(primary['asof'])).days<=7:raise ValueError('stale primary')
    candidates,total=prioritize(primary['rows'],load(a.financial,asof),a.limit)
    if not candidates:raise ValueError('no candidates')
    codes={r['code'] for r in candidates};key=os.environ['EDINET_API_KEY'];s=requests.Session();history=defaultdict(list);errors={};metadata={}
    # March year ends: May-July filings. Full correction history outside this window remains unresolved.
    fields=('docID','secCode','edinetCode','periodStart','periodEnd','submitDateTime','docTypeCode','parentDocID','withdrawalStatus','disclosureStatus','csvFlag','docInfoEditStatus')
    year=int(candidates[0]['period'][:4])
    for y in range(year-4,year+1):
        records=[];day=date(y,5,1);end=date(y,7,31);failed=False
        while day<=end:
            try:
                resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=40)
                resp.raise_for_status();obj=resp.json()
                if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid metadata')
                records.extend({k:r.get(k) for k in fields} for r in obj['results'] if (r.get('secCode') or '')[:4] in codes and r.get('docTypeCode') in ('120','130'))
            except Exception as e:errors[str(day)]=type(e).__name__;failed=True
            day+=timedelta(days=1);time.sleep(.25)
        selected=select_reports(records,codes,y,cutoff) if not failed else {}
        metadata[str(y)]=dict(records=len(records),selected=len(selected),complete_window=not failed)
        for code,r in selected.items():
            try:
                resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['docID'],params={'type':5,'Subscription-Key':key},timeout=60)
                resp.raise_for_status();history[code].append(calculate(resp.content,r))
            except Exception as e:errors[r['docID']]=type(e).__name__
            time.sleep(1)
        print('EP history year',y,metadata[str(y)],flush=True)
    rows=[]
    for c in candidates:
        h=sorted(history[c['code']],key=lambda r:r['report']['periodEnd'])
        eps=[r['ep_candidate'] for r in h]
        complete=len(h)==5 and all(finite(x) for x in eps)
        continuity=[]
        for prev,cur in zip(h,h[1:]):
            if prev['report']['periodEnd'][:4]!=str(int(cur['report']['periodEnd'][:4])-1):continue
            a1,b1=prev['current']['capital_candidate'],cur['prior']['capital_candidate']
            continuity.append(abs(a1-b1)<=max(abs(a1)*.01,1) if finite(a1) and finite(b1) else None)
        rows.append(dict(**c,history=h,history_complete_candidate=complete,capital_continuity=continuity,
            increasing_positive_ep=all(x>0 for x in eps) and all(b>a for a,b in zip(eps,eps[1:])) if complete else None,
            operating_cf_all_positive=all(r['operating_cf']>0 for r in h) if len(h)==5 and all(finite(r['operating_cf']) for r in h) else None,
            official_grade=None,blockers=['unverified_debt_completeness','annual_corrections_outside_window','TTM_and_forecast_EP','unconfirmed_official_grade_thresholds']))
    summary=dict(asof=asof,quality='EP_PRIORITY_EVIDENCE_ONLY',eligible_before_limit=total,selected=len(rows),
        five_annual_filings=sum(len(r['history'])==5 for r in rows),five_ep_candidates=sum(r['history_complete_candidate'] for r in rows),
        increasing_positive_ep=sum(r['increasing_positive_ep'] is True for r in rows),all_cf_positive=sum(r['operating_cf_all_positive'] is True for r in rows),
        metadata=metadata,errors=errors,official_pass_count=None,rows=rows)
    Path(a.output).write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP priority history',json.dumps({k:v for k,v in summary.items() if k!='rows'},ensure_ascii=False))
    if errors or not any(r['history'] for r in rows):raise ValueError('incomplete retrieval')
if __name__=='__main__':main()
