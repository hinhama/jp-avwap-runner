"""Compact, full-universe annual financial research input from validated EP merge."""
import argparse,json,hashlib,math
from pathlib import Path
import pandas as pd

FIELDS=['code','status','financial_date','price_date','sector','nopat','capital','interest_debt','cash','ep','ep_previous','ep_two_years_ago','ep_growth','ev','ep_ev','spread','ep_wacc8','cf_complete','shares_source','turnover20','close','equity','operating_income','gross_profit','assets','market_cap']
def build(source,summary,out):
    s=json.loads(Path(summary).read_text())
    a=pd.read_csv(source,dtype={'code':str})
    if s['issues'] or s['shards']!=20 or len(s['asof'])!=1 or len(a)!=s['attempted'] or a.code.duplicated().any():
        raise ValueError('incomplete EP merge')
    if not set(FIELDS)<=set(a.columns): raise ValueError('financial schema mismatch')
    # EP includes preferred shares and other five-character instruments outside the common screening universe.
    excluded=a.loc[~a.code.str.fullmatch(r'[0-9A-Z]{4}',na=False),'code'].tolist()
    source_universe=len(a)
    a=a.loc[a.code.str.fullmatch(r'[0-9A-Z]{4}',na=False)].copy()
    if a.empty: raise ValueError('no eligible four-character codes')
    dest=Path(out);dest.mkdir(parents=True,exist_ok=True)
    parts=[]
    for key,b in a[FIELDS].sort_values('code').groupby(a.code.str[:2]):
        name=f'part-{key}.csv'
        raw=b.to_csv(index=False).encode('utf-8')
        (dest/name).write_bytes(raw)
        parts.append(dict(path=name,count=len(b),sha256=hashlib.sha256(raw).hexdigest()))
    report=dict(schema_version=2,asof=s['asof'][0],quality='ANNUAL_PROXY_ONLY',universe=len(a),source_universe=source_universe,excluded_codes=excluded,parts=parts,
        statuses=a.status.value_counts().to_dict(),official_pass_count=None)
    (dest/'index.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('summary');p.add_argument('output')
    a=p.parse_args();print(json.dumps(build(a.source,a.summary,a.output),ensure_ascii=False))
if __name__=='__main__': main()
