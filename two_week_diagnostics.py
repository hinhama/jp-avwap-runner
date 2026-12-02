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
