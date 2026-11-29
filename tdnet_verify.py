"""Pilot: verify PDF identity and printed date; never infer publication time."""
import csv, re, io, sys, unicodedata, hashlib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen, Request
from concurrent.futures import ThreadPoolExecutor
from pypdf import PdfReader

def norm(s): return re.sub(r'\s+', '', unicodedata.normalize('NFKC',s))
def verify(r):
    out=dict(r,verification='E3',reason='',pdf_sha256='')
    try:
        url=r['source_url']; url=url.split('rd.php?',1)[-1]
        u=urlsplit(url)
        if u.scheme!='https' or u.hostname!='www.release.tdnet.info' or not re.fullmatch(r'/inbs/\d+\.pdf',u.path): raise ValueError('unsupported official URL')
        with urlopen(Request(url,headers={'User-Agent':'AVWAP research pilot'}),timeout=20) as f:
            if urlsplit(f.geturl()).hostname!='www.release.tdnet.info': raise ValueError('redirect outside TDnet')
            raw=f.read(15_000_001)
        if len(raw)>15_000_000 or not raw.startswith(b'%PDF'): raise ValueError('invalid PDF')
        out['pdf_sha256']=hashlib.sha256(raw).hexdigest()
        t=norm(PdfReader(io.BytesIO(raw)).pages[0].extract_text() or '')
        code=re.escape(r['code']); y,m,d=map(int,r['disclosure_date'].split('-'))
        if not re.search(r'(?:コード番号|証券コード)[:：]?'+code+r'(?![0-9A-Z])',t): raise ValueError('code not confirmed')
        if '決算短信' not in t: raise ValueError('title not confirmed')
        if not re.search(fr'{y}年0?{m}月0?{d}日',t): raise ValueError('printed date not confirmed')
        out.update(verification='E2',reason='PDF identity and printed date matched; publication time/latest release not independently verified')
    except Exception as e: out['reason']=str(e)[:200]
    return out

def main():
    src,dst=sys.argv[1:3]
    with open(src,encoding='utf-8-sig') as f: rows=[r for r in csv.DictReader(f) if r.get('status')=='candidate_unverified'][:100]
    if not rows: raise SystemExit('No candidates')
    with ThreadPoolExecutor(max_workers=3) as pool: result=list(pool.map(verify,rows))
    with open(dst,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
    print('PDF matched:',sum(r['verification']=='E2' for r in result),'/',len(result))
if __name__=='__main__': main()
