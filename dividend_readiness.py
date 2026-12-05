"""Audit candidate evidence separately from formal qualification and timing."""
from collections import Counter

def assess(row):
    c=row.get('evidence_candidates') or {}
    f=row.get('forecast_research') or {}
    m=row.get('market_overlay') or {}
    annual=c.get('annual_candidate') or {}
    cf=annual.get('cashflow') or {}
    observed={
        'price_history':row.get('status')=='ok',
        'tdnet_document':bool(c.get('tdnet_documents')),
        'annual_report':bool(c.get('annual_documents')),
        'total_forecast':c.get('forecast_total_dps_candidate') is not None and not c.get('forecast_conflict'),
        'cashflow_candidate':cf.get('operating_cf') is not None and cf.get('fcf_research') is not None and cf.get('dividends_paid_research') is not None,
        'policy_candidate':bool(c.get('policy_kinds')),
    }
    missing=set(f.get('missing') or [])
    if 'forecast_ordinary_yield' not in f: missing.add('verified_latest_ordinary_dps')
    if f.get('entry_plan',{}).get('decision')!='entry_plan_research_only': missing.add('verified_ordinary_yield_history')
    if f.get('safety_gate',{}).get('decision')!='safety_gate_research_pass': missing.add('verified_dividend_safety')
    if m.get('regime') not in ('A','B','C'): missing.add('same_session_regime')
    if m.get('avwap_grade') not in ('A+','A','B','C','D'): missing.add('aligned_avwap')
    if not observed['price_history']: missing.add('valid_price_history')
    if c.get('forecast_conflict'): missing.add('resolve_forecast_conflict')
    # Candidate coverage never substitutes for verification.
    missing.add('formal_rule_and_market_gate_validation')
    return dict(observed=observed,missing=sorted(missing),official_pass=None,
                decision='REVIEW_REQUIRED',priority_points=sum(observed.values()))

def summarize(rows):
    queue=[dict(code=r['code'],name=r.get('name',''),watch=bool(r.get('watch')),**r['readiness'])
           for r in rows]
    queue.sort(key=lambda r:(not r['watch'],-r['priority_points'],r['code']))
    return queue,dict(official_pass_count=None,review_required=len(queue),
        observed_counts=dict(Counter(k for r in queue for k,v in r['observed'].items() if v)),
        missing_counts=dict(Counter(k for r in queue for k in r['missing'])),
        three_source_overlap=sum(all(r['observed'][k] for k in ('price_history','tdnet_document','annual_report')) for r in queue))
