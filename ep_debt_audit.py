"""Audit EDINET debt candidates against same-period reference debt; never impute missing debt."""
import argparse,json
from pathlib import Path
import pandas as pd

def audit(df):
    required=['code','financial_date','interest_debt','edinet_debt_candidate','edinet_debt_date']
    if not set(required)<=set(df): raise ValueError('missing audit columns')
    d=df.copy()
    for k in ['interest_debt','edinet_debt_candidate']:
        d[k]=pd.to_numeric(d[k],errors='coerce')
    same=d.financial_date.notna() & d.financial_date.eq(d.edinet_debt_date)
    valid=same & d.interest_debt.ge(0) & d.edinet_debt_candidate.ge(0)
    a=d.loc[valid,required].copy()
    a['absolute_error']=(a.interest_debt-a.edinet_debt_candidate).abs()
    a['relative_error']=a.absolute_error/a.interest_debt.clip(lower=1)
    a['within_1pct']=a.relative_error.le(.01)
    a['within_5pct']=a.relative_error.le(.05)
    n=len(a)
    return a,dict(rows=len(d),comparable=n,within_1pct=int(a.within_1pct.sum()),within_5pct=int(a.within_5pct.sum()),median_relative_error=float(a.relative_error.median()) if n else None,missing_reference_with_candidate=int((d.interest_debt.isna() & d.edinet_debt_candidate.notna()).sum()),adopted=0,notes='Agreement is diagnostic, not proof of complete debt coverage.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--output',default='debt_audit');a=p.parse_args()
    rows,summary=audit(pd.read_csv(a.input,dtype={'code':str}))
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    rows.to_csv(out/'comparison.csv',index=False)
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
