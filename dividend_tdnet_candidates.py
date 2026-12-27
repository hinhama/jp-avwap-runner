"""Collect dividend table text from verified TDnet PDFs; candidates only."""
import argparse,csv,json,re,hashlib,unicodedata
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen,Request
from concurrent.futures import ThreadPoolExecutor
import pymupdf
from dividend_table_parser import parse
from dividend_policy_candidates import extract as extract_policy
from dividend_component_candidates import extract as extract_components

def snippets(text):
    lines=[unicodedata.normalize('NFKC',x).strip() for x in text.splitlines()]
    hits=[i for i,x in enumerate(lines) if re.search(r'配当の状況|年間配当金|配当予想|配当金の内訳|特別配当|記念配当|普通配当',x)]
    selected=sorted({j for i in hits for j in range(max(0,i-3),min(len(lines),i+32))})
    return '\n'.join(lines[j] for j in selected)[:12000]

def collect(r):
    out={k:r[k] for k in ('code','disclosure_date','source_url','pdf_sha256')}
    out.update(verified=False,quality='CANDIDATE_ONLY')
    try:
        url=r['source_url'].split('rd.php?',1)[-1]
        u=urlsplit(url)
        if u.scheme!='https' or u.netloc!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path): raise ValueError('unsupported URL')
        with urlopen(Request(url,headers={'User-Agent':'Dividend research'}),timeout=20) as f:
            if urlsplit(f.geturl()).netloc!=u.netloc: raise ValueError('redirect')
            raw=f.read(15000001)
        if len(raw)>15000000 or hashlib.sha256(raw).hexdigest()!=r['pdf_sha256']: raise ValueError('PDF hash mismatch')
        with pymupdf.open(stream=raw,filetype='pdf') as doc:
            out['pages']=[]
            out['policy_candidates']=[]
            out['component_candidates']=[]
            for i,p in enumerate(doc):
                text=p.get_text(sort=True)
                if i<3 and (s:=snippets(text)):
                    out['pages'].append(dict(page=i+1,text=s))
                out['policy_candidates'].extend(extract_policy(text,i+1))
                out['component_candidates'].extend({**r,'page':i+1} for r in extract_components(text))
            out['policy_candidates']=out['policy_candidates'][:100]
        out['total_dps_candidates']=[parse(p['text']) for p in out['pages']]
        out['status']='candidate' if out['pages'] else 'no_dividend_text'
    except Exception as e: out.update(status='unavailable',reason=str(e)[:180])
    return out

def extractor_fingerprint():
    root=Path(__file__).resolve().parent
    files=('dividend_tdnet_candidates.py','dividend_table_parser.py','dividend_policy_candidates.py','dividend_component_candidates.py')
    h=hashlib.sha256()
    for name in files:
        h.update(name.encode()); h.update((root/name).read_bytes())
    h.update(str(pymupdf.VersionBind).encode())
    return h.hexdigest()

LEGACY_DIVIDEND_FINGERPRINT = '6989669a838780f08d35fa141ad1da1efed2301e0eef67624e652aea6a464249'

def cache_records(root,fingerprint):
    try:
        root=Path(root)
        idx=json.loads((root/'index.json').read_text())
        rows=json.loads((root/'by_code.json').read_text())
        if idx.get('extractor_fingerprint') not in (fingerprint, LEGACY_DIVIDEND_FINGERPRINT) or idx.get('quality')!='CANDIDATE_ONLY' or idx.get('coverage')!='FULL_ELIGIBLE_ATTEMPT': return {}
        if sum(map(len,rows.values()))!=idx.get('attempted'): return {}
        result={}
        for code,records in rows.items():
            for r in records:
                if r.get('code')!=code or r.get('verified') is not False or r.get('quality')!='CANDIDATE_ONLY' or r.get('status') not in ('candidate','no_dividend_text'): continue
                if not all(isinstance(r.get(k),list) for k in ('total_dps_candidates','policy_candidates','component_candidates')): continue
                key=tuple(r[k] for k in ('code','disclosure_date','source_url','pdf_sha256'))
                if key in result: return {}
                result[key]={**r,'source_extractor_fingerprint':r.get('source_extractor_fingerprint') or idx['extractor_fingerprint']}
        return result
    except (OSError,ValueError,KeyError,TypeError,AttributeError): return {}

def migrate_excerpt_cache(root,cache,fingerprint):
    # Older index omitted text. Replay only excerpts from the same exact document
    # and the same archived extraction fingerprint; never invent missing pages.
    try:
        root=Path(root)
        idx=json.loads((root/'index.json').read_text())
        rows=json.loads((root/'candidates.json').read_text())
        if idx.get('extractor_fingerprint')!=LEGACY_DIVIDEND_FINGERPRINT or idx.get('coverage')!='FULL_ELIGIBLE_ATTEMPT' or len(rows)!=idx.get('attempted'): return {}
        out={}
        for r in rows:
            key=tuple(r[k] for k in ('code','disclosure_date','source_url','pdf_sha256'))
            prior=cache.get(key)
            if not prior or r.get('verified') is not False or r.get('quality')!='CANDIDATE_ONLY' or r.get('status')!='candidate': continue
            pages=r.get('pages') or []
            if not pages or r.get('total_dps_candidates')!=prior.get('total_dps_candidates'): continue
            parsed=[parse(p['text']) for p in pages]
            if len(parsed)!=len(prior['total_dps_candidates']): continue
            # Protect already extracted values against any accidental migration loss.
            if any(p.get('forecast_total_dps') is not None and p!=q for p,q in zip(prior['total_dps_candidates'],parsed)): continue
            out[key]={**prior,'total_dps_candidates':parsed,'source_extractor_fingerprint':fingerprint,'pages':pages}
        return out
    except (OSError,ValueError,KeyError,TypeError,AttributeError): return {}

def select_record(r,cache,replayed,fingerprint):
    key=tuple(r[k] for k in ('code','disclosure_date','source_url','pdf_sha256'))
    if key in replayed: return {**replayed[key],'acquisition':'replayed_exact_excerpt'}
    prior=cache.get(key)
    if prior:
        parsed=any(p.get('forecast_total_dps') is not None for p in prior['total_dps_candidates'])
        if prior['source_extractor_fingerprint']==fingerprint or parsed or prior['status']=='no_dividend_text':
            return {**prior,'acquisition':'reused_exact_hash'}
    fresh=collect(r)
    if fresh['status']=='unavailable' and prior:
        return {**prior,'acquisition':'retained_exact_hash_after_unavailable'}
    return {**fresh,'acquisition':'fresh','source_extractor_fingerprint':fingerprint}

def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=40);p.add_argument('--cache',default='previous_tdnet_index');p.add_argument('--excerpt-cache',default='previous_tdnet_candidates');a=p.parse_args()
    with open('data/tdnet/verification.csv',encoding='utf-8-sig') as f:
        rows=[r for r in csv.DictReader(f) if r['verification']=='E2' and re.fullmatch('[0-9a-f]{64}',r['pdf_sha256'])]
    # Deduplicate exact documents; do not treat an older filing as the latest disclosure.
    rows=sorted({(r['code'],r['disclosure_date'],r['pdf_sha256']):r for r in rows}.values(),key=lambda r:(r['code'],r['disclosure_date'],r['pdf_sha256']))
    eligible=len(rows)
    if a.limit: rows=rows[:a.limit]
    fingerprint=extractor_fingerprint()
    cache=cache_records(a.cache,fingerprint)
    replayed=migrate_excerpt_cache(a.excerpt_cache,cache,fingerprint)
    def collect_or_reuse(r): return select_record(r,cache,replayed,fingerprint)
    with ThreadPoolExecutor(max_workers=3) as pool: result=list(pool.map(collect_or_reuse,rows))
    dest=Path('dividend_tdnet_results');dest.mkdir(exist_ok=True)
    (dest/'candidates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    compact={}
    for r in result:
        compact.setdefault(r['code'],[]).append({k:r.get(k) for k in ('code','disclosure_date','source_url','pdf_sha256','status','quality','verified','total_dps_candidates','policy_candidates','component_candidates','source_extractor_fingerprint')})
    (dest/'by_code.json').write_text(json.dumps(compact,ensure_ascii=False,indent=2))
    summary=dict(eligible_documents=eligible,coverage='FULL_ELIGIBLE_ATTEMPT' if len(rows)==eligible else 'PILOT',attempted=len(rows),candidate=sum(r['status']=='candidate' for r in result),quality='CANDIDATE_ONLY',official_pass_count=None,parsed_total_dps=sum(any(p['forecast_total_dps'] is not None for p in (r.get('total_dps_candidates') or [])) for r in result))
    summary['policy_candidate_coverage']={k:sum(any(p['kind']==k for p in (r.get('policy_candidates') or [])) for r in result) for k in ('progressive','doe','special','ordinary','policy_change')}
    summary['component_candidate_documents']=sum(bool(r.get('component_candidates')) for r in result)
    summary['extractor_fingerprint']=fingerprint
    summary['reused_documents']=sum(r['acquisition']=='reused_exact_hash' for r in result)
    summary['replayed_documents']=sum(r['acquisition']=='replayed_exact_excerpt' for r in result)
    summary['retained_documents']=sum(r['acquisition']=='retained_exact_hash_after_unavailable' for r in result)
    summary['fresh_documents']=sum(r['acquisition']=='fresh' for r in result)
    (dest/'index.json').write_text(json.dumps(summary,indent=2))
    print(summary)
    if not summary['candidate']: raise SystemExit('No dividend evidence candidates')
if __name__=='__main__': main()
