"""Research prioritization only. Total DPS and vendor yields are not ordinary dividend evidence."""
import argparse,json,math
from collections import Counter
from pathlib import Path

def num(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (TypeError,ValueError,OverflowError): return None

def assess(row):
    c=row.get('evidence_candidates') or {}
    cf=(c.get('annual_candidate') or {}).get('cashflow') or {}
    cur,prior,close=map(num,(c.get('forecast_total_dps_candidate'),c.get('prior_total_dps_candidate'),row.get('close')))
    avgs=[v for x in (row.get('historical_mean_yields') or {}).values() if (v:=num(x)) is not None and v>0]
    avg=max(avgs,default=None)
    y=cur/close if cur is not None and close is not None and close>0 else None
    paid,ocf,fcf=map(num,(cf.get('dividends_paid_research'),cf.get('operating_cf'),cf.get('fcf_research')))
    checks=dict(
        valid_price=row.get('status')=='ok',
        forecast_available=cur is not None and prior is not None and cur>0 and prior>=0 and not c.get('forecast_conflict'),
        total_dps_maintained=cur>=prior if cur is not None and prior is not None else None,
        total_yield_at_historical_proxy_mean=y>=avg if y is not None and avg is not None else None,
        annual_cashflow_coverage=any(v>=paid for v in (ocf,fcf) if v is not None) if paid is not None and paid>0 and ocf is not None and fcf is not None else None)
    if c.get('forecast_conflict'): status='CONFLICT_REVIEW'
    elif any(v is False for v in checks.values()): status='LOWER_REVIEW_PRIORITY'
    elif any(v is None for v in checks.values()): status='MISSING_CANDIDATE_INPUT'
    else: status='PRIORITY_EVIDENCE_REVIEW'
    return dict(code=row['code'],name=row.get('name',''),status=status,checks=checks,close=close,
        forecast_total_dps=cur,prior_total_dps=prior,forecast_total_yield=y,historical_proxy_mean=avg,
        yield_ratio=y/avg if y is not None and avg else None,ocf=ocf,fcf=fcf,paid=paid,
        cashflow_period=(c.get('annual_candidate') or {}).get('period_end'),
        policy_kinds=c.get('policy_kinds',[]),component_candidate_count=len(c.get('component_candidates') or []),
        latest_observed_tdnet=c.get('latest_observed_tdnet'),timing=(row.get('market_overlay') or {}).get('timing_research'),
        official_pass=None,quality='RESEARCH_REVIEW_ONLY')

def run(root,out):
    root=Path(root); out=Path(out)
    idx=json.loads((root/'index.json').read_text());rows=json.loads((root/'all.json').read_text())
    if idx.get('coverage')!='FULL_ATTEMPT' or idx.get('quality')!='DIAGNOSTIC_ONLY' or idx.get('official_pass_count') is not None or idx.get('attempted')!=idx.get('universe') or len(rows)!=idx['universe'] or len({r['code'] for r in rows})!=len(rows):
        raise ValueError('full unique diagnostic snapshot required')
    if idx.get('candidate_source_errors') or idx.get('provider_outage'):raise ValueError('candidate source failure')
    coverage=idx.get('candidate_source_coverage',{})
    if coverage.get('tdnet')!='FULL_ELIGIBLE_ATTEMPT' or coverage.get('edinet') not in ('FULL_ELIGIBLE_ATTEMPT','ROLLING_FULL_MONTHS'): raise ValueError('full source coverage required')
    records=[assess(r) for r in rows]
    priority=sorted([r for r in records if r['status']=='PRIORITY_EVIDENCE_REVIEW'],key=lambda r:(-(r['yield_ratio'] or 0),r['code']))
    out.mkdir(parents=True,exist_ok=True)
    summary=dict(asof=idx['asof'],attempted=len(records),quality='RESEARCH_REVIEW_ONLY',official_pass_count=None,
        status_counts=dict(Counter(r['status'] for r in records)),priority_with_policy=sum(bool(r['policy_kinds']) for r in priority),
        priority_with_component=sum(r['component_candidate_count']>0 for r in priority),
        priority_timing=dict(Counter(r['timing'] or 'UNKNOWN' for r in priority)))
    for name,value in [('index.json',summary),('priority_review.json',priority),('all_review.json',records)]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
    print('Dividend review summary',json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('out');a=p.parse_args();run(a.root,a.out)
