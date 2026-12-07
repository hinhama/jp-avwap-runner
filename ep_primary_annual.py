"""Primary annual EP research. Never infer zero debt from absent tags."""
import argparse,json,math,hashlib,os,time
from pathlib import Path
from collections import Counter
import requests
from ep_annual_reconciliation import unique,compare
from ep_cash_debt_source_audit import extract
from edinet_history_facts import TAGS

J='jppfs_cor:'
BUCKETS={
 'short_borrowing':{'ShortTermLoansPayable'},
 'current_long_borrowing':{'CurrentPortionOfLongTermLoansPayable'},
 'long_borrowing':{'LongTermLoansPayable'},
 'current_bonds':{'CurrentPortionOfBonds','CurrentPortionOfBondsPayable'},
 'bonds':{'BondsPayable'},
 'commercial_paper':{'CommercialPapersLiabilities'},
 'current_lease':{'LeaseObligationsCL'},
 'long_lease':{'LeaseObligationsNCL'},
}
CONVERTIBLE={J+'ConvertibleBondTypeBondsWithSubscriptionRightsToShares'}

def assess_period(facts,base,prefix):
    ctx=prefix+'Instant'
    def get(tags):return unique(facts,tags,ctx)
    cash,cs=get(TAGS['cash']); deposits,ds=get({J+'CashAndDeposits'})
    amounts={};status={}
    for k,tags in BUCKETS.items():
        v,s=get({J+t for t in tags})
        amounts[k]=v;status[k]=s
    convert,convert_status=get(CONVERTIBLE)
    # Convertible bonds may overlap a reported bonds total; do not assume either interpretation.
    ambiguous=convert_status in ('invalid','conflict') or (convert is not None and convert!=0)
    known=[v for v in amounts.values() if v is not None]
    debt=sum(known) if known and all(v>=0 for v in known) and not ambiguous and not any(s in ('invalid','conflict') for s in status.values()) else None
    equity=base.get('equity')
    cap=equity+debt-cash if equity is not None and debt is not None and cash is not None and cash>=0 else None
    return dict(cash_equivalents=cash,cash_status=cs,cash_and_deposits=deposits,deposits_status=ds,
        debt_buckets=amounts,debt_status=status,convertible_bonds=convert,convertible_status=convert_status,
        debt_candidate=debt,equity=equity,capital_candidate=cap,debt_complete_verified=False)

def evaluate(r,raw):
    if raw['doc_id']!=r['doc_id'] or raw['period']!=r['period'] or raw['code']!=r['code']:raise ValueError('document mismatch')
    # ZIP hashes can change when EDINET regenerates the CSV archive; retain both and flag changes.
    facts=[dict(element=f['tag'],context=f['context'],unit='JPY',value=f['value']) for f in raw['original_facts']]
    cur=assess_period(facts,r['current'],'CurrentYear'); prev=assess_period(facts,r['prior'],'Prior1Year')
    op=(r['checks'].get('op') or {}).get('candidate')
    caps=[x['capital_candidate'] for x in (cur,prev)]
    cap=sum(caps)/2 if all(x is not None and x>0 for x in caps) else None
    nopat=.7*op if op is not None else None
    ep=nopat-.06*cap if nopat is not None and cap is not None else None
    oldcaps=[r[k]['capital_candidate'] for k in ('current','prior')]
    oldep=nopat-.06*sum(oldcaps)/2 if nopat is not None and all(x is not None and x>0 for x in oldcaps) else None
    refcash=(r['checks'].get('cash') or {}).get('reference')
    refdebt=(r['checks'].get('debt') or {}).get('reference')
    return dict(code=r['code'],period=r['period'],doc_id=r['doc_id'],original_sha256=r['sha256'],new_sha256=raw['sha256'],
        same_archive_hash=r['sha256']==raw['sha256'],current=cur,prior=prev,
        deposit_comparison=compare(cur['cash_and_deposits'],refcash),cash_comparison=compare(cur['cash_equivalents'],refcash),
        original_debt_comparison=r['checks'].get('debt'),revised_debt_comparison=compare(cur['debt_candidate'],refdebt),
        annual_capital_candidate=cap,annual_ep_candidate=ep,original_primary_ep_candidate=oldep,
        ep_change=ep-oldep if ep is not None and oldep is not None else None,
        annual_spread_candidate=nopat/cap-.06 if ep is not None else None,
        annual_ep_wacc8_candidate=nopat-.08*cap if ep is not None else None,official_ep=None,official_pass=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('reconciliation');p.add_argument('pilot');p.add_argument('output');p.add_argument('--limit',type=int,default=0);a=p.parse_args()
    base=json.loads(Path(a.reconciliation).read_text()); pilot=json.loads(Path(a.pilot).read_text())
    if base['quality']!='ANNUAL_RECONCILIATION_RESEARCH_ONLY' or pilot['quality']!='SOURCE_AUDIT_ONLY' or base['asof']!=pilot['asof'] or a.limit<0:raise ValueError('invalid input')
    cached={r['code']:r for r in pilot['rows']}
    if len(cached)!=len(pilot['rows']):raise ValueError('duplicate cached code')
    selected=sorted(base['rows'],key=lambda r:r['code'])
    if a.limit: selected=[r for r in selected if r['code'] in cached][:a.limit]
    errors={};out=[];session=requests.Session()
    for r in selected:
        try:
            raw=cached.get(r['code'])
            if raw is None:
                resp=session.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['doc_id'],params={'type':5,'Subscription-Key':os.environ['EDINET_API_KEY']},timeout=60)
                resp.raise_for_status()
                raw=dict(code=r['code'],period=r['period'],doc_id=r['doc_id'],sha256=hashlib.sha256(resp.content).hexdigest(),original_facts=extract(resp.content))
                time.sleep(1)
            out.append(evaluate(r,raw))
        except Exception as e:errors[r['code']]=type(e).__name__
    def coverage(key):
        v=[r[key] for r in out if r[key] is not None]
        return dict(comparable=len(v),within_1pct=sum(x['within_1pct'] for x in v))
    changes=[r['ep_change'] for r in out if r['ep_change'] is not None]
    result=dict(asof=base['asof'],quality='PRIMARY_ANNUAL_RESEARCH_ONLY',coverage='PILOT' if a.limit else 'FULL_MATCHED_COHORT_ATTEMPT',attempted=len(selected),usable=len(out),errors=errors,
        same_archive_hash=sum(r['same_archive_hash'] for r in out),
        cash_vs_provider=coverage('cash_comparison'),deposits_vs_provider=coverage('deposit_comparison'),
        original_debt=coverage('original_debt_comparison'),revised_debt=coverage('revised_debt_comparison'),
        ep_available=sum(r['annual_ep_candidate'] is not None for r in out),ep_changed=sum(abs(x)>1 for x in changes),
        ep_sign_changed=sum((r['annual_ep_candidate']>0)!=(r['original_primary_ep_candidate']>0) for r in out if r['ep_change'] is not None),
        convertible_ambiguity=sum(any(x['convertible_bonds'] not in (None,0) for x in (r['current'],r['prior'])) for r in out),
        official_pass_count=None,rows=out,limitations=['annual fixed tax30% WACC6%/8% research only','JGAAP debt buckets incomplete; IFRS and issuer-specific debt coverage not certified','source archive changes flagged, not treated as verified vintages','no TTM or official pass'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Primary annual EP',json.dumps({k:v for k,v in result.items() if k not in ('rows','errors')},ensure_ascii=False))
    if not out or errors:raise ValueError('incomplete source audit')
if __name__=='__main__':main()
