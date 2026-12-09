"""2W early-move research diagnostics. Missing fundamental/intraday evidence is not a pass."""
import math
import pandas as pd

def assess(frame,asof,features):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof),['High','Low','Close','Volume']].dropna()
    if len(h)<252 or h.index.has_duplicates or h.index[-1]!=pd.Timestamp(asof):
        raise ValueError('insufficient or stale history')
    if not h.apply(lambda s:s.map(math.isfinite)).all().all() or (h.Low<=0).any() or (h.High<h.Close).any() or (h.Low>h.Close).any() or (h.Volume<0).any():
        raise ValueError('invalid bars')
    c=h.Close; close=float(c.iloc[-1])
    r20=float(close/c.iloc[-21]-1)
    gap52=float(close/h.High.tail(252).max()-1)
    weekly=c.resample('W-FRI').last().dropna()
    # Exclude unfinished week from weekly MA.
    weekly=weekly.loc[:pd.Timestamp(asof)]
    above30=bool(close>weekly.tail(30).mean()) if len(weekly)>=30 else None
    atr=features.get('atr_contraction')
    clv=float((2*close-h.High.iloc[-1]-h.Low.iloc[-1])/(h.High.iloc[-1]-h.Low.iloc[-1])) if h.High.iloc[-1]>h.Low.iloc[-1] else None
    rv=features['relative_volume']
    checks=dict(return20_in_range=-.05<=r20<=.08,high52_gap_in_range=-.25<=gap52<=-.05,
        above_weekly30=above30,above_ma25=close>features['ma']['25'],
        contraction=atr<=.8 if atr is not None else None,
        clv_at_least_point2=clv>=.2 if clv is not None else None,
        volume_ratio_in_range=1.2<=rv<=2.2,breakout20=features['breakout20'])
    gate2=10*int(checks['return20_in_range'])+10*int(checks['high52_gap_in_range'])
    # Gate 1 needs verified business and catalyst evidence; gate 3/4 need
    # additional support recovery and actual session VWAP. Never substitute AVWAP.
    return dict(return20=r20,high52_gap=gap52,clv=clv,checks=checks,
        research_gate2=gate2,gate1=None,gate3=None,gate4=None,
        research_watch=bool(gate2==20 and above30 and checks['above_ma25'] and checks['contraction']
            and checks['clv_at_least_point2'] and checks['volume_ratio_in_range'] and checks['breakout20']),
        official_score=None,official_pass=False,decision='diagnostic_only',
        missing=['fundamental_safety','catalyst_3_to_15_sessions','support_recovery','session_vwap'])

OPERATIONAL_VERSION='TWO_WEEK_DAILY_PROXY_V1'

def operational(fin,tech,asof,full,regime):
    """Daily approximation; no claim to intraday VWAP or verified catalyst quality.

    Uses the existing 20/20/30/30 structure with observable substitute fields.
    Price-only replay risk model is retained separately from original orders.
    """
    result=dict(rule_version=OPERATIONAL_VERSION,status='NOT_EVALUABLE',grade=None,
                score=None,timing='NOT_ELIGIBLE',official_pass=None,buy_permission=False,
                original_missing=['verified_current_fundamental_safety','positive_catalyst_3_to_15_sessions',
                                  'intraday_support_recovery','session_vwap'],
                score_basis='daily_proxy_not_original')
    if not full: return dict(result,reason='partial_universe')
    if not fin or fin.get('price_date')!=asof: return dict(result,reason='missing_same_session_financial')
    if fin.get('status')=='excluded_financial': return dict(result,status='EXCLUDED',reason='financial_sector')
    if fin.get('status')!='ok': return dict(result,reason='incomplete_annual_financial')
    d=tech.get('two_week_research') or {}; checks=d.get('checks') or {}
    try:
        op,eq,assets,debt,cash,n,cap=(float(fin[k]) for k in ('operating_income','equity','assets','interest_debt','cash','nopat','capital'))
        close,atr,turnover,rv,ma25=(float(v) for v in (tech['close'],tech['atr14'],tech['turnover20'],tech['relative_volume'],tech['ma']['25']))
        rs=float(tech['relative_strength']['20'])
        rsi=float(tech['momentum']['rsi14'])
        clv=float(d['clv']); r20=float(d['return20']); highgap=float(d['high52_gap'])
        if not all(math.isfinite(x) for x in (op,eq,assets,debt,cash,n,cap,close,atr,turnover,rv,ma25,rs,rsi,clv,r20,highgap)):
            raise ValueError('nonfinite')
        if min(assets,cap,close,atr,ma25)<=0 or min(debt,cash,turnover,rv)<0 or not 0<=rsi<=100:
            raise ValueError('invalid inputs')
        needed=('return20_in_range','high52_gap_in_range','above_weekly30','above_ma25','contraction',
                'clv_at_least_point2','volume_ratio_in_range','breakout20')
        if any(not isinstance(checks.get(k),bool) for k in needed):
            return dict(result,reason='missing_daily_checks')
        gap25=close/ma25-1
        safe=op>0 and eq>0 and eq/assets>=.35 and debt/eq<=1
        # Fundamental safety is annual-only. CF completeness is not CF positivity.
        g1=(5 if op>0 else 0)+(5 if eq>0 and eq/assets>=.35 else 0)+(5 if eq>0 and debt/eq<=1 else 0)+(5 if n/cap>=.08 else 0)
        g2=10*int(checks['return20_in_range'])+10*int(checks['high52_gap_in_range'])
        g3=8*int(checks['above_weekly30'])+6*int(checks['above_ma25'])+8*int(checks['contraction'])+4*int(0<=gap25<=.03)+4*int(45<=rsi<=60)
        g4=10*int(checks['breakout20'])+8*int(checks['volume_ratio_in_range'])+6*int(checks['clv_at_least_point2'])+6*int(rs>0)
        score=g1+g2+g3+g4
        result.update(score=score,gate_scores=dict(safety_proxy=g1,underpricing_proxy=g2,setup_proxy=g3,ignition_proxy=g4),
                      rsi14=rsi,ma25_gap=gap25,relative_strength20=rs,
                      grade='A+' if score>=82 and g3>=22 and g4>=20 else 'A' if score>=76 else 'B' if score>=68 else 'C')
        if close<300 or turnover<100_000_000 or not safe:
            return dict(result,status='FAIL',reason='liquidity_or_annual_safety')
        if rsi>=75 or gap25>=.12 or rv>3:
            return dict(result,status='FAIL',reason='overheat')
        if not (d.get('research_watch') is True and g2==20 and g3>=22 and g4>=20 and rs>0 and score>=76):
            return dict(result,status='WATCH' if score>=68 else 'FAIL',reason='daily_signal_gate')
        # Same experimental parameters as the existing price-only replay.
        stop=close-1.5*atr
        if stop<=0 or (close-stop)/close>.06:
            return dict(result,status='FAIL',reason='risk_width')
        result['levels']=dict(limit=close,stop=stop,target=close+2*(close-stop),rr=2,
                              entry_sessions=3,hold_sessions=10,basis='existing_price_replay_proxy')
        av=tech.get('avwap') or {}; grade=(av.get('grade_diagnostics') or {}).get('research_grade')
        event=av.get('tdnet_event') or {}
        result.update(avwap_grade=grade,tdnet_event_verified=event.get('event_verified') is True)
        result['status']='PASS'
        if regime not in ('A','B'): result['timing']='DEFER_MARKET'
        elif grade not in ('A','A+') or (av.get('values',{}).get('e') or {}).get('verified') is not True:
            result['timing']='WATCH_AVWAP'
        else: result['timing']='REVIEW_CATALYST_AND_INTRADAY'
        return result
    except (KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError) as e:
        return dict(result,reason=str(e))
