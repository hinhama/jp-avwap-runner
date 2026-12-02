"""Same-session AVWAP evidence and experimental score components."""
import math

def avwap_evidence(row,asof,close):
    if row.get('status')!='ok' or row.get('price_date')!=asof:
        return dict(quality='UNAVAILABLE')
    try:
        stale=float(row['stale_sessions'])
        source_close=float(row['close_adjusted'])
        if stale!=0 or not math.isfinite(source_close) or source_close<=0 or abs(source_close/close-1)>.005:
            return dict(quality='UNALIGNED')
    except (KeyError,ValueError,TypeError): return dict(quality='UNAVAILABLE')
    values={}
    for k in ('y','e','s'):
        try: x=float(row[k+'_avwap'])
        except (KeyError,ValueError,TypeError): continue
        if math.isfinite(x) and x>0:
            values[k]=dict(value=x,gap=close/x-1,above=close>x,
                           verified=False if k=='e' else None)
    return dict(quality='POSITION_ONLY',values=values,e_source=str(row.get('e_source','')),
                grade=None,slope=None,retest=None)

def extra_points(pattern,f):
    """Provisional research dimensions, not validated formal scoring."""
    side=pattern.get('side')
    if side not in ('long','short'): return {}
    sign=1 if side=='long' else -1
    m=f['ma']; c=f['close']
    points={'ma':sum(w for condition,w in [(sign*(c-m['25'])>0,4),
             (sign*(m['25']-m['75'])>0,3),
             (bool(f['ma25_rising'])==(side=='long'),3)] if condition)}
    # Do not give geometry points without a measured shape-quality score.
    # Do not infer official market grade from the price-only raw grade.
    av=f.get('avwap',{})
    values=av.get('values',{})
    if av.get('quality')=='POSITION_ONLY' and all(k in values for k in ('y','s')):
        v=f['relative_volume']
        pos=sum(1 for k in ('y','s') if sign*values[k]['gap']>0)
        points['volume_supply']=5*pos+(5 if v<=.8 else 2 if v<=1 else 0)
        # Remaining five points require confirmed E/slope/retest evidence.
        # Keep this partial component separate from completed dimensions.
        points['volume_supply_partial']=points.pop('volume_supply')
    return points

def stage_proxy(pattern,levels):
    if levels is None: return None
    gap=pattern.get('gap')
    if gap is None: return None
    if 0<gap<=.02 and levels['rr_at_least_2']: return 'P4_RESEARCH'
    if 0<=gap<=.06: return 'P3_RESEARCH'
    return None
