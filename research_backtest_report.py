"""Descriptive research validation; not a fitted or independently validated strategy."""
from collections import Counter
from signal_performance import aggregate
from math import sqrt

def summary(rows):
    stats=aggregate(rows).get('ALL',{})
    closed=[r for r in rows if r['status']=='closed']
    if not closed:return dict(stats,closed=0,signals=len(rows),distinct_closed_codes=0,win_rate_wilson95=None)
    n=len(closed); p=sum(r['net_return']>0 for r in closed)/n; z=1.96
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return dict(stats,distinct_closed_codes=len({r['code'] for r in closed}),
        win_rate_wilson95=[max(0,center-half),min(1,center+half)])

def report(rows):
    variants={'all':rows,'AB_only':[r for r in rows if r['regime'] in ('A','B')],
        'AB_positive_RS20':[r for r in rows if r['regime'] in ('A','B') and r.get('relative_strength') is not None and r['relative_strength']['20']>0]}
    years=sorted({r['signal_date'][:4] for r in rows})
    out={}
    for name,rs in variants.items():
        # Group by signal year; exclude cross-year closures from each year's resolved sample.
        by_year={}
        for y in years:
            cohort=[r for r in rs if r['signal_date'][:4]==y]
            resolved=[r for r in cohort if r['status']=='closed' and r['exit_date'][:4]==y]
            by_year[y]=dict(summary(resolved),cohort_signals=len(cohort),
                excluded_cross_year_or_unresolved=len(cohort)-len(resolved))
        cost={}
        for bps in (20,50,100):
            adjusted=[{**r,'net_return':r['net_return']-(bps-20)/10000} if r['status']=='closed' else r for r in rs]
            cost[str(bps)]=summary(adjusted)
        out[name]=dict(by_signal_year=by_year,cost_sensitivity=cost,
            regime_counts=dict(Counter(r['regime'] for r in rs)))
    return dict(variants=out,quality='DESCRIPTIVE_RESEARCH_ONLY',
        limitations=['year comparisons are descriptive, not independent holdout after rules were inspected',
                     'Wilson interval assumes independent trades; clustered signals may be correlated',
                     'cost sensitivity assumes unchanged fills and subtracts incremental round-trip costs'])
