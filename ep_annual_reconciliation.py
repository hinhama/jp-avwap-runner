"""Cross-source annual EP reconciliation; agreement is not formal certification."""
import argparse,json,math
from pathlib import Path
from collections import Counter
from datetime import date,datetime
from decimal import Decimal,InvalidOperation
from edinet_history_facts import TAGS,DEBT
from financial_shared_reader import load

def unique(facts,tags,ctx):
    vals=set(); found=False
    for f in facts:
        if f.get('element') not in tags or f.get('context')!=ctx or f.get('unit')!='JPY':continue
        found=True
        try:
            v=Decimal(f['value'])
            if not v.is_finite():return None,'invalid'
            vals.add(v)
        except (InvalidOperation,KeyError,TypeError):return None,'invalid'
    return (float(next(iter(vals))),'unique') if len(vals)==1 else (None,'conflict' if found else 'missing')

def capital(facts,prefix):
    ctx=prefix+'Instant'
    def get(k):return unique(facts,TAGS[k],ctx)
    eq,eqstatus=get('equity')
    sh,ss=get('shareholders');oci,os=get('oci')
    if eqstatus=='missing' and ss==os=='unique':eq=sh+oci;eqstatus='jgaap_components'
    cash,cs=get('cash')
    parts={k:unique(facts,{k},ctx) for k in sorted(DEBT)}
    known={k:v for k,(v,s) in parts.items() if s=='unique'}
    debt=sum(known.values()) if known and all(v>=0 for v in known.values()) and not any(s in ('invalid','conflict') for v,s in parts.values()) else None
    cap=eq+debt-cash if eq is not None and cash is not None and cash>=0 and debt is not None else None
    return dict(equity=eq,equity_status=eqstatus,cash=cash,cash_status=cs,debt_components=known,
        debt_candidate=debt,debt_status={k:s for k,(v,s) in parts.items()},capital_candidate=cap,verified=False)

def compare(a,b):
    try:
        a,b=float(a),float(b)
        if not math.isfinite(a) or not math.isfinite(b):return None
        return dict(candidate=a,reference=b,relative_error=abs(a-b)/max(abs(b),1),within_1pct=abs(a-b)<=max(abs(b)*.01,1),signed_difference=a-b)
    except (ValueError,TypeError):return None

def assess(row,ref,asof):
    r=row['report'];code=r['secCode'][:4]
    if r['submitDateTime'][:10]>asof or r['periodEnd']!=ref.get('financial_date'):return None
    if ref.get('status')!='ok' or ref.get('price_date')!=asof:return None
    facts=row.get('facts',[])
    cur=capital(facts,'CurrentYear');prev=capital(facts,'Prior1Year')
    avg=(cur['capital_candidate']+prev['capital_candidate'])/2 if cur['capital_candidate'] is not None and prev['capital_candidate'] is not None else None
    op,ops=unique(facts,TAGS['op'],'CurrentYearDuration')
    checks=dict(debt=compare(cur['debt_candidate'],ref.get('interest_debt')),cash=compare(cur['cash'],ref.get('cash')),
        equity=compare(cur['equity'],ref.get('equity')),capital=compare(avg,ref.get('capital')),op=compare(op,ref.get('operating_income')))
    return dict(code=code,doc_id=r['docID'],sha256=row['sha256'],submitted=r['submitDateTime'],period=r['periodEnd'],
        current=cur,prior=prev,checks=checks,all_comparable=all(v is not None for v in checks.values()),
        all_within_1pct=all(v is not None and v['within_1pct'] for v in checks.values()),official_ep=None,official_pass=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('facts');p.add_argument('financial');p.add_argument('output');a=p.parse_args()
    idx=json.loads((Path(a.financial)/'index.json').read_text());asof=idx['asof']
    ref=load(a.financial,asof);rows=[];seen=set();rejected=0
    for row in json.loads(Path(a.facts).read_text()):
        r=row.get('report',{});code=(r.get('secCode') or '')[:4]
        if code not in ref:continue
        if r.get('docTypeCode')!='120' or r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0' or row.get('status')!='facts_found':continue
        x=assess(row,ref[code],asof)
        if x is None:continue
        if code in seen:raise ValueError('duplicate same period filing')
        seen.add(code);rows.append(x)
    coverage={}
    for k in ('debt','cash','equity','capital','op'):
        valid=[r['checks'][k] for r in rows if r['checks'][k] is not None]
        coverage[k]=dict(comparable=len(valid),within_1pct=sum(v['within_1pct'] for v in valid),candidate_lower=sum(v['signed_difference']<0 for v in valid),candidate_higher=sum(v['signed_difference']>0 for v in valid),exact_match=sum(v['signed_difference']==0 for v in valid),within_5pct=sum(v['relative_error']<=.05 for v in valid),median_relative_error=sorted(v['relative_error'] for v in valid)[len(valid)//2] if valid else None)
    result=dict(asof=asof,quality='ANNUAL_RECONCILIATION_RESEARCH_ONLY',reference_universe=len(ref),reference_schema_version=idx.get('schema_version',1),same_period_rows=len(rows),
        coverage=coverage,all_comparable=sum(r['all_comparable'] for r in rows),all_within_1pct=sum(r['all_within_1pct'] for r in rows),
        official_pass_count=None,rows=rows,limitations=['vendor reference is not independent certification','missing debt components are not zero; candidate sums may omit debt','annual duration and taxonomy coverage not certified'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    print('EP reconciliation',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    if not rows:raise ValueError('no same period comparisons')
if __name__=='__main__':main()
