"""Registered Hunter safety gate; no final pass until full rule and evidence review."""
from dividend_forecast_gate import number

def assess(evidence):
    e=evidence or {}
    checks={}
    missing=[]
    def flag(key):
        v=e.get(key)
        if type(v) is not bool or e.get('policy_verified') is not True:
            missing.append(key)
        else: checks[key]=v
    for k in ('ordinary_dividend_maintained','no_oneoff_dividend_dependency','no_debt_surge','earnings_support_dividend','no_structural_earnings_decline','no_borrowing_or_asset_sale_dependency','no_policy_withdrawal'):
        flag(k)
    ratio=number(e.get('earnings_payout_ratio'))
    if e.get('payout_ratio_verified') is not True or ratio is None or ratio<0:
        missing.append('verified_earnings_payout_ratio')
    else:
        checks['payout_ratio_at_most_60pct']=ratio<=.60
    if e.get('cashflow_verified') is not True:
        missing.append('verified_cashflow_coverage')
    else:
        paid=number(e.get('annual_cash_dividends'))
        ocf=number(e.get('operating_cf'))
        fcf=number(e.get('free_cf'))
        if paid is None or paid<=0 or (ocf is None and fcf is None):
            missing.append('cashflow_coverage')
        elif any(v is not None and v>=paid for v in (ocf,fcf)):
            checks['cashflow_coverage']=True
        elif ocf is not None and fcf is not None:
            checks['cashflow_coverage']=False
        else:
            missing.append('cashflow_coverage')
    failed=[k for k,v in checks.items() if v is False]
    return dict(checks=checks,missing=missing,failed=failed,
        decision='blocked_or_exception_review' if failed else 'insufficient_evidence' if missing else 'safety_gate_research_pass',
        official_pass=None)
