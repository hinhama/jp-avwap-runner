"""Pilot: verify PDF identity and printed date; never infer publication time."""
import csv, re, io, sys, unicodedata, hashlib, json, os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen, Request
from concurrent.futures import ThreadPoolExecutor
from pypdf import PdfReader
import pymupdf

def norm(s): return re.sub(r'\s+', '', unicodedata.normalize('NFKC',s))
def date_matches(t,y,m,d):
    patterns=[fr"{y}年0?{m}月0?{d}日"]
    if y>=2019:
        era=str(y-2018) if y>2019 else "(?:1|元)"
        patterns.append(fr"令和{era}年0?{m}月0?{d}日")
    return any(re.search(p,t) for p in patterns)

def verify(r):
    out=dict(r,verification='E3',reason='',pdf_sha256='',diagnostic_text='',parser_errors='',parser='')
    try:
        url=r['source_url']; url=url.split('rd.php?',1)[-1]
        u=urlsplit(url)
        if u.scheme!='https' or u.hostname!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path): raise ValueError('unsupported official URL')
        with urlopen(Request(url,headers={'User-Agent':'AVWAP research pilot'}),timeout=20) as f:
            if urlsplit(f.geturl()).hostname!='www.release.tdnet.info': raise ValueError('redirect outside TDnet')
            raw=f.read(15_000_001)
        if len(raw)>15_000_000 or not raw.startswith(b'%PDF'): raise ValueError('invalid PDF')
        out['pdf_sha256']=hashlib.sha256(raw).hexdigest()
        code=re.escape(r['code']); y,m,d=map(int,r['disclosure_date'].split('-'))
        texts=[]; errors=[]
        try: texts.append(('pypdf',PdfReader(io.BytesIO(raw)).pages[0].extract_text() or ''))
        except Exception as e: errors.append(str(e))
        try:
            with pymupdf.open(stream=raw,filetype='pdf') as doc:
                texts.append(('pymupdf',doc[0].get_text(sort=True)))
                texts.append(('pymupdf_raw',doc[0].get_text()))
        except Exception as e: errors.append(str(e))
        out['diagnostic_text']=' | '.join(k+': '+t[:1800] for k,t in texts)
        out['parser_errors']=' | '.join(errors)
        matched=False
        for parser,text in texts:
            t=norm(text)
            if not re.search(r'(?:コード番号|証券コード|コードNo\.?)[：:]?'+code+r'(?![0-9A-Z])',t) and not re.search(r'(?:コード番号|証券コード|コードNo\.?)[：:]?'+code+r'(?=URL)',t): continue
            if '決算短信' not in t: continue
            if not date_matches(t,y,m,d): continue
            out['parser']=parser; matched=True; break
        if not matched: raise ValueError('identity/date not jointly confirmed; inspect diagnostic_text')
        out.update(verification='E2',reason='PDF identity and printed date matched; publication time/latest release not independently verified')
    except Exception as e: out['reason']=str(e)[:200]
    return out

def main():
    src,dst=sys.argv[1:3]
    with open(src,encoding='utf-8-sig') as f: rows=[r for r in csv.DictReader(f) if r.get('status')=='candidate_unverified']
    limit=int(os.environ.get('TDNET_VERIFY_LIMIT','100'))
    if limit>0: rows=rows[:limit]
    if not rows: raise SystemExit('No candidates')
    cache_path=Path(os.environ.get('TDNET_VERIFY_CACHE','pilot/verified_cache.json'))
    cache=json.loads(cache_path.read_text()) if cache_path.exists() else {}
    def key(r): return json.dumps([r['code'],r['disclosure_date'],r['source_url']],ensure_ascii=False)
    def cached(r):
        old=cache.get(key(r))
        if old and old.get('verification')=='E2' and re.fullmatch(r'[0-9a-f]{64}',old.get('pdf_sha256','')):
            return dict(r,**{k:old[k] for k in ('verification','reason','pdf_sha256','diagnostic_text','parser_errors','parser')})
        return verify(r)
    with ThreadPoolExecutor(max_workers=3) as pool: result=list(pool.map(cached,rows))
    for r in result:
        if r['verification']=='E2': cache[key(r)]={**r,'diagnostic_text':'','parser_errors':''}
    cache_path.parent.mkdir(parents=True,exist_ok=True)
    tmp=cache_path.with_suffix('.tmp'); tmp.write_text(json.dumps(cache,ensure_ascii=False)); tmp.replace(cache_path)
    with open(dst,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
    print('PDF matched:',sum(r['verification']=='E2' for r in result),'/',len(result))
if __name__=='__main__': main()
