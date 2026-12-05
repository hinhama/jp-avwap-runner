"""Verified ordinary-dividend evidence gate. Missing evidence is never a pass."""
import math
from datetime import date

def number(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (TypeError,ValueError): return None

def assess(history,evidence,asof):
    out=dict(official_pass=None,decision='insufficient_evidence',missing=[],checks={})
    e=evidence or {}
    try:
        valid=date.fromisoformat(e.get('disclosed_on',''))<=date.fromisoformat(asof)
        valid=valid and date.fromisoformat(e.get('fiscal_end',''))>=date.fromisoformat(asof)
    except (ValueError,TypeError): valid=False
    if not valid or not e.get('source_url') or e.get('verified') is not True:
        out['missing'].append('verified_current_company_disclosure')
        return out
    ordinary=number(e.get('forecast_ordinary_dps'))
    prior=number(e.get('prior_ordinary_dps'))
    close=number(history.get('close'))
    averages=[number(x) for x in history.get('historical_mean_yields',{}).values()]
    averages=[x for x in averages if x is not None and x>0]
    high=number(history.get('historical_yield_p90'))
    if ordinary is None or ordinary<0 or prior is None or prior<0 or not close or close<0 or not averages:
        out['missing'].append('ordinary_dividend_or_yield_history')
        return out
    if e.get('special_dividend_excluded') is not True:
        out['missing'].append('special_dividend_exclusion')
        return out
    avg=max(averages)
    out.update(forecast_ordinary_yield=ordinary/close,forecast_start_price=ordinary/avg,
               forecast_strong_price=ordinary/high if high and high>=avg else None)
    out['checks'].update(dividend_maintained=ordinary>=prior,above_historical_mean=ordinary/close>=avg)
    for k in ('operating_cf','free_cf','annual_cash_dividends'):
        if number(e.get(k)) is None: out['missing'].append(k)
    if e.get('cashflow_verified') is not True: out['missing'].append('verified_cashflow')
    if e.get('policy_verified') is not True: out['missing'].append('verified_dividend_policy')
    if not out['missing']:
        ocf,fcf,payout=(number(e[k]) for k in ('operating_cf','free_cf','annual_cash_dividends'))
        out['checks'].update(operating_cf_positive=ocf>0,fcf_covers_dividend=payout>0 and fcf>=payout)
        out['decision']='research_only'
    from dividend_policy_gate import assess as assess_policy
    out['safety_gate']=assess_policy(e)
    from dividend_entry_plan import assess as assess_entry
    out['entry_plan']=assess_entry(ordinary,e.get('ordinary_yield_observations',[]),asof,ordinary_verified=e.get('special_dividend_excluded') is True,history_verified=e.get('ordinary_yield_history_verified') is True)
    out['missing'].append('formal_rule_and_market_gate_validation')
    return out
