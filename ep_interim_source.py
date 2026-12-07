"""Half-year filing evidence. Context discovery only, not TTM certification."""
import argparse,csv,io,json,os,zipfile,hashlib,re,time
from pathlib import Path
from datetime import date,datetime,timedelta
from collections import Counter
from decimal import Decimal,InvalidOperation
import requests
from edinet_history_facts import TAGS

TYPES={'160','170'}
FIELDS=('docID','secCode','edinetCode','periodStart','periodEnd','submitDateTime','docTypeCode','parentDocID','withdrawalStatus','disclosureStatus','csvFlag','docInfoEditStatus')

def select(records,codes,cutoff):
    """Reject unresolved amendments and ambiguous originals, do not ignore known corrections."""
    t=datetime.fromisoformat(cutoff)
    if t.tzinfo is not None:raise ValueError('cutoff must be naive JST')
    eligible={}; blocked=set(); seen={}; conflicting=set()
    for r in records:
        code=(r.get('secCode') or '')[:4]
        if code not in codes or r.get('docTypeCode') not in TYPES:continue
        pub=datetime.fromisoformat(r['submitDateTime'])
        if pub>t:continue
        doc=r['docID']; key=(code,r.get('periodEnd'))
        if doc in seen:
            old=seen[doc]
            if old!=r:
                conflicting.add(doc)
                blocked.add(key)
                blocked.add(((old.get('secCode') or '')[:4],old.get('periodEnd')))
            continue
        seen[doc]=r
    for doc,r in seen.items():
        code=(r.get('secCode') or '')[:4];key=(code,r.get('periodEnd'))
        pub=datetime.fromisoformat(r['submitDateTime'])
        if doc in conflicting:continue
        if r.get('docTypeCode')=='170':
            parent=seen.get(r.get('parentDocID'))
            if parent is not None:blocked.add(((parent.get('secCode') or '')[:4],parent.get('periodEnd')))
            blocked.add(key)
            if not key[1]:blocked.add((code,None))
            continue
        if r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0' or r.get('csvFlag')!='1':continue
        if not r.get('periodStart') or not key[1]:continue
        if not 150<=(date.fromisoformat(key[1])-date.fromisoformat(r['periodStart'])).days<=215:continue
        if date.fromisoformat(key[1])>pub.date():continue
        if key in eligible:blocked.add(key)
        eligible[key]=r
    return [r for k,r in sorted(eligible.items()) if k not in blocked and (k[0],None) not in blocked],len(blocked)

def extract(blob):
    rows=[]
    names=set().union(*TAGS.values())
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.startswith('XBRL_TO_CSV/') or not name.lower().endswith('.csv'):continue
            with z.open(name) as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t'):
                    tag=r.get('要素ID','');label=r.get('項目名','') or '';ctx=r.get('コンテキストID','')
                    if r.get('連結・個別')!='連結' or r.get('ユニットID')!='JPY':continue
                    if not re.fullmatch(r'(Current|Prior)[A-Za-z0-9]*(Instant|Duration)',ctx):continue
                    if tag not in names and not re.search(r'Cash|Deposit|Borrow|Loan|Debt|Bond|Lease|CommercialPaper|現金|預金|借入|社債|リース債務|リース負債',tag+' '+label,re.I):continue
                    try:
                        v=Decimal(r['値'])
                        if not v.is_finite():continue
                    except (InvalidOperation,TypeError,KeyError):continue
                    rows.append(dict(element=tag,label=label,context=ctx,unit='JPY',value=str(v),source_file=name))
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('annual');p.add_argument('output');p.add_argument('--start',default='2026-11-01');p.add_argument('--end',default='2026-12-04');p.add_argument('--limit',type=int,default=40);a=p.parse_args()
    annual=json.loads(Path(a.annual).read_text())
    if annual['quality']!='ANNUAL_RECONCILIATION_RESEARCH_ONLY' or a.limit<1:raise ValueError('invalid source')
    codes={r['code'] for r in annual['rows']}
    start,end=map(date.fromisoformat,(a.start,a.end))
    if not 0<=(end-start).days<=62:raise ValueError('invalid date window')
    key=os.environ['EDINET_API_KEY'];s=requests.Session();records=[];errors={}
    day=start
    while day<=end:
        try:
            resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=40)
            resp.raise_for_status();obj=resp.json()
            if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid metadata')
            records.extend({k:r.get(k) for k in FIELDS} for r in obj['results'] if r.get('docTypeCode') in TYPES and (r.get('secCode') or '')[:4] in codes)
        except Exception as e:errors[str(day)]=type(e).__name__
        day+=timedelta(days=1);time.sleep(.5)
    if errors:raise ValueError('metadata incomplete: '+str(errors))
    eligible,blocked=select(records,codes,a.end+'T23:59:59')
    duplicate_metadata_rows=len(records)-len({r['docID'] for r in records})
    n=min(a.limit,len(eligible));chosen=[eligible[i*len(eligible)//n] for i in range(n)]
    rows=[];errors={}
    for r in chosen:
        try:
            resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['docID'],params={'type':5,'Subscription-Key':key},timeout=60)
            resp.raise_for_status()
            facts=extract(resp.content)
            if not facts:raise ValueError('no facts')
            rows.append(dict(report=r,sha256=hashlib.sha256(resp.content).hexdigest(),facts=facts))
        except Exception as e:errors[r['docID']]=type(e).__name__
        time.sleep(1)
    contexts=Counter(f['context'] for r in rows for f in r['facts'])
    op_contexts=Counter(f['context'] for r in rows for f in r['facts'] if f['element'] in TAGS['op'])
    result=dict(quality='INTERIM_SOURCE_DISCOVERY_ONLY',start=a.start,end=a.end,eligible=len(eligible),amendment_or_duplicate_blocks=blocked,duplicate_metadata_rows=duplicate_metadata_rows,attempted=n,usable=len(rows),errors=errors,
        contexts=dict(contexts),operating_income_contexts=dict(op_contexts),official_ttm_count=None,official_pass_count=None,metadata=records,rows=rows,
        limitations=['limited filing date window; later amendments outside cutoff not included','half-year context duration not yet certified','debt completeness and annual/half-year accounting continuity unverified'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Interim source evidence',json.dumps({k:v for k,v in result.items() if k not in ('rows','metadata')},ensure_ascii=False))
    if not rows or errors:raise ValueError('interim source pilot incomplete')
if __name__=='__main__':main()
