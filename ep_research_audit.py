"""Research diagnostics only; no production gate changes."""
import argparse,json
from pathlib import Path
import pandas as pd
from ep_research_factors import metrics,score
def main():
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--output',required=True);a=p.parse_args()
    df=pd.read_csv(a.input,dtype={'code':str})
    if df.code.duplicated().any():raise ValueError('duplicate codes')
    eligible=df[df.status.eq('ok')].copy()
    records=eligible.to_dict('records')
    keys=list(metrics({}))
    raw=pd.DataFrame([dict(code=r['code'],**metrics(r)) for r in records],columns=['code']+keys)
    result=score(records)
    ranked=pd.DataFrame(result['rows'])
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    ranked.to_csv(out/'rankings.csv',index=False)
    corr=raw[keys].dropna().corr(method='spearman')
    corr.to_csv(out/'spearman.csv')
    dates=sorted(df.price_date.dropna().astype(str).unique().tolist())
    summary=dict(quality='EXPERIMENTAL' if len(ranked) and len(dates)==1 else 'UNAVAILABLE',price_dates=dates,universe=len(df),clean_ep=len(records),complete_cases=len(ranked),coverage={k:int(raw[k].notna().sum()) for k in keys},basis='clean annual EP subset; not historical point-in-time; correlations are cross-sectional, not predictive')
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__':main()
