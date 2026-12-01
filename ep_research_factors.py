"""Experimental annual characteristics; not production screening.
Sources: https://www.nber.org/papers/w15940
https://doi.org/10.1016/j.pacfin.2023.102179
"""
import math
def metrics(r):
    def ratio(n,d):
        try:
            a,b=float(r[n]),float(r[d])
            return a/b if math.isfinite(a) and math.isfinite(b) and b>0 else None
        except (KeyError,ValueError,TypeError): return None
    return dict(gross_profit_assets=ratio('gross_profit','assets'),
                operating_income_assets_proxy=ratio('operating_income','assets'),
                book_to_market=ratio('equity','market_cap'),
                ebit_ev=ratio('operating_income','ev'),
                ep_ev=ratio('ep','ev'))
def score(rows):
    # Common complete-case universe, equal percentile weights, research hypothesis only.
    vals=[dict(code=r['code'],**metrics(r)) for r in rows]
    keys=list(metrics({}))
    eligible=[r for r in vals if all(r[k] is not None for k in keys)]
    if len({r['code'] for r in vals})!=len(vals): raise ValueError('duplicate codes')
    n=len(eligible)
    for k in keys:
        ordered=sorted(r[k] for r in eligible)
        from bisect import bisect_left,bisect_right
        for r in eligible:
            r[k+'_rank']=(bisect_left(ordered,r[k])+bisect_right(ordered,r[k]))/(2*n)
    for r in eligible:
        r['value_profitability']=(r['gross_profit_assets_rank']+r['book_to_market_rank'])/2
        r['ep_value_profitability']=(r['gross_profit_assets_rank']+r['book_to_market_rank']+r['ep_ev_rank'])/3
    return dict(attempted=len(vals),eligible=n,rows=eligible,quality='EXPERIMENTAL')
