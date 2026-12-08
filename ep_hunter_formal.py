"""Operational rule v1; no grade promotion on missing primary evidence."""
import argparse,json,math
from pathlib import Path
from collections import Counter

def num(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def check(x,op,y):
    return op(x,y) if num(x) else None
def ge(x,y):return x>=y
def gt(x,y):return x>y
def le(x,y):return x<=y
def tri(value):return value if isinstance(value,bool) else None
def conjunction(checks):
    if False in checks.values():return 'FAIL'
    return 'NOT_EVALUABLE' if None in checks.values() else 'PASS'

def grade(h,t,v,f,m,rules):
    a=rules['annual']; q=rules['ttm']; p=rules['forecast']; s=rules['s']; overlay=rules['value_dividend_overlay']
    latest=t.get('ttm_capital_bridge') or {}; fc=f.get('forecast_evidence') or {}
    hist=h.get('history') or []
    eps=[x.get('ep_candidate') for x in hist]
    annual_yoy=eps[-1]/eps[-2]-1 if len(eps)>=2 and num(eps[-1]) and num(eps[-2]) and eps[-2]>0 else None
    annual_ep=hist[-1].get('ep_candidate') if hist else None
    checks={
        'five_positive_increasing_annual_ep':tri(h.get('increasing_positive_ep')),
        'annual_ep_growth':check(annual_yoy,ge,a['latest_growth_min']),
        'annual_ep_ev':check(h.get('ep_ev'),ge,a['ep_ev_min']),
        'annual_roic':check(v.get('annual_roic'),ge,a['roic_min']),
        'annual_spread':check(h.get('spread'),ge,a['spread_min']),
        'annual_wacc8':check(h.get('ep_stress'),gt,0),
        'five_positive_operating_cf':tri(h.get('operating_cf_all_positive')),
        'fcf_positive':check((v.get('cashflow') or {}).get('fcf_research'),gt,0),
        'ttm_ep_growth':check(f.get('ttm_ep_yoy_candidate'),ge,q['growth_min']),
        'ttm_ep_ev':check(t.get('ttm_ep_ev_candidate'),ge,q['ep_ev_min']),
        'ttm_wacc8':check(latest.get('ttm_ep_wacc8_candidate'),gt,0),
        'forecast_ep_positive':check(f.get('forecast_ep_constant_capital_candidate'),gt,0),
        'forecast_ep_growth':check(f.get('forecast_ep_vs_annual_candidate'),ge,p['ep_growth_vs_annual_min']),
        # False here is lack of certification, NOT proof of a failed financial condition.
        'annual_debt_verified':True if f.get('annual_debt_complete_verified') is True else None,
        'ttm_debt_verified':True if f.get('ttm_debt_complete_verified') is True else None,
        'forecast_revision_verified':True if fc.get('latest_revision_verified') is True else None,
        'cashflow_verified':True if (v.get('cashflow') or {}).get('cashflow_verified') is True else None,
        'annual_source_continuity':True if len(h.get('capital_continuity',[]))==4 and all(x is True for x in h['capital_continuity']) else None,
    }
    decision=conjunction(checks)
    # Unverified negative proxies do not certify a formal rejection; grade status and
    # numerical screening result are separate. A pass needs every primary evidence gate.
    screening={k:x for k,x in checks.items() if k not in ('annual_debt_verified','ttm_debt_verified','forecast_revision_verified','cashflow_verified','annual_source_continuity')}
    screening_status=conjunction(screening)
    certified=all(checks[k] is True for k in ('annual_debt_verified','ttm_debt_verified','forecast_revision_verified','cashflow_verified','annual_source_continuity'))
    g=None
    if certified and decision=='PASS':
        sg=[check(h.get('ep_ev'),ge,s['ep_ev_min']),check(v.get('annual_roic'),ge,s['roic_min']),check(f.get('ttm_ep_yoy_candidate'),ge,s['ttm_growth_min'])]
        g='S' if all(x is True for x in sg) else 'A'
    formal_status='PASS' if g else 'FAIL' if certified and decision=='FAIL' else 'NOT_EVALUABLE'
    vc={'per':check(v.get('annual_per'),le,overlay['annual_per_max']),'pbr':check(v.get('annual_pbr'),le,overlay['pbr_max']),
        'ordinary_yield':check(v.get('verified_forecast_ordinary_yield'),ge,overlay['forecast_ordinary_yield_min']),
        'topix_lag':check((m.get('topix_relative') or {}).get('60'),le,overlay['topix_relative_60_max']),
        'not_ai_semiconductor_dependent':tri(v.get('verified_non_ai_semiconductor_dependent'))}
    timing='DEFER' if m.get('research_market_regime')=='C' else 'WATCH'
    if g and m.get('official_market_regime')=='A' and m.get('latest_release_verified') is True and m.get('official_avwap_verified') is True and check(m.get('above_count'),ge,rules['timing']['min_above_avwap']) is True and check(m.get('rising_count'),ge,rules['timing']['min_rising_avwap']) is True:timing='ELIGIBLE'
    return dict(code=h['code'],formal_status=formal_status,official_grade=g,official_pass=True if g else False if formal_status=='FAIL' else None,
        numerical_screening=screening_status,checks=checks,missing=[k for k,x in checks.items() if x is None],
        failed_numeric=[k for k,x in screening.items() if x is False],value_dividend_status=conjunction(vc),value_dividend_checks=vc,timing=timing,
        official_buy_permission=timing=='ELIGIBLE',annual_ep=annual_ep,annual_ep_growth=annual_yoy,annual_ep_ev=h.get('ep_ev'),
        ttm_ep_ev=t.get('ttm_ep_ev_candidate'),ttm_ep_yoy=f.get('ttm_ep_yoy_candidate'),forecast_ep=f.get('forecast_ep_constant_capital_candidate'))

def build(h,t,v,f,m,rules,expected_asof=None):
    expected=['EP_PRIORITY_EVIDENCE_ONLY','EP_PRIORITY_TTM_EVIDENCE_ONLY','EP_VALUATION_EVIDENCE_ONLY','EP_FINANCIAL_COMPLETION_RESEARCH_ONLY','EP_MARKET_EVIDENCE_ONLY']
    sources=(h,t,v,f,m)
    if any(x.get('quality')!=q for x,q in zip(sources,expected)) or len({x.get('asof') for x in sources})!=1 or h.get('errors'):raise ValueError('source mismatch')
    asof=h['asof']
    if expected_asof and asof!=expected_asof:raise ValueError('stale evidence')
    maps=[]
    for x in sources:
        ix={r['code']:r for r in x['rows']}
        if len(ix)!=len(x['rows']):raise ValueError('duplicate code')
        maps.append(ix)
    codes=set(maps[1])
    if not codes or any(set(ix)!=codes for ix in maps[2:]) or not codes<=set(maps[0]):raise ValueError('candidate coverage mismatch')
    rows=[grade(*(ix[c] for ix in maps),rules) for c in sorted(codes)]
    counts=dict(Counter(r['formal_status'] for r in rows))
    return dict(asof=asof,rule_version=rules['version'],quality='FORMAL_RULE_PARTIAL_COVERAGE',coverage='PRIORITY_COHORT_ONLY',
        selected=len(rows),evaluated=counts.get('PASS',0)+counts.get('FAIL',0),cohort_pass_count=counts.get('PASS',0),
        cohort_not_evaluable=counts.get('NOT_EVALUABLE',0),official_pass_count=None,market_regime=m.get('market_regime'),
        official_buy_permission=False,status_counts=counts,rows=rows,
        limitations=['whole market not formally evaluated','thresholds operational, not statistically optimized','no certification inferred from proxy data'])

def main():
    p=argparse.ArgumentParser()
    for x in ('history','ttm','valuation','financial','market','rules','output'):p.add_argument(x)
    p.add_argument('--asof');a=p.parse_args()
    res=build(*[json.loads(Path(getattr(a,x)).read_text()) for x in ('history','ttm','valuation','financial','market','rules')],expected_asof=a.asof)
    Path(a.output).write_text(json.dumps(res,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('EP formal result',json.dumps({k:v for k,v in res.items() if k!='rows'},ensure_ascii=False))
    for r in res['rows']:print('EP formal row',json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
