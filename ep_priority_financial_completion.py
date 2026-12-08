"""Prior-year TTM and forecast evidence. Missing inputs never produce formal EP grades."""
import argparse,json,os,math,re,hashlib,unicodedata
from datetime import datetime
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit
import requests,pymupdf
from ep_priority_ttm import metadata,retrieve
from ep_priority_history import calculate as annual_calculate
from ep_value_priority_history import get_blob
from edinet_history_facts import extract
from ep_prior_interim_capital import attach
from ep_ttm_operating_bridge import bridge
from ep_ttm_capital_bridge import calculate
from ep_annual_reconciliation import compare

def forecast_row(line):
    # Standard Japanese-GAAP full-year consolidated row:
    # sales, yoy, operating profit, yoy, ordinary profit, yoy, parent net profit, yoy, EPS.
    s=unicodedata.normalize('NFKC',line).replace('△','-').replace('▲','-')
    pat=r'[+-]?[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?'
    m=re.fullmatch(r'\s*通\s*期\s+('+pat+r')\s+('+pat+r'|[-―—])\s+('+pat+r')\s+('+pat+r'|[-―—])\s+('+pat+r')\s+('+pat+r'|[-―—])\s+('+pat+r')\s+('+pat+r'|[-―—])\s+('+pat+r')\s*',s)
    if not m:return None
    def num(v):return float(v.replace(',',''))
    amounts=[num(m.group(i)) for i in (1,3,5,7)]
    if any(not math.isfinite(v) or v!=int(v) for v in amounts):return None
    return dict(sales=amounts[0]*1e6,operating_profit=amounts[1]*1e6,ordinary_profit=amounts[2]*1e6,net_income=amounts[3]*1e6,eps=num(m.group(9)),source_row=s)

def forecast_candidates(page):
    """Find forecast table region before searching rows; never select actual-result rows."""
    text=unicodedata.normalize('NFKC',page.get_text(sort=True))
    import pymupdf
    headers=page.search_for('連結業績予想')
    if not headers: headers=page.search_for('連結業績予想（')
    hits=[]
    for head in headers:
        # Forecast table on the first page; limit the vertical window to its immediate vicinity.
        clip=pymupdf.Rect(0,head.y0,min(page.rect.width,page.rect.x1),min(page.rect.y1,head.y1+115))
        local=unicodedata.normalize('NFKC',page.get_text(sort=True,clip=clip))
        compact=re.sub(r'\s+','',local)
        if not all(k in compact for k in ('営業利益','経常利益','百万円','親会社株主に帰属する当期純利益')):continue
        # Some PDFs place each number on its own line. Use physical coordinates and a narrow row band.
        words=page.get_text('words',clip=clip)
        for w in words:
            if unicodedata.normalize('NFKC',w[4]).strip().replace(' ','')!='通期':continue
            mid=(w[1]+w[3])/2
            for tol in (2,3,4,5,6):
                same=sorted([x for x in words if abs((x[1]+x[3])/2-mid)<=tol],key=lambda x:x[0])
                line=' '.join(x[4] for x in same)
                r=forecast_row(line)
                if r:hits.append(r)
        # The source order may already be a complete row even when geometry is inconsistent.
        for line in local.splitlines():
            r=forecast_row(line)
            if r:hits.append(r)
        # Table detector: restrict to forecast region and the exact nine numeric columns.
        try:
            for table in page.find_tables(clip=clip).tables:
                for cells in table.extract():
                    if cells and re.sub(r'\s+','',unicodedata.normalize('NFKC',str(cells[0] or '')))=='通期':
                        r=forecast_row(' '.join(str(x or '').replace('\n',' ') for x in cells))
                        if r:hits.append(r)
        except Exception:pass
    # Different extraction routes must agree on all numeric columns.
    unique={tuple(r[k] for k in ('sales','operating_profit','ordinary_profit','net_income','eps')):r for r in hits}
    return list(unique.values())

def parse_forecast(page):
    candidates=forecast_candidates(page)
    if len(candidates)==1:return candidates[0]
    if len(candidates)>1:return None
    # Geometry-based rows avoid mixing values from adjacent rows; require a recognizable table.
    text=unicodedata.normalize('NFKC',page.get_text(sort=True))
    if not all(k in re.sub(r'\s+','',text) for k in ('連結業績予想','営業利益','経常利益','百万円','親会社株主に帰属する当期純利益')):return None
    words=page.get_text('words');hits=[]
    for w in words:
        if unicodedata.normalize('NFKC',w[4]).strip()!='通期':continue
        mid=(w[1]+w[3])/2
        same=sorted([x for x in words if abs((x[1]+x[3])/2-mid)<=3],key=lambda x:x[0])
        r=forecast_row(' '.join(x[4] for x in same))
        if r:hits.append(r)
    return hits[0] if len(hits)==1 else None

def forecast(s,e,cutoff):
    u=urlsplit(e['source_url'])
    if u.scheme!='https' or u.netloc!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path):raise ValueError('invalid_pdf_url')
    if e['disclosure_date']>cutoff.date().isoformat():raise ValueError('future_pdf')
    res=s.get(e['source_url'],timeout=30,allow_redirects=False);res.raise_for_status()
    raw=res.content
    if hashlib.sha256(raw).hexdigest()!=e['pdf_sha256']:raise ValueError('forecast_hash_mismatch')
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
        p=doc[0];txt=unicodedata.normalize('NFKC',p.get_text(sort=True))
        target=f'{cutoff.year+1}年3月期'
        if target not in re.sub(r'\s+','',txt):raise ValueError('forecast_period_unconfirmed')
        row=parse_forecast(p)
        # Preserve a compact diagnostic snippet, not a guessed numeric value.
        evidence=e.get('pages',[])[:1]
        if row is None:
            for head in p.search_for('連結業績予想'):
                clip=pymupdf.Rect(0,head.y0,p.rect.x1,min(p.rect.y1,head.y1+100))
                print('Forecast parser evidence',e.get('code'),json.dumps(p.get_text(sort=True,clip=clip)[:1000],ensure_ascii=False),flush=True)
    return dict(row=row,source_url=e['source_url'],pdf_sha256=e['pdf_sha256'],disclosure_date=e['disclosure_date'],forecast_period=f'{cutoff.year+1}-03-31',latest_revision_verified=False,source_excerpt=evidence)

def prior_ttm(s,key,t,interim,older,cutoff):
    annual=t['history'][-2];r=annual['report']
    blob=get_blob(s,key,r['docID']);digest=hashlib.sha256(blob).hexdigest()
    if digest!=annual['sha256']:raise ValueError('prior_annual_hash_mismatch')
    facts=extract(blob);src=dict(report=r,sha256=digest,facts=facts)
    # Match the historical annual record exactly, not today's financial snapshot.
    a=dict(code=t['code'],doc_id=r['docID'],period=r['periodEnd'],new_sha256=digest,same_archive_hash=True,current=annual['current'])
    h=retrieve(s,key,interim);b=bridge(src,h,cutoff)
    h=attach(h,retrieve(s,key,older))
    return calculate(b,a,h)

def assess_growth(current,prior):
    if not isinstance(current,(int,float)) or not isinstance(prior,(int,float)) or not math.isfinite(current) or not math.isfinite(prior) or prior<=0:return None
    return current/prior-1

def main():
    p=argparse.ArgumentParser();p.add_argument('history');p.add_argument('ttm');p.add_argument('valuation');p.add_argument('output');a=p.parse_args()
    hist,ttm,val=[json.loads(Path(x).read_text()) for x in (a.history,a.ttm,a.valuation)]
    if hist['quality']!='EP_PRIORITY_EVIDENCE_ONLY' or hist['errors'] or ttm['quality']!='EP_PRIORITY_TTM_EVIDENCE_ONLY' or val['quality']!='EP_VALUATION_EVIDENCE_ONLY' or len({x['asof'] for x in (hist,ttm,val)})!=1:raise ValueError('invalid or misaligned sources')
    cutoff=datetime.fromisoformat(hist['asof']+'T23:59:59')
    histories={r['code']:r for r in hist['rows']};values={r['code']:r for r in val['rows']}
    codes={r['code'] for r in ttm['rows']};s=requests.Session();key=os.environ['EDINET_API_KEY']
    current_prior,cm=metadata(s,key,codes,cutoff.year-1,cutoff)
    older,om=metadata(s,key,codes,cutoff.year-2,cutoff)
    out=[]
    for t in ttm['rows']:
        code=t['code'];h=histories[code];v=values[code];latest=t.get('ttm_capital_bridge');r=dict(code=code,asof=hist['asof'],official_pass=None,official_grade=None)
        if latest:
            try:
                prior=prior_ttm(s,key,h,current_prior[code],older[code],cutoff)
                r.update(prior_ttm=prior,ttm_ep_yoy_candidate=assess_growth(latest['ttm_ep_candidate'],prior['ttm_ep_candidate']))
            except (ValueError,KeyError,TypeError,requests.RequestException) as e:r['prior_error']=str(e)[:100] if not isinstance(e,requests.RequestException) else type(e).__name__
        else:r['prior_error']='current_ttm_missing'
        try:
            fc=forecast(s,v['forecast_evidence'],cutoff);r['forecast_evidence']=fc
            f=fc['row']
            if f is not None:
                # Forecast capital is unknown: freeze the latest observed capital, explicitly a sensitivity.
                cap=latest['capital_snapshots']['CurrentInterim']['capital_candidate'] if latest else None
                if cap is not None and cap>0:
                    r['forecast_ep_constant_capital_candidate']=.7*f['operating_profit']-.06*cap
                    r['forecast_ep_wacc8_constant_capital_candidate']=.7*f['operating_profit']-.08*cap
                    r['forecast_ep_vs_annual_candidate']=assess_growth(r['forecast_ep_constant_capital_candidate'],h['history'][-1]['ep_candidate'])
                if f['net_income']>0:r['forecast_per_candidate']=v['market_cap']/f['net_income']
            else:r['forecast_error']='forecast_table_not_uniquely_parsed'
        except (ValueError,KeyError,TypeError,requests.RequestException) as e:r['forecast_error']=str(e)[:100] if not isinstance(e,requests.RequestException) else type(e).__name__
        r['annual_debt_complete_verified']=False
        r['ttm_debt_complete_verified']=False
        r['annual_debt_buckets']=h['history'][-1]['current']['debt_buckets']
        r['current_ttm_debt_buckets']=latest['capital_snapshots']['CurrentInterim']['debt_buckets'] if latest else None
        out.append(r)
        print('EP financial row',json.dumps({k:v for k,v in r.items() if k not in ('prior_ttm','forecast_evidence')}|{'forecast_row':r.get('forecast_evidence',{}).get('row'),'prior_ep':r.get('prior_ttm',{}).get('ttm_ep_candidate')},ensure_ascii=False),flush=True)
    result=dict(asof=hist['asof'],quality='EP_FINANCIAL_COMPLETION_RESEARCH_ONLY',selected=len(out),ttm_yoy_usable=sum(r.get('ttm_ep_yoy_candidate') is not None for r in out),
        forecast_rows_usable=sum(r.get('forecast_evidence',{}).get('row') is not None for r in out),
        forecast_ep_usable=sum(r.get('forecast_ep_constant_capital_candidate') is not None for r in out),
        debt_complete_verified_count=0,official_pass_count=None,rows=out,
        limitations=['three observed half-year capital snapshots','fixed 30% tax, 6%/8% WACC','forecast capital fixed at latest observed balance','forecast revision completeness not independently verified','debt completeness not certified'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP financial completion',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
if __name__=='__main__':main()
