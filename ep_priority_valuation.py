"""Priority valuation and forecast source packets. No automatic forecast extraction or official grade."""
import argparse,csv,io,json,math,os,re,zipfile,hashlib,unicodedata
from pathlib import Path
from urllib.parse import urlsplit
import requests,pymupdf
from financial_shared_reader import load
from ep_annual_reconciliation import unique
from edinet_history_facts import extract,TAGS
from dividend_cashflow_evidence import assess as cashflow

NET={'jppfs_cor:ProfitLossAttributableToOwnersOfParent','jpigp_cor:ProfitLossAttributableToOwnersOfParentIFRS'}
def net_facts(blob):
    facts=[]
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.startswith('XBRL_TO_CSV/') or not name.lower().endswith('.csv'):continue
            with z.open(name) as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t'):
                    if r.get('要素ID') not in NET or r.get('コンテキストID')!='CurrentYearDuration' or r.get('連結・個別')!='連結' or r.get('ユニットID')!='JPY':continue
                    facts.append(dict(element=r['要素ID'],context='CurrentYearDuration',unit='JPY',value=r.get('値'),source_file=name))
    return facts
def positive(x):
    return isinstance(x,(int,float)) and math.isfinite(x) and x>0
def ratios(mcap,equity,net):
    return dict(annual_per=mcap/net if positive(mcap) and positive(net) else None,
                annual_pbr=mcap/equity if positive(mcap) and positive(equity) else None)
def forecast_text(text):
    lines=[unicodedata.normalize('NFKC',x).strip() for x in text.splitlines()]
    hits=[i for i,x in enumerate(lines) if re.search(r'通期.*業績予想|連結業績予想|業績予想の修正|業績予想に関する',x)]
    selected=sorted({j for i in hits for j in range(max(0,i-2),min(len(lines),i+35))})
    return '\n'.join(lines[j] for j in selected)[:10000]
def forecast(session,row):
    if row.get('verification')!='E2' or not re.fullmatch('[0-9a-f]{64}',row.get('pdf_sha256','')):raise ValueError('unverified_pdf')
    url=row['source_url'].split('rd.php?',1)[-1];u=urlsplit(url)
    if u.scheme!='https' or u.netloc!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path):raise ValueError('unsupported_url')
    resp=session.get(url,timeout=30,allow_redirects=False);resp.raise_for_status()
    raw=resp.content
    if len(raw)>15000000 or hashlib.sha256(raw).hexdigest()!=row['pdf_sha256']:raise ValueError('pdf_hash_mismatch')
    with pymupdf.open(stream=raw,filetype='pdf') as pdf:
        pages=[dict(page=i+1,text=t) for i,page in enumerate(pdf) if i<3 and (t:=forecast_text(page.get_text(sort=True)))]
    return dict(code=row['code'],disclosure_date=row['disclosure_date'],source_url=url,pdf_sha256=row['pdf_sha256'],pages=pages,
                forecast_op=None,forecast_net_income=None,forecast_ep=None,latest_release_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('priority');p.add_argument('financial');p.add_argument('tdnet');p.add_argument('output');a=p.parse_args()
    src=json.loads(Path(a.priority).read_text())
    if src['quality']!='EP_PRIORITY_EVIDENCE_ONLY' or src['errors']:raise ValueError('invalid priority')
    refs=load(a.financial,src['asof'])
    targets=[r for r in src['rows'] if r['history_complete_candidate'] and r['increasing_positive_ep'] is True and r['operating_cf_all_positive'] is True]
    with open(a.tdnet,encoding='utf-8-sig',newline='') as f:td=list(csv.DictReader(f))
    session=requests.Session();key=os.environ['EDINET_API_KEY'];out=[]
    for t in targets:
        code=t['code'];r=dict(code=code,asof=src['asof'],official_grade=None,official_pass=None)
        latest=t['history'][-1];doc=latest['report']['docID'];ref=refs[code]
        try:
            if ref.get('financial_date')!=latest['report']['periodEnd'] or ref.get('price_date')!=src['asof']:raise ValueError('period_mismatch')
            resp=session.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+doc,params={'type':5,'Subscription-Key':key},timeout=60);resp.raise_for_status()
            blob=resp.content;digest=hashlib.sha256(blob).hexdigest()
            if digest!=latest['sha256']:raise ValueError('annual_archive_hash_mismatch')
            nf=net_facts(blob);net,status=unique(nf,NET,'CurrentYearDuration');facts=extract(blob)
            cf=cashflow(facts)
            eq=latest['current']['equity'];mcap=ref['market_cap']
            r.update(annual_doc=doc,annual_sha256=digest,annual_net_income=net,net_income_status=status,net_income_facts=nf,
                annual_equity=eq,market_cap=mcap,**ratios(mcap,eq,net),cashflow=cf,
                annual_ep_ev=t['ep_ev'],annual_ep_growth=latest['ep_candidate']/t['history'][-2]['ep_candidate']-1,
                annual_roic=.7*latest['operating_income']/latest['average_capital_candidate'])
        except Exception as e:r['annual_error']=str(e)[:150] if isinstance(e,ValueError) else type(e).__name__
        matches=[x for x in td if x['code']==code and x['disclosure_date']<=src['asof']]
        if matches:
            latest_date=max(x['disclosure_date'] for x in matches);same=[x for x in matches if x['disclosure_date']==latest_date]
            if len(same)==1:
                try:r['forecast_evidence']=forecast(session,same[0])
                except Exception as e:r['forecast_error']=str(e)[:150] if isinstance(e,ValueError) else type(e).__name__
            else:r['forecast_error']='ambiguous_latest_document'
        else:r['forecast_error']='no_tdnet_match'
        out.append(r)
    result=dict(asof=src['asof'],quality='EP_VALUATION_EVIDENCE_ONLY',selected=len(out),
        annual_per_usable=sum(r.get('annual_per') is not None for r in out),annual_pbr_usable=sum(r.get('annual_pbr') is not None for r in out),
        fcf_candidate_usable=sum(r.get('cashflow',{}).get('fcf_research') is not None for r in out),
        forecast_text_usable=sum(bool(r.get('forecast_evidence',{}).get('pages')) for r in out),official_pass_count=None,rows=out,
        limitations=['historical annual PER not forecast PER','FCF component coverage not certified','forecast table text only; latest revisions and numeric parsing not verified','annual debt completeness and formal grade unconfirmed'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('EP valuation evidence',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    for r in out:
        print('EP valuation row',json.dumps({k:r.get(k) for k in ('code','annual_per','annual_pbr','annual_ep_growth','annual_roic','annual_error','forecast_error')}|{'fcf_candidate':r.get('cashflow',{}).get('fcf_research'),'forecast_pages':len(r.get('forecast_evidence',{}).get('pages',[]))},ensure_ascii=False))
if __name__=='__main__':main()
