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

OPERATIONAL_VERSION='PATTERN_0_APPROX_V1'

def completed_levels(pattern, close, atr):
    """Risk from confirmed retest support; target retains the measured-move proxy."""
    try:
        trigger=float(pattern['trigger']); invalid=float(pattern['invalidation'])
        support=float(pattern['recent_support'])
    except (KeyError,ValueError,TypeError): return None
    if not all(math.isfinite(x) and x>0 for x in (trigger,invalid,support,close,atr)):
        return None
    if pattern.get('side')!='long' or not invalid<trigger<close or close/trigger-1>.03:
        return None
    # No stop inside a half-ATR noise band, nor above the prior breakout boundary.
    stop=min(trigger-.5*atr,support-.1*atr)
    if stop<invalid-.1*atr or stop<=0: return None
    target=trigger+(trigger-invalid)
    if target<=close: return None
    return dict(entry_proxy=close,confirmation=trigger,structural_invalid=invalid,
        sl_proxy=stop,tp1_proxy=target,tp2_proxy=trigger+1.5*(trigger-invalid),
        rr_proxy=(target-close)/(close-stop),
        rr_at_least_2=(target-close)/(close-stop)>=2,decision='operational_proxy')

def operational(pattern,f,full=True,completed_cross=False):
    """Explicit lower-bound scoring; research geometry is not proprietary certification."""
    result=dict(rule_version=OPERATIONAL_VERSION,status='NOT_EVALUABLE',stage=None,
                score=None,grade=None,timing='NOT_ELIGIBLE',official_pass=None,buy_permission=False)
    if pattern.get('side')!='long':
        return dict(result,status='EXCLUDED',reason='long_only')
    if not full: return dict(result,reason='partial_universe')
    c=f.get('close'); atr=f.get('atr14'); turnover=f.get('turnover20')
    if not all(isinstance(v,(int,float)) and math.isfinite(v) and v>0 for v in (c,atr,turnover)):
        return dict(result,reason='missing_price_liquidity')
    if c<300 or turnover<100_000_000:
        return dict(result,status='FAIL',reason='liquidity')
    lev=completed_levels(pattern,c,atr) if completed_cross else levels(pattern,c,atr)
    gap=pattern.get('gap')
    stage='P5' if completed_cross else ('P4' if gap is not None and 0<gap<=.02 else
                                        'P3' if gap is not None and 0<=gap<=.06 else None)
    if stage is None: return dict(result,status='FAIL',reason='no_price_stage')
    a=assess(pattern,f)
    points=dict(a['research_scorecard']['points'])
    points['rr']=None if lev is None else (5 if lev['rr_at_least_2'] else 0)
    av=f.get('avwap',{}); values=av.get('values',{})
    av_grade=av.get('grade_diagnostics',{}).get('research_grade')
    volume=f.get('relative_volume')
    aligned=av.get('quality')=='POSITION_ONLY' and all(k in values for k in ('y','s'))
    if aligned and volume is not None:
        pos=sum(values[k].get('gap',0)>0 for k in ('y','s'))
        volume_points=(5 if volume>=1.5 else 0) if completed_cross else (5 if volume<=.8 else 2 if volume<=1 else 0)
        # Missing slope evidence contributes no bonus, not a fabricated observation.
        points['volume_supply']=5*pos+volume_points+(5 if av_grade in ('A','A+') else 0)
    card=scorecard(points)
    score=card['observed']
    result.update(stage=stage,score=score,grade='A' if score>=85 else 'B+' if score>=75 else 'B' if score>=65 else 'below_B',
                  missing=card['missing'],levels=lev,scorecard=card,
                  score_basis='observed_lower_bound',avwap_grade=av_grade)
    required=('geometry','contraction','ma','relative_strength','regime','volume_supply')
    if any(k in card['missing'] for k in required):
        return dict(result,reason='missing_core_evidence')
    if stage=='P3':
        return dict(result,status='WATCH',timing='WATCH_FORMATION')
    if lev is None or not lev['rr_at_least_2'] or score<75:
        return dict(result,status='FAIL',reason='score_or_rr')
    if completed_cross and (volume is None or volume<1.5):
        return dict(result,status='WATCH',timing='WATCH_BREAKOUT_VOLUME')
    if not completed_cross and (volume is None or volume>1):
        return dict(result,status='WATCH',timing='WATCH_VOLUME_CONTRACTION')
    result['status']='PASS'
    regime=f.get('market',{}).get('hysteresis',{}).get('research_grade')
    e_verified=values.get('e',{}).get('verified') is True
    if regime not in ('A','B'): result['timing']='DEFER_MARKET'
    elif not e_verified or av_grade not in ('A','A+'): result['timing']='WATCH_AVWAP_CONFIRMATION'
    elif score<85: result['timing']='WATCH_SCORE'
    else: result['timing']='REVIEW_SMALL_ENTRY' if stage=='P4' else 'REVIEW_BREAKOUT_ADD'
    return result
