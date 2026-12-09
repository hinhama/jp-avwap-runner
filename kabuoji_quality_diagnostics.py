"""Annual financial quality and overlap diagnostics, not Kabu-oji's proprietary score."""
import math

def assess(fin,tech,asof):
    result=dict(official_score=None,official_pass=False,business_location=None,
                decision='diagnostic_only',financial_research=None,technical_research=None)
    if not fin or fin.get('status')!='ok' or fin.get('price_date')!=asof:
        result['reason']='missing clean same-session financial evidence'
        return result
    try:
        n,cap,debt,cash,ep,prev,old=(float(fin[k]) for k in
            ('nopat','capital','interest_debt','cash','ep','ep_previous','ep_two_years_ago'))
        if not all(math.isfinite(x) for x in (n,cap,debt,cash,ep,prev,old)) or cap<=0 or min(debt,cash)<0:
            raise ValueError('invalid financial metrics')
        roic=n/cap
        checks=dict(roic_above_9pct=roic>=.09,positive_ep=ep>0,
                    ep_growth_three_years=ep>prev>old,
                    ep_positive_wacc8=n-.08*cap>0,
                    net_cash=cash>=debt)
        result['financial_research']=dict(roic=roic,checks=checks,passed=sum(checks.values()),
            total=len(checks),basis='annual fixed-tax EP proxy')
    except (KeyError,ValueError,TypeError) as e:
        result['reason']=str(e)
        return result
    f=tech.get('fujiko_inputs',{})
    av=tech.get('avwap',{}).get('grade_diagnostics',{})
    result['technical_research']=dict(stage2=f.get('stage2_proxy'),avwap=av.get('research_grade'),
        overheated=f.get('overheated'),freshness=f.get('freshness'))
    result['research_overlap']=bool(all(checks.values()) and f.get('research_phase') in ('K_PLUS_PROXY','ACE_PROXY')
        and f.get('freshness')=='FRESH' and not f.get('overheated',True)
        and av.get('research_grade') in ('A','A+'))
    result['missing_formal']=['business_location','formal_financial_score','formal_long_term_technical_score','mandatory_gates']
    return result

OPERATIONAL_VERSION='KABUOJI_PROXY_V1'

def long_term(frame,asof):
    """Weekly features use completed weeks only; current close may be midweek."""
    import pandas as pd
    import numpy as np
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    end=pd.Timestamp(asof)
    c=h.sort_index().loc[:end,'Close'].dropna()
    if c.index.has_duplicates or c.empty or c.index[-1]!=end or not c.map(math.isfinite).all() or (c<=0).any():
        raise ValueError('invalid long-term prices')
    w=c.resample('W-FRI').last().dropna()
    w=w.loc[w.index<=end]
    if len(w)<53: raise ValueError('need 53 completed weekly observations')
    # Reject missing weeks, apart from market-wide holiday weeks.
    import exchange_calendars as xc
    cal=xc.get_calendar('XTKS')
    sessions=pd.DatetimeIndex(cal.sessions_in_range(w.index[-53]-pd.Timedelta(days=6),end))
    if sessions.tz is not None: sessions=sessions.tz_localize(None)
    expected=pd.Series(1,index=sessions).resample('W-FRI').sum()
    expected=expected.loc[(expected.index<=end)&(expected>0)]
    if not expected.index.isin(w.index).all(): raise ValueError('weekly history gap')
    y=np.log(w.tail(52).to_numpy(dtype=float)); x=np.arange(len(y))
    slope,intercept=np.polyfit(x,y,1)
    total=float(((y-y.mean())**2).sum())
    r2=1-float(((y-(slope*x+intercept))**2).sum())/total if total>0 else 0.0
    m52=float(w.tail(52).mean()); m26=float(w.tail(26).mean())
    return dict(ma52=m52,ma26=m26,ma52_rising=bool(m52>w.iloc[:-1].tail(52).mean()),
                close_to_ma52=float(c.iloc[-1]/m52),log_slope=float(slope),
                trend_r2=max(0.,min(1.,r2)),weekly_volatility=float(w.tail(53).pct_change().dropna().std()))

def operational(fin,tech,asof,full,regime):
    """Reduced 60-point daily proxy, not the original 100-point assessment.

    Business positioning, EPS/CF five-year history, net profit, capital allocation
    and catalyst evidence are not inferred. The original mandatory gates remain
    unverified; no original formal pass or automatic order is possible.
    """
    result=dict(rule_version=OPERATIONAL_VERSION,status='NOT_EVALUABLE',grade=None,
                score=None,score_max=60,official_pass=None,buy_permission=False,
                timing='NOT_ELIGIBLE',original_score=None,
                original_missing=['business_position','net_profit','five_year_operating_cf',
                    'eps_bps_sales_history','capital_allocation','monthly_rsi','catalysts','DPUP_REVE'])
    if not full: return dict(result,reason='partial_universe')
    if not fin or fin.get('price_date')!=asof: return dict(result,reason='missing_same_session_financial')
    sector=fin.get('sector')
    if not isinstance(sector,str) or not sector.strip(): return dict(result,reason='missing_sector')
    if any(x in sector for x in ('銀行','証券','保険','その他金融','不動産','金融','リース','Financial','Real Estate')):
        return dict(result,status='EXCLUDED',reason='special_sector')
    if fin.get('status')!='ok': return dict(result,reason='financial_proxy_incomplete')
    try:
        n,cap,debt,cash,ep,prev,old,equity,assets,op,mc,ev=(float(fin[k]) for k in
            ('nopat','capital','interest_debt','cash','ep','ep_previous','ep_two_years_ago',
             'equity','assets','operating_income','market_cap','ev'))
        turnover=float(tech['turnover20'])
        if not all(math.isfinite(x) for x in (n,cap,debt,cash,ep,prev,old,equity,assets,op,mc,ev,turnover)):
            raise ValueError('nonfinite')
        if min(cap,assets,mc,turnover)<=0 or min(debt,cash)<0: raise ValueError('invalid balances')
        gates=dict(market_cap=mc>=100_000_000_000,turnover=turnover>=500_000_000,
            operating_profit=op>0,equity=equity>0,equity_ratio=equity/assets>=.35,
            debt_equity=equity>0 and debt/equity<=1)
        result['gates']=gates
        if not all(gates.values()): return dict(result,status='FAIL',reason='observable_core_gate')
        if ev<=0: return dict(result,reason='nonpositive_ev')
        w=tech['kabuoji_weekly']
        if not all(math.isfinite(float(w[x])) for x in ('ma52','ma26','close_to_ma52','log_slope','trend_r2','weekly_volatility')):
            raise ValueError('invalid weekly features')
        gates['weekly_trend']=w['close_to_ma52']>=.95 and w['ma52_rising'] is True
        if not gates['weekly_trend']: return dict(result,status='FAIL',reason='weekly_gate')
        roic=n/cap; eq=equity/assets; de=debt/equity
        # 25 financial-quality points, 15 valuation points, 20 long-term points.
        # CF completeness is a data availability flag, never a positive CF claim.
        finance=(8 if roic>=.15 else 6 if roic>=.10 else 3 if roic>=.08 else 0)
        finance+= (6 if ep>prev>old and old>0 else 3 if ep>0 and ep>prev else 0)
        finance+= (5 if eq>=.55 and de<=.5 else 3)
        finance+= (6 if n-.08*cap>0 else 0)
        ep_ev=ep/ev; earnings_ev=op/ev
        valuation=(8 if ep_ev>=.05 else 6 if ep_ev>=.03 else 3 if ep_ev>0 else 0)
        valuation+=(4 if earnings_ev>=.10 else 2 if earnings_ev>=.06 else 0)
        valuation+=(3 if cash>=debt else 1 if de<=.5 else 0)
        technical=(8 if w['log_slope']>0 and w['trend_r2']>=.65 else 4 if w['log_slope']>0 and w['trend_r2']>=.35 else 0)
        technical+=(5 if w['ma26']>w['ma52'] and w['close_to_ma52']>=1 else 2)
        technical+=(3 if w['weekly_volatility']<=.035 else 1 if w['weekly_volatility']<=.055 else 0)
        technical+=4
        score=finance+valuation+technical
        result.update(score=score,subscores=dict(financial=finance,valuation=valuation,technical=technical),
                      roic=roic,ep_ev=ep_ev,equity_ratio=eq,debt_equity=de,
                      grade='S_PROXY' if score>=51 else 'A_PROXY' if score>=45 else 'B_PROXY' if score>=39 else 'BELOW_B')
        if score<45 or finance<17 or technical<12:
            return dict(result,status='FAIL',reason='proxy_score_gate')
        av=tech.get('avwap',{}).get('grade_diagnostics',{})
        timing='DEFER_MARKET' if regime not in ('A','B') else (
            'WATCH_AVWAP' if av.get('research_grade') not in ('A','A+') or av.get('e_verified') is not True else 'REVIEW_MANUAL_GATES')
        return dict(result,status='PASS',timing=timing)
    except (ValueError,TypeError,KeyError,ZeroDivisionError,OverflowError) as e:
        return dict(result,reason=str(e))
