"""Pattern-0 research scorecard; incomplete evidence never becomes a formal signal."""
import math
from pattern_evidence import extra_points, stage_proxy

WEIGHTS={'geometry':25,'volume_supply':20,'divergence':15,'contraction':10,
         'ma':10,'relative_strength':10,'regime':5,'rr':5}

def scorecard(points):
    if set(points)-set(WEIGHTS): raise ValueError('unknown scoring dimension')
    for k,v in points.items():
        if v is not None and (isinstance(v,bool) or not math.isfinite(v) or not 0<=v<=WEIGHTS[k]):
            raise ValueError('invalid points: '+k)
    missing=[k for k in WEIGHTS if points.get(k) is None]
    observed=sum(v for v in points.values() if v is not None)
    return dict(points={k:points.get(k) for k in WEIGHTS},observed=observed,
                upper_bound=observed+sum(WEIGHTS[k] for k in missing),
                missing=missing,complete=not missing,
                grade=(('A' if observed>=85 else 'B+' if observed>=75 else 'B' if observed>=65 else 'below_B') if not missing else None))

def levels(pattern, close, atr):
    # Research-only measured move; no price levels for MA-cross forecasts.
    try: trigger=float(pattern['trigger']); invalid=float(pattern['invalidation'])
    except (KeyError,ValueError,TypeError): return None
    if not all(math.isfinite(x) and x>0 for x in (trigger,invalid,close,atr)): return None
    side=pattern.get('side')
    if side not in ('long','short'): return None
    sign=1 if side=='long' else -1
    height=sign*(trigger-invalid)
    if height<=0 or sign*(close-invalid)<=0 or sign*(trigger-close)<0: return None
    stop=invalid-sign*.1*atr
    target1=trigger+sign*height
    target2=trigger+sign*1.5*height
    risk=sign*(close-stop)
    if min(stop,target1,target2)<=0 or risk<=0: return None
    rr=sign*(target1-close)/risk
    return dict(entry_proxy=close,confirmation=trigger,structural_invalid=invalid,
                sl_proxy=stop,tp1_proxy=target1,tp2_proxy=target2,rr_proxy=rr,
                rr_at_least_2=rr>=2,decision='diagnostic_only')

def assess(pattern,f):
    # No fabricated geometry, divergence, AVWAP, RS or market points.
    lev=levels(pattern,f['close'],f['atr14'])
    contraction=f.get('atr_contraction')
    points={'contraction':None if contraction is None else (10 if contraction<=.8 else 5 if contraction<=1 else 0),
            'rr':None if lev is None else (5 if lev['rr_at_least_2'] else 0)}
    div=f.get('momentum',{}).get('divergence',{}).get(pattern.get('side'),{})
    if div.get('rsi') is not None and div.get('macd') is not None:
        points['divergence']=7.5*int(div['rsi'])+7.5*int(div['macd'])
    rs=f.get('relative_strength')
    side=pattern.get('side')
    if rs is not None and side in ('long','short'):
        sign=1 if side=='long' else -1
        points['relative_strength']=sum(w for n,w in [('5',2),('20',4),('60',4)] if sign*rs[n]>0)
    extra=extra_points(pattern,f) if 'ma' in f else {}
    partial=extra.pop('volume_supply_partial',None)
    points.update(extra)
    # Keep experimental full-score components distinct from formal evidence.
    research=dict(points)
    geometry=pattern.get('geometry_research')
    if geometry is not None: research['geometry']=geometry
    grade=f.get('market',{}).get('hysteresis',{}).get('research_grade')
    if grade in ('A','B','C') and side in ('long','short'):
        research['regime']=({'A':5,'B':2.5,'C':0} if side=='long' else {'A':0,'B':2.5,'C':5})[grade]
    av=f.get('avwap',{}).get('grade_diagnostics',{})
    if partial is not None and av.get('research_grade') is not None:
        favorable=av['research_grade'] in (('A+','A') if side=='long' else ('C','D'))
        research['volume_supply']=partial+(5 if favorable else 0)
    return dict(scorecard=scorecard(points),research_scorecard=scorecard(research),levels=lev,stage=None,
                research_stage=stage_proxy(pattern,lev),volume_supply_partial=partial,
                official_pass=False,decision='diagnostic_only')
