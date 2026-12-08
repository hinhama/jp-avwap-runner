"""Original-source verification of explicit debt total and annual FCF, fail closed."""
import argparse,csv,io,json,math,os,re,hashlib,zipfile,unicodedata,time
from pathlib import Path
from datetime import date,datetime,timedelta
from decimal import Decimal,InvalidOperation
import requests
from ep_interim_context_recovery import context_index
from ep_annual_reconciliation import unique
from dividend_cashflow_evidence import assess
from edinet_history_facts import TAGS
from ep_priority_ttm import metadata

def scan(blob,xbrl,periods):
    idx=context_index(xbrl);out=[]
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for n in z.namelist():
            if not n.startswith('XBRL_TO_CSV/') or not n.lower().endswith('.csv'):continue
            with z.open(n) as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t'):
                    if r.get('連結・個別')!='連結' or r.get('ユニットID')!='JPY':continue
                    ctx=r.get('コンテキストID');matches=idx.get(ctx,set())
                    if len(matches)!=1:continue
                    start,end,instant,dims,segmented=next(iter(matches))
                    name=periods.get((start,end,instant))
                    if not name or dims or segmented:continue
                    tag=r.get('要素ID','');label=re.sub(r'\s+','',unicodedata.normalize('NFKC',r.get('項目名','') or ''))
                    debt_total=label in ('有利子負債','有利子負債合計','有利子負債の合計','有利子負債総額','有利子負債残高','有利子負債計')
                    if not debt_total and not any(tag in tags for tags in TAGS.values()):continue
                    try:
                        value=Decimal(r['値'])
                        if not value.is_finite():continue
                    except (InvalidOperation,KeyError,TypeError):continue
                    out.append(dict(element=tag,context=name,unit='JPY',value=str(value),label=label,debt_total=debt_total,source_context=ctx,source_file=n))
    return out

def verify_debt(facts,context,candidate):
    vals={Decimal(f['value']) for f in facts if f['context']==context and f['debt_total']}
    total=float(next(iter(vals))) if len(vals)==1 else None
    # A disclosed consolidated total must match; absence or differing definition is not certification.
    verified=total is not None and isinstance(candidate,(int,float)) and math.isfinite(candidate) and total>=0 and abs(total-candidate)<=1
    return dict(verified=verified,explicit_total=total,candidate=candidate,reason='matched_explicit_total' if verified else 'missing_conflicting_or_nonmatching_explicit_total')

def annual_periods(r):
    start,end=map(date.fromisoformat,(r['periodStart'],r['periodEnd']))
    return {(str(start),str(end),None):'CurrentYearDuration',(None,None,str(end)):'CurrentYearInstant',(None,None,str(start-timedelta(days=1))):'Prior1YearInstant'}

def retrieve(s,key,doc,expected_hash=None):
    blobs=[]
    for typ in (5,1):
        r=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+doc,params={'type':typ,'Subscription-Key':key},timeout=60);r.raise_for_status();blobs.append(r.content)
    sha=hashlib.sha256(blobs[0]).hexdigest()
    if expected_hash and sha!=expected_hash:raise ValueError('original_hash_mismatch')
    return blobs,sha,hashlib.sha256(blobs[1]).hexdigest()

def main():
    p=argparse.ArgumentParser()
    for k in ('history','ttm','valuation','financial','output'):p.add_argument(k)
    a=p.parse_args();h,t,v,f=[json.loads(Path(getattr(a,k)).read_text()) for k in ('history','ttm','valuation','financial')]
    if len({x['asof'] for x in (h,t,v,f)})!=1:raise ValueError('source date mismatch')
    hist={r['code']:r for r in h['rows']};ttm={r['code']:r for r in t['rows']};val={r['code']:r for r in v['rows']}
    s=requests.Session();key=os.environ['EDINET_API_KEY'];out=[]
    cutoff=datetime.fromisoformat(h['asof']+'T23:59:59');codes={r['code'] for r in f['rows'] if r.get('prior_ttm') and ttm[r['code']].get('ttm_capital_bridge')}
    older,_=metadata(s,key,codes,cutoff.year-2,cutoff) if codes else ({},{})
    for row in f['rows']:
        c=row['code'];r=dict(code=c,annual=[],interim=[],errors=[])
        history=hist[c]['history']
        for y in history:
            report=y['report']
            try:
                blobs,sha,xsha=retrieve(s,key,report['docID'],y['sha256']);facts=scan(*blobs,annual_periods(report))
                checks={ctx:verify_debt(facts,ctx,y[k]['debt_candidate']) for ctx,k in [('CurrentYearInstant','current'),('Prior1YearInstant','prior')]}
                cf=assess(facts);candidate=val[c].get('cashflow',{}).get('fcf_research')
                cf_match=cf['fcf_research'] is not None and candidate is not None and abs(cf['fcf_research']-candidate)<=1
                r['annual'].append(dict(doc_id=report['docID'],period=report['periodEnd'],sha256=sha,xbrl_sha256=xsha,checks=checks,fcf=cf['fcf_research'],fcf_matches_valuation=cf_match if y is history[-1] else None))
            except Exception as e:r['errors'].append(dict(doc=report['docID'],reason=type(e).__name__))
            time.sleep(.5)
        # All annual snapshots must be independently certified for five-year trend.
        r['annual_debt_complete_verified']=len(r['annual'])==5 and all(all(x['verified'] for x in y['checks'].values()) for y in r['annual'])
        r['cashflow_verified']=bool(r['annual'] and r['annual'][-1]['period']==history[-1]['report']['periodEnd'] and r['annual'][-1]['fcf_matches_valuation'] is True)
        latest=ttm[c].get('ttm_capital_bridge');previous=row.get('prior_ttm')
        # Check all three half-year endpoints against explicit consolidated totals.
        if latest and previous and c in older:
            docs=[(latest['interim_doc'],latest['ttm_end'],latest['capital_snapshots']['CurrentInterim']['debt_candidate'],ttm[c]['ttm_operating_bridge']['interim_sha256']),
                  (previous['interim_doc'],previous['ttm_end'],previous['capital_snapshots']['CurrentInterim']['debt_candidate'],None),
                  (older[c]['docID'],older[c]['periodEnd'],previous['capital_snapshots']['Prior1Interim']['debt_candidate'],None)]
            for doc,period,candidate,expected in docs:
                try:
                    blobs,sha,xsha=retrieve(s,key,doc,expected)
                    facts=scan(*blobs,{(None,None,period):'InterimInstant'})
                    r['interim'].append(dict(doc_id=doc,period=period,sha256=sha,xbrl_sha256=xsha,check=verify_debt(facts,'InterimInstant',candidate)))
                except Exception as e:r['errors'].append(dict(doc=doc,reason=type(e).__name__))
                time.sleep(.5)
        # Both TTM midpoints are annual endpoints; check them via annual evidence.
        r['ttm_debt_complete_verified']=bool(r['annual_debt_complete_verified'] and len(r['interim'])==3 and all(x['check']['verified'] for x in r['interim']) and latest and previous and latest['capital_snapshots']['Prior1Interim']['debt_candidate']==previous['capital_snapshots']['CurrentInterim']['debt_candidate'])
        out.append(r)
        print('EP original debt CF',json.dumps(dict(code=c,annual_verified=r['annual_debt_complete_verified'],cf_verified=r['cashflow_verified'],annual_reports=len(r['annual']),explicit_debt_totals=sum(x['explicit_total'] is not None for y in r['annual'] for x in y['checks'].values()),errors=r['errors']),ensure_ascii=False),flush=True)
    result=dict(asof=h['asof'],quality='EP_ORIGINAL_DEBT_CF_VERIFICATION',rows=out,annual_debt_verified=sum(r['annual_debt_complete_verified'] for r in out),cashflow_verified=sum(r['cashflow_verified'] for r in out),ttm_debt_verified=sum(r['ttm_debt_complete_verified'] for r in out),official_pass_count=None)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP original verification',json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
