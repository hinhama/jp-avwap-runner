"""All eligible primary annual candidates; explicitly retain incomplete history.

Numeric preselection is not a certified rejection. Non-March and missing source
issuers remain unassessed in the full-market manifest.
"""
import argparse,json,math,os,time
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import defaultdict
import requests
from ep_priority_history import select_reports,calculate,finite
from ep_value_priority_history import summarize,get_blob
from financial_shared_reader import load

def candidates(primary,refs,rules):
    a=rules['annual'];out=[]
    for r in primary:
        code=r['code'];ref=refs.get(code,{})
        if ref.get('status')!='ok' or ref.get('financial_date')!=r['period'] or not r['period'].endswith('-03-31') or not r.get('same_archive_hash'):continue
        ep=r.get('annual_ep_candidate');stress=r.get('annual_ep_wacc8_candidate');spread=r.get('annual_spread_candidate')
        cur=r['current'];mcap=ref.get('market_cap');debt=cur.get('debt_candidate');cash=cur.get('cash_equivalents')
        if not all(finite(x) for x in (ep,stress,spread,mcap,debt,cash)):continue
        ev=mcap+debt-cash
        if ev<=0 or ep<=0 or stress<=0 or spread<a['spread_min'] or spread+rules['wacc']<a['roic_min'] or ep/ev<a['ep_ev_min']:continue
        out.append(dict(code=code,period=r['period'],ep=ep,ep_ev=ep/ev,spread=spread,ep_stress=stress,market_cap=mcap,doc_id=r['doc_id'],annual_sha256=r['new_sha256'],official_pass=None))
    return sorted(out,key=lambda r:(-r['ep_ev'],r['code']))

def cached_histories(sources,asof):
    cache={};conflicts=set()
    for src in sources:
        if src.get('quality')!='EP_PRIORITY_EVIDENCE_ONLY' or src.get('errors') or src.get('asof')!=asof:raise ValueError('invalid cache')
        for row in src['rows']:
            for h in row.get('history',[]):
                period=h['report']['periodEnd'];year=period[:4];k=(row['code'],period)
                if src['metadata'].get(year,{}).get('complete_window') is not True:continue
                if k in cache and cache[k]!=h:conflicts.add(k)
                cache[k]=h
    for k in conflicts:cache.pop(k,None)
    return cache

def main():
    p=argparse.ArgumentParser()
    for k in ('primary','financial','rules','output'):p.add_argument(k)
    p.add_argument('--cache',nargs='*',default=[]);a=p.parse_args()
    primary=json.loads(Path(a.primary).read_text());idx=json.loads((Path(a.financial)/'index.json').read_text());rules=json.loads(Path(a.rules).read_text())
    asof=idx['asof'];cutoff=datetime.fromisoformat(asof+'T23:59:59')
    if primary['quality']!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary['coverage']!='FULL_MATCHED_COHORT_ATTEMPT' or primary['errors'] or primary['attempted']!=primary['usable']:raise ValueError('invalid primary')
    if not 0<=(date.fromisoformat(asof)-date.fromisoformat(primary['asof'])).days<=7:raise ValueError('stale primary')
    selected=candidates(primary['rows'],load(a.financial,asof),rules)
    cache=cached_histories([json.loads(Path(x).read_text()) for x in a.cache],asof)
    codes={r['code'] for r in selected};history=defaultdict(list);metadata={};errors={};reused=0
    if not selected or len(codes)!=len(selected):raise ValueError('empty/duplicate candidate set')
    years={int(r['period'][:4]) for r in selected}
    if len(years)!=1:raise ValueError('multiple fiscal-year vintages not supported')
    year=next(iter(years));by={r['code']:r for r in selected}
    s=requests.Session();key=os.environ['EDINET_API_KEY']
    fields=('docID','secCode','edinetCode','periodStart','periodEnd','submitDateTime','docTypeCode','parentDocID','withdrawalStatus','disclosureStatus','csvFlag','docInfoEditStatus')
    print('Full EP annual candidates',len(selected),flush=True)
    for y in range(year-4,year+1):
        period=f'{y}-03-31';needed=set(codes);records=[];day=date(y,5,1);end=date(y,7,31)
        for code in codes:
            h=cache.get((code,period))
            if h and (y!=year or (h['sha256']==by[code]['annual_sha256'] and h['report']['docID']==by[code]['doc_id'])):
                history[code].append(h);needed.remove(code);reused+=1
        failed=False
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
                blob=get_blob(s,key,r['docID']);h=calculate(blob,r)
                if y==year and (r['docID']!=by[code]['doc_id'] or h['sha256']!=by[code]['annual_sha256']):raise ValueError('latest annual source mismatch')
                history[code].append(h)
            except Exception as e:errors[r['docID']]=type(e).__name__
            time.sleep(.5)
        metadata[str(y)]=dict(records=len(records),selected=len(chosen),reused=len(codes)-len(needed),complete_window=not failed)
        print('Full EP history year',y,metadata[str(y)],flush=True)
    out=[summarize(c,history[c['code']]) for c in selected]
    result=dict(asof=asof,quality='EP_PRIORITY_EVIDENCE_ONLY',selection='ALL_PRIMARY_NUMERIC_CANDIDATES',coverage='FULL_ELIGIBLE_PRIMARY_MARCH_COHORT',eligible_before_limit=len(selected),selected=len(out),five_annual_filings=sum(len(r['history'])==5 for r in out),five_ep_candidates=sum(r['history_complete_candidate'] for r in out),increasing_positive_ep=sum(r['increasing_positive_ep'] is True for r in out),all_cf_positive=sum(r['operating_cf_all_positive'] is True for r in out),growth_cf_intersection=sum(r['increasing_positive_ep'] is True and r['operating_cf_all_positive'] is True and r['annual_ep_growth']>=rules['annual']['latest_growth_min'] for r in out),reused_filings=reused,metadata=metadata,errors=errors,official_pass_count=None,rows=out)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Full EP history',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    if errors:raise ValueError('incomplete annual retrieval')
if __name__=='__main__':main()
