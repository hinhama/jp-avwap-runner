"""Point-in-time candidate TTM operating profit, not a certified EP calculation."""
import argparse,json,math
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from edinet_history_facts import TAGS

CONTEXTS=(('CurrentInterimDuration','Prior1InterimDuration'),('CurrentAccumulatedQ2Duration','Prior1AccumulatedQ2Duration'))
def value(facts,tag,ctx):
    vals=set()
    for f in facts:
        if f.get('element')!=tag or f.get('context')!=ctx or f.get('unit')!='JPY':continue
        try:
            v=Decimal(str(f['value']))
            if not v.is_finite() or not math.isfinite(float(v)):return None
            vals.add(v)
        except (InvalidOperation,KeyError,TypeError):return None
    return float(next(iter(vals))) if len(vals)==1 else None

def bridge(annual,interim,cutoff):
    a=annual['report'];h=interim['report']
    if a.get('secCode')!=h.get('secCode') or a.get('edinetCode')!=h.get('edinetCode'):raise ValueError('issuer_mismatch')
    if a.get('docTypeCode')!='120' or h.get('docTypeCode')!='160':raise ValueError('document_type')
    for r in (a,h):
        if r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0':raise ValueError('nonpublic_filing')
        if datetime.fromisoformat(r['submitDateTime'])>cutoff:raise ValueError('future_filing')
    ast,ae,hs,he=map(date.fromisoformat,(a['periodStart'],a['periodEnd'],h['periodStart'],h['periodEnd']))
    if not 350<=(ae-ast).days<=380 or hs!=ae+timedelta(days=1) or not 170<=(he-hs).days<=195:raise ValueError('nonconsecutive_or_changed_fiscal_period')
    if ae>datetime.fromisoformat(a['submitDateTime']).date() or he>datetime.fromisoformat(h['submitDateTime']).date():raise ValueError('invalid_publication_date')
    candidates=[]
    for tag in sorted(TAGS['op']):
        annual_op=value(annual['facts'],tag,'CurrentYearDuration')
        for cur,prev in CONTEXTS:
            current=value(interim['facts'],tag,cur);previous=value(interim['facts'],tag,prev)
            if None not in (annual_op,current,previous):
                candidates.append(dict(tag=tag,contexts=['CurrentYearDuration',cur,prev],annual=annual_op,current_half=current,prior_half=previous))
    if len(candidates)!=1:raise ValueError('missing_or_ambiguous_comparable_operating_income')
    c=candidates[0];op=c['annual']+c['current_half']-c['prior_half']
    if not math.isfinite(op):raise ValueError('invalid_ttm')
    return dict(code=a['secCode'][:4],annual_period=a['periodEnd'],ttm_end=h['periodEnd'],
        annual_doc=a['docID'],interim_doc=h['docID'],annual_sha256=annual['sha256'],interim_sha256=interim['sha256'],
        annual_publication=a['submitDateTime'],interim_publication=h['submitDateTime'],**c,
        ttm_operating_income_candidate=op,ttm_nopat_candidate=.7*op,official_ttm_ep=None,official_pass=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('annual');p.add_argument('interim');p.add_argument('output');a=p.parse_args()
    annual=json.loads(Path(a.annual).read_text());interim=json.loads(Path(a.interim).read_text())
    if interim['quality']!='INTERIM_SOURCE_DISCOVERY_ONLY' or interim['errors'] or interim['attempted']!=interim['usable']:raise ValueError('incomplete interim source')
    cutoff=datetime.fromisoformat(interim['end']+'T23:59:59')
    by=defaultdict(list)
    for r in annual:
        if r.get('status')=='facts_found':by[r['report']['secCode']].append(r)
    rows=[];errors=Counter()
    for h in interim['rows']:
        hr=h['report']
        try:
            prior=str(date.fromisoformat(hr['periodStart'])-timedelta(days=1))
            available=[r for r in by[hr['secCode']] if r['report']['periodEnd']==prior and datetime.fromisoformat(r['report']['submitDateTime'])<=cutoff]
            if len(available)!=1:raise ValueError('missing_or_ambiguous_annual_filing')
            rows.append(bridge(available[0],h,cutoff))
        except (KeyError,ValueError,TypeError) as e:errors[str(e)[:120]]+=1
    out=dict(quality='TTM_OPERATING_PROFIT_CANDIDATE_ONLY',cutoff=cutoff.isoformat(),attempted=len(interim['rows']),usable=len(rows),errors=dict(errors),
        official_pass_count=None,rows=rows,limitations=['comparative half-year context duration inferred from known context identifiers, not independently checked against XBRL period dates','annual correction history and accounting continuity not certified','tax30% is assumed','invested capital and debt completeness not certified'])
    Path(a.output).write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False))
    print('TTM operating bridge',json.dumps({k:v for k,v in out.items() if k!='rows'},ensure_ascii=False))
    if not rows:raise ValueError('no comparable TTM candidates')
if __name__=='__main__':main()
