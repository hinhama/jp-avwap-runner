"""TTM EP candidate with three observed capital snapshots, not five-quarter certification."""
import argparse,json,math
from collections import Counter
from pathlib import Path
from datetime import date,datetime,timedelta
from ep_annual_reconciliation import capital,compare
from ep_primary_annual import assess_period
from ep_ttm_operating_bridge import value
from edinet_history_facts import TAGS
from ep_interim_context_recovery import prev_year

def positive(x):
    return isinstance(x,(int,float)) and math.isfinite(x) and x>0

def calculate(b,a,h):
    report=h['report'];code=report['secCode'][:4]
    if code!=a['code'] or code!=b['code'] or b['annual_doc']!=a['doc_id'] or b['interim_doc']!=report['docID']:raise ValueError('source_mismatch')
    if not a['same_archive_hash'] or a['new_sha256']!=b['annual_sha256'] or h['sha256']!=b['interim_sha256']:raise ValueError('hash_mismatch')
    if a['period']!=b['annual_period'] or report['periodEnd']!=b['ttm_end']:raise ValueError('period_mismatch')
    hs,he,ae=map(date.fromisoformat,(report['periodStart'],report['periodEnd'],a['period']))
    prior=prev_year(he)
    if hs!=ae+timedelta(days=1) or not prior<ae<he or not 350<=(he-prior).days<=380:raise ValueError('duration_mismatch')
    dates={'Prior1InterimInstant':str(prior),'Prior1YearInstant':str(ae),'CurrentInterimInstant':str(he)}
    facts=[f for f in h['facts'] if f.get('period_verified') is True and dates.get(f.get('context'))==f.get('instant') and f.get('context') in dates]
    snapshots={}
    for prefix in ('Prior1Interim','Prior1Year','CurrentInterim'):
        base=capital(facts,prefix)
        snapshots[prefix]=assess_period(facts,base,prefix)
    annual=a['current'];mid=snapshots['Prior1Year']
    # Compare the same balance-sheet date across the two filing vintages.
    checks={k:compare(mid.get(k),annual.get(k)) for k in ('equity','cash_equivalents','debt_candidate','capital_candidate')}
    if not all(v and v['within_1pct'] for v in checks.values()):raise ValueError('annual_interim_capital_continuity_unconfirmed')
    caps=[snapshots['Prior1Interim']['capital_candidate'],annual['capital_candidate'],snapshots['CurrentInterim']['capital_candidate']]
    if not all(positive(v) for v in caps):raise ValueError('missing_or_nonpositive_capital')
    # Trapezoidal mean, calendar-day weighted; no claim of observing the missing quarter ends.
    d1,d2=(ae-prior).days,(he-ae).days
    avg=((caps[0]+caps[1])*d1+(caps[1]+caps[2])*d2)/(2*(d1+d2))
    endmean=(caps[0]+caps[2])/2
    op=b['ttm_operating_income_candidate']
    if not isinstance(op,(int,float)) or not math.isfinite(op):raise ValueError('missing_operating_profit')
    nopat=.7*op
    return dict(code=code,ttm_end=str(he),annual_doc=a['doc_id'],interim_doc=report['docID'],
        capital_snapshots=snapshots,annual_interim_checks=checks,average_capital_candidate=avg,
        endpoint_average_capital_candidate=endmean,ttm_operating_income_candidate=op,
        ttm_roic_candidate=nopat/avg,ttm_ep_candidate=nopat-.06*avg,ttm_ep_wacc8_candidate=nopat-.08*avg,
        ttm_ep_endpoint_sensitivity=nopat-.06*endmean,official_ep=None,official_grade=None,official_pass=None,
        blockers=['unverified_debt_completeness','half_year_sampling_not_quarterly_average','tax_and_wacc_assumptions','official_rule_unconfirmed'])

def build(primary,interim,bridge):
    if primary['quality']!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary['coverage']!='FULL_MATCHED_COHORT_ATTEMPT' or primary['errors'] or primary['usable']!=primary['attempted']:raise ValueError('primary input invalid')
    if interim.get('context_basis')!='EXACT_XBRL_PERIODS' or interim['errors'] or interim['usable']!=interim['attempted']:raise ValueError('interim input invalid')
    if bridge['quality']!='TTM_OPERATING_PROFIT_CANDIDATE_ONLY' or bridge['cutoff'][:10]!=interim['end'] or primary['asof']!=interim['end']:raise ValueError('asof mismatch')
    def index(rows,key):
        d={key(r):r for r in rows}
        if len(d)!=len(rows):raise ValueError('duplicate keys')
        return d
    aa=index(primary['rows'],lambda r:r['code']);hh=index(interim['rows'],lambda r:r['report']['docID'])
    rows=[];errors=Counter();rejected=[]
    for b in bridge['rows']:
        try:rows.append(calculate(b,aa[b['code']],hh[b['interim_doc']]))
        except (KeyError,ValueError,TypeError) as e:
            reason=str(e)[:120];errors[reason]+=1;rejected.append(dict(code=b['code'],reason=reason))
    return dict(asof=primary['asof'],quality='TTM_EP_HALF_YEAR_CANDIDATE_ONLY',attempted=len(bridge['rows']),usable=len(rows),
        positive_ep=sum(r['ttm_ep_candidate']>0 for r in rows),positive_stress=sum(r['ttm_ep_wacc8_candidate']>0 for r in rows),
        spread_3pct=sum(r['ttm_roic_candidate']>=.09 for r in rows),errors=dict(errors),rejected=rejected,rows=rows,official_pass_count=None)

def main():
    p=argparse.ArgumentParser();p.add_argument('primary');p.add_argument('interim');p.add_argument('bridge');p.add_argument('output');a=p.parse_args()
    r=build(*[json.loads(Path(x).read_text()) for x in (a.primary,a.interim,a.bridge)])
    Path(a.output).write_text(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    print('TTM capital bridge',json.dumps({k:v for k,v in r.items() if k not in ('rows','rejected')},ensure_ascii=False))
    if not r['usable']:raise ValueError('no capital candidates')
if __name__=='__main__':main()
