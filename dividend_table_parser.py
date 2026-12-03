"""Extract total DPS candidates only; never infer ordinary DPS."""
import re
from decimal import Decimal
def parse(text):
    out=dict(quality='CANDIDATE_ONLY',verified=False,forecast_total_dps=None,prior_total_dps=None)
    m=re.search(r'配当の状況(.*?)(?:\n\s*3[.．]|\Z)',text,re.S)
    if not m:return out
    s=m.group(1)
    if not all(k in s for k in ('年間配当金','合計','期末')):return out
    s=re.sub(r'\(予\s*\n\s*([^\n]+)\n\s*想\)',r'(予想) \1',s)
    rows=[]
    for line in s.splitlines():
        r=re.match(r'\s*(\d{4})年(\d{1,2})月期\s*(\(予想\))?\s+(.+)$',line)
        if not r:continue
        year,month,forecast,body=r.groups()
        tokens=body.split()
        # Reject tables with additional payout/DOE columns rather than guess.
        if not tokens or len(tokens)>5 or any(not re.fullmatch(r'\d[\d,]*\.\d{2}|[-―－—]',t) for t in tokens):continue
        if not re.fullmatch(r'\d[\d,]*\.\d{2}',tokens[-1]):continue
        if not forecast and len(tokens)!=5:continue
        rows.append((int(year),int(month),bool(forecast),float(Decimal(tokens[-1].replace(',','')))))
    forecasts=[r for r in rows if r[2]]
    if len(forecasts)!=1:return out
    y,m,_,v=forecasts[0]
    prior=[r for r in rows if r[:3]==(y-1,m,False)]
    if len(prior)!=1:return out
    out.update(forecast_total_dps=v,prior_total_dps=prior[0][3],fiscal_year=y,fiscal_month=m)
    return out
