"""Normalize reported DPS facts, preserving fiscal offsets and uncertainty."""
from decimal import Decimal,InvalidOperation
import re,math
TAGS={'jpcrp_cor:DividendPaidPerShareSummaryOfBusinessResults':'annual',
      'jpcrp_cor:InterimDividendPaidPerShareSummaryOfBusinessResults':'interim'}
def assess(facts):
    values={}
    for r in facts:
        kind=TAGS.get(r.get('element'))
        if kind is None or r.get('unit')!='JPYPerShares':continue
        m=re.fullmatch(r'(CurrentYear|Prior[1-4]Year)Duration_NonConsolidatedMember',r.get('context',''))
        if not m:continue
        offset=0 if m[1]=='CurrentYear' else int(m[1][5])
        key=(offset,kind)
        try:
            value=Decimal(str(r.get('value')).replace(',',''))
            if not value.is_finite() or value<0 or not math.isfinite(float(value)):raise ValueError()
        except (InvalidOperation,ValueError,TypeError,OverflowError):
            value=None
        values.setdefault(key,set()).add(value)
    out=[]
    for offset in range(4,-1,-1):
        row=dict(fiscal_year_offset=offset,quality='REPORTED_TOTAL_DPS_CANDIDATE',ordinary_verified=False,share_basis_verified=False)
        for kind in ('annual','interim'):
            v=values.get((offset,kind),set())
            good=len(v)==1 and None not in v
            row[kind+'_dps']=float(next(iter(v))) if good else None
            row[kind+'_status']='unique' if good else 'missing' if not v else 'unresolved'
        if row['annual_dps'] is not None and row['interim_dps'] is not None and row['interim_dps']>row['annual_dps']:
            row['consistency']='interim_exceeds_annual'
        else:row['consistency']='not_verified'
        out.append(row)
    return out
