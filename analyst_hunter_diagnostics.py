"""Analyst Hunter research scoring; missing revisions never imply zero or a pass."""
import math
WEIGHTS=dict(consensus=20,coverage=10,upside=15,target_revision=15,eps_revision=15,rating_revision=10,fundamental=10,technical=5)
def number(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError): return None
def assess(data):
    p=dict.fromkeys(WEIGHTS)
    n=number(data.get('analyst_count')); rating=number(data.get('consensus_5_bullish'))
    close=number(data.get('close')); target=number(data.get('target_mean'))
    upside=target/close-1 if close and close>0 and target and target>0 else None
    if n is not None and n>=0 and n.is_integer(): p['coverage']=10 if n>=8 else 7 if n>=5 else 0
    if rating is not None and 1<=rating<=5: p['consensus']=20 if rating>=4.2 else 10 if rating>=3.8 else 0
    if upside is not None: p['upside']=15 if .15<=upside<=.50 else 5 if .50<upside<=.60 or .05<=upside<.15 else 0
    a,b=number(data.get('target_revision_1m')),number(data.get('target_revision_3m'))
    if a is not None and b is not None: p['target_revision']=15 if min(a,b)>0 else 8 if min(a,b)>=0 else 0
    e=number(data.get('eps_revision_1m'))
    if e is not None: p['eps_revision']=15 if e>0 else 5 if e==0 else 0
    up,down=number(data.get('upgrades')),number(data.get('downgrades'))
    if up is not None and down is not None and min(up,down)>=0: p['rating_revision']=10 if up>down else 5 if up==down else 0
    for k in ('fundamental','technical'):
        v=number(data.get(k+'_research_points'))
        if v is not None and 0<=v<=WEIGHTS[k]: p[k]=v
    missing=[k for k,v in p.items() if v is None]
    score=sum(v for v in p.values() if v is not None)
    quality_flags=[]
    if upside is not None and upside>.60: quality_flags.append('extreme_target_upside')
    for k in ('freshness_verified','split_basis_verified','corporate_actions_checked'):
        if data.get(k) is not True: quality_flags.append(k)
    grade=None if missing else ('ACE_PROXY' if score>=85 else 'A_PROXY' if score>=75 else 'B_PLUS_PROXY' if score>=65 else 'WATCH')
    if grade and quality_flags:
        grade={'ACE_PROXY':'A_PROXY','A_PROXY':'B_PLUS_PROXY','B_PLUS_PROXY':'WATCH','WATCH':'WATCH'}[grade]
    return dict(points=p,observed_score=score,upper_bound=score+sum(WEIGHTS[k] for k in missing),
        missing=missing,quality_flags=quality_flags,upside=upside,research_grade=grade,
        basic_gate=bool(n is not None and n>=5 and rating is not None and 4.2<=rating<=5),
        official_pass=False,official_score=None,decision='diagnostic_only')
