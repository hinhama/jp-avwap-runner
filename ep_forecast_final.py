"""Strict full-year forecast row extraction from hash-matched first-page PDF."""
import argparse,hashlib,json,math,re,unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
import requests,pymupdf
from ep_priority_financial_completion import forecast_row,assess_growth

def parse_region(text,year):
    text=unicodedata.normalize('NFKC',text)
    # Match the fiscal-year section heading, not a mere reference to a revision notice.
    head=re.search(r'(?:^|\n)\s*(?:[0-9]+[.．]\s*)?'+str(year)+r'年\s*3月期の連結業績予想',text)
    if not head:return None
    region=text[head.start():]
    hits=[]
    for match in re.finditer(r'(?m)^\s*通\s*期[ \t]+[^\n]+',region):
        header=re.sub(r'\s+','',region[:match.start()])
        # PDF text has multiple header columns interleaved: the upper and lower
        # halves of the parent-net-income label need not be adjacent.
        if not all(x in header for x in ('売上高','営業利益','経常利益','親会社株主に帰属','する当期純利益','百万円','対前期増減率')):continue
        if header.count('百万円')<4:continue
        row=forecast_row(match.group())
        if row:hits.append(row)
    keys=('sales','operating_profit','ordinary_profit','net_income','eps')
    unique={tuple(r[k] for k in keys):r for r in hits}
    return next(iter(unique.values())) if len(unique)==1 else None

def extract(s,e,asof):
    u=urlsplit(e['source_url'])
    if u.scheme!='https' or u.netloc!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path):raise ValueError('invalid_url')
    if e['disclosure_date']>asof:raise ValueError('future_source')
    res=s.get(e['source_url'],timeout=30,allow_redirects=False);res.raise_for_status();raw=res.content
    if hashlib.sha256(raw).hexdigest()!=e['pdf_sha256']:raise ValueError('hash_mismatch')
    year=int(asof[:4])+1
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
        page=doc[0];hits=[]
        for head in page.search_for('連結業績予想'):
            clip=pymupdf.Rect(0,head.y0,page.rect.x1,min(page.rect.y1,head.y1+115))
            row=parse_region(page.get_text(sort=True,clip=clip),year)
            if row:hits.append(row)
        row=parse_region(page.get_text(sort=True),year)
        if row:hits.append(row)
        unique={tuple(r[k] for k in ('sales','operating_profit','ordinary_profit','net_income','eps')):r for r in hits}
    if len(unique)!=1:raise ValueError('forecast_not_unique')
    return dict(row=next(iter(unique.values())),source_url=e['source_url'],pdf_sha256=e['pdf_sha256'],disclosure_date=e['disclosure_date'],forecast_period=f'{year}-03-31',latest_revision_verified=False)

def main():
    p=argparse.ArgumentParser()
    for k in ('history','ttm','valuation','financial','output'):p.add_argument(k)
    a=p.parse_args();h,t,v,f=[json.loads(Path(getattr(a,k)).read_text()) for k in ('history','ttm','valuation','financial')]
    if len({x['asof'] for x in (h,t,v,f)})!=1:raise ValueError('source date mismatch')
    ix={x['code']:x for x in h['rows']};tx={x['code']:x for x in t['rows']};vx={x['code']:x for x in v['rows']}
    if set(tx)!=set(vx) or set(tx)!={x['code'] for x in f['rows']}:raise ValueError('coverage mismatch')
    s=requests.Session()
    for r in f['rows']:
        code=r['code'];r.pop('forecast_error',None)
        try:
            e=extract(s,vx[code]['forecast_evidence'],f['asof']);r['forecast_evidence']=e
            fc=e['row'];latest=tx[code].get('ttm_capital_bridge')
            cap=latest['capital_snapshots']['CurrentInterim']['capital_candidate'] if latest else None
            if isinstance(cap,(int,float)) and math.isfinite(cap) and cap>0:
                ep=.7*fc['operating_profit']-.06*cap
                r.update(forecast_ep_constant_capital_candidate=ep,forecast_ep_wacc8_constant_capital_candidate=.7*fc['operating_profit']-.08*cap,forecast_ep_vs_annual_candidate=assess_growth(ep,ix[code]['history'][-1]['ep_candidate']))
            if fc['net_income']>0:r['forecast_per_candidate']=vx[code]['market_cap']/fc['net_income']
        except (ValueError,KeyError,TypeError,requests.RequestException) as e:r['forecast_error']=str(e)[:120] if not isinstance(e,requests.RequestException) else type(e).__name__
        print('EP forecast final row',json.dumps(dict(code=code,forecast_row=r.get('forecast_evidence',{}).get('row'),forecast_ep=r.get('forecast_ep_constant_capital_candidate'),forecast_per=r.get('forecast_per_candidate'),error=r.get('forecast_error')),ensure_ascii=False),flush=True)
    f['forecast_rows_usable']=sum(r.get('forecast_evidence',{}).get('row') is not None for r in f['rows'])
    f['forecast_ep_usable']=sum(r.get('forecast_ep_constant_capital_candidate') is not None for r in f['rows'])
    Path(a.output).write_text(json.dumps(f,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP forecast final',json.dumps(dict(rows=f['forecast_rows_usable'],ep=f['forecast_ep_usable'],selected=len(f['rows']))))
if __name__=='__main__':main()
