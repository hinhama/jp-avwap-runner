"""Vendor consensus acquisition, with explicit scale and unverified revision history."""
import math
from datetime import datetime,timezone
from analyst_hunter_diagnostics import assess,number

def normalize(info,close):
    # Yahoo recommendationMean: 1 strong buy, 5 sell.
    raw=number(info.get('recommendationMean'))
    rating=6-raw if raw is not None and 1<=raw<=5 else None
    currency=info.get('currency')
    target=number(info.get('targetMeanPrice')) if currency=='JPY' else None
    current=number(info.get('currentPrice'))
    aligned=bool(current and close and close>0 and abs(current/close-1)<=.005 and currency=='JPY')
    return dict(analyst_count=number(info.get('numberOfAnalystOpinions')),
        consensus_5_bullish=rating,close=close,target_mean=target if aligned else None,
        quote_aligned=aligned,currency=currency,vendor_quote=current,
        freshness_verified=False,split_basis_verified=False,corporate_actions_checked=False,
        source='Yahoo Finance consensus; date of underlying estimates unverified')

def collect(ticker,close):
    info=ticker.get_info()
    data=normalize(info,close)
    return dict(observed_at=datetime.now(timezone.utc).isoformat(),inputs=data,assessment=assess(data))
