"""July Hunter entry plan. Only explicitly verified ordinary yield series are eligible."""
import math
from statistics import mean
from datetime import date,timedelta

def assess(dps, observations, asof, *, ordinary_verified=False, history_verified=False):
    out=dict(official_pass=None,decision='insufficient_evidence',missing=[])
    if ordinary_verified is not True or history_verified is not True:
        out['missing'].append('verified_ordinary_dividend_and_yield_history')
        return out
    try:
        end=date.fromisoformat(asof)
        d=float(dps)
        if not math.isfinite(d) or d<=0: raise ValueError()
        rows=[]
        for r in observations:
            day=date.fromisoformat(r['date']); y=float(r['yield'])
            if day>end or not math.isfinite(y) or y<0: raise ValueError()
            if r.get('comparable') is not True: raise ValueError()
            rows.append((day,y))
        rows.sort()
        if len({r[0] for r in rows})!=len(rows) or not rows or rows[-1][0]!=end: raise ValueError()
    except (ValueError,TypeError,KeyError,OverflowError):
        out['missing'].append('valid_dated_comparable_yields')
        return out
    averages={}
    for n in (1,2,3):
        try: start=end.replace(year=end.year-n)
        except ValueError: start=end.replace(year=end.year-n,day=28)
        q=[y for day,y in rows if day>=start]
        if rows[0][0]<=start+timedelta(days=7) and len(q)>=220*n:
            averages[str(n)]=mean(q)
    if len(rows)>=660: averages['all_comparable']=mean(y for _,y in rows)
    if not all(k in averages for k in ('1','2','3','all_comparable')):
        out['missing'].append('complete_1_2_3_year_and_comparable_history')
        return out
    avg=max(averages.values())
    # Reproducible upper decile; source must already exclude abnormal/special distributions.
    ordered=sorted(y for _,y in rows)
    q=.9*(len(ordered)-1); i=int(q)
    high=ordered[i]+(q-i)*(ordered[min(i+1,len(ordered)-1)]-ordered[i])
    if avg<=0 or high<=avg:
        out['missing'].append('distinct_reproducible_high_yield_band')
        return out
    p1,p2=d/avg,d/high
    stages=[dict(price=p1+(p2-p1)*fraction,allocation=weight) for fraction,weight in zip((0,.25,.5,.75,1),(.10,.15,.20,.25,.30))]
    out.update(decision='entry_plan_research_only',averages=averages,yield_avg=avg,yield_high=high,start_price=p1,strong_price=p2,stages=stages)
    return out
