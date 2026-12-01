"""Experimental TTM EP, using discrete quarterly flows, not cumulative YTD.
No historical point-in-time claims; publication dates are not supplied by Yahoo.
"""
import math
import pandas as pd

def calculate_ttm(inc,bs,cf,wacc=.06,tax=.30):
    from ep_market_v8 import val,debt,equity
    dates=sorted(set(inc.columns)&set(bs.columns),reverse=True)
    if len(dates)<5: raise ValueError('need five aligned quarterly balance sheets')
    dates=dates[:5]
    if any(not 70 <= (a-b).days <= 110 for a,b in zip(dates,dates[1:])):
        raise ValueError('nonconsecutive quarters')
    def capital(d):
        return equity(bs,d)+debt(bs,d)-val(bs,['Cash And Cash Equivalents'],d)
    caps=[capital(d) for d in dates]
    if any(not math.isfinite(c) or c<=0 for c in caps): raise ValueError('invalid capital')
    avg=sum((a+b)/2 for a,b in zip(caps,caps[1:]))/4
    op=sum(val(inc,['Operating Income'],d) for d in dates[:4])
    nopat=op*(1-tax)
    try: ocf=sum(val(cf,['Operating Cash Flow','Cash Flow From Continuing Operating Activities'],d) for d in dates[:4])
    except ValueError: ocf=None
    return dict(ttm_financial_date=str(dates[0].date()),ttm_operating_income=op,ttm_nopat=nopat,ttm_capital=avg,ttm_ep=nopat-wacc*avg,ttm_spread=nopat/avg-wacc,ttm_ep_wacc8=nopat-.08*avg,ttm_operating_cf=ocf,ttm_status='experimental',ttm_basis='Yahoo discrete quarterly; publication dates unverified; fixed tax/WACC')

def inspect_ttm(code,asof):
    import yfinance as yf
    t=yf.Ticker(code+'.T')
    frames=[t.quarterly_income_stmt,t.quarterly_balance_sheet,t.quarterly_cashflow]
    frames=[f.loc[:,pd.to_datetime(f.columns)<=pd.Timestamp(asof)] for f in frames]
    return calculate_ttm(*frames)
