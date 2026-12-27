"""Extract total DPS candidates only; never infer ordinary DPS."""
import re
from decimal import Decimal

DPS = r'\d[\d,]*\.\d{2}'
DASH = r'[-―－—]'
TAIL = r'(?:[△▲-]?\d[\d,]*(?:\.\d+)?|[-―－—])'

def wide_total(tokens, forecast):
    # Explicit annual-report layout: five DPS columns, then total payout
    # (million yen), payout ratio and DOE. Forecast omits payout and DOE.
    if len(tokens) != (6 if forecast else 8): return None
    dps, extra = tokens[:5], tokens[5:]
    if any(not re.fullmatch(f'(?:{DPS}|{DASH})', t) for t in dps): return None
    if not re.fullmatch(DPS, dps[-1]) or any(not re.fullmatch(TAIL, t) for t in extra): return None
    value = Decimal(dps[-1].replace(',', ''))
    parts = sum((Decimal(t.replace(',', '')) for t in dps[:4] if re.fullmatch(DPS, t)), Decimal(0))
    # Reject shifted/ambiguous columns and inconsistent totals; no inference.
    if abs(parts-value) > Decimal('0.01'): return None
    return float(value)

def parse(text):
    out=dict(quality='CANDIDATE_ONLY',verified=False,forecast_total_dps=None,prior_total_dps=None)
    m=re.search(r'配当の状況(.*?)(?:\n\s*3[.．]|\Z)',text,re.S)
    if not m:return out
    s=m.group(1)
    if not all(k in s for k in ('年間配当金','合計','期末')):return out
    s=re.sub(r'\(予\s*\n\s*([^\n]+)\n\s*想\)',r'(予想) \1',s)
    header=re.split(r'\d{4}年\d{1,2}月期',s,maxsplit=1)[0]
    extras=('配当金総額','配当性向','純資産配当率')
    wide=all(k in header for k in extras) and header.index(extras[0])<header.index(extras[1])<header.index(extras[2])
    if wide:
        if not re.search(r'第1四半期末\s+第2四半期末\s+第3四半期末\s+期末\s+合計',header): return out
    rows=[]
    for line in s.splitlines():
        r=re.match(r'\s*(\d{4})年(\d{1,2})月期\s*(\(予想\))?\s+(.+)$',line)
        if not r:continue
        year,month,forecast,body=r.groups()
        tokens=body.split()
        if wide:
            value=wide_total(tokens,bool(forecast))
            if value is not None: rows.append((int(year),int(month),bool(forecast),value))
            continue
        # Reject unknown tables with additional payout/DOE columns rather than guess.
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
