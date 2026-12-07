"""Recover half-year primary contexts from original XBRL dates. Research only."""
import argparse,csv,io,json,os,zipfile,hashlib,re,time
from pathlib import Path
from datetime import date,timedelta
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from lxml import etree
import requests
from edinet_history_facts import TAGS

NS='http://www.xbrl.org/2003/instance'
DIM='http://xbrl.org/2006/xbrldi'

def context_index(blob):
    found=defaultdict(set)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if '/PublicDoc/' not in name or not name.lower().endswith(('.xbrl','.htm','.html','.xhtml')):continue
            parser=etree.XMLParser(recover=True,resolve_entities=False,no_network=True,huge_tree=False)
            root=etree.fromstring(z.read(name),parser=parser)
            if root is None:continue
            for c in root.iter('{'+NS+'}context'):
                cid=c.get('id');p=c.find('{'+NS+'}period')
                if not cid or p is None:continue
                dims=tuple(sorted((m.get('dimension',''),''.join(m.itertext()).strip()) for m in c.iter() if m.tag in ('{'+DIM+'}explicitMember','{'+DIM+'}typedMember')))
                # No dimensional or segmented contexts; no standalone or segment substitution.
                segmented=any(len(x)>0 for x in c.iter() if x.tag in ('{'+NS+'}segment','{'+NS+'}scenario'))
                found[cid].add((p.findtext('{'+NS+'}startDate'),p.findtext('{'+NS+'}endDate'),p.findtext('{'+NS+'}instant'),dims,segmented))
    return found

def prev_year(d):
    try:return d.replace(year=d.year-1)
    except ValueError:return d.replace(year=d.year-1,day=28)

def expected(report):
    s,e=map(date.fromisoformat,(report['periodStart'],report['periodEnd']))
    return {(str(s),str(e),None):'CurrentInterimDuration',
            (str(prev_year(s)),str(prev_year(e)),None):'Prior1InterimDuration',
            (None,None,str(e)):'CurrentInterimInstant',
            (None,None,str(prev_year(e))):'Prior1InterimInstant',
            (None,None,str(s-timedelta(days=1))):'Prior1YearInstant'}

def recover(csv_blob,xbrl_blob,report):
    idx=context_index(xbrl_blob); periods=expected(report);rows=[]; audit=Counter();reject=Counter()
    names=set().union(*TAGS.values())
    with zipfile.ZipFile(io.BytesIO(csv_blob)) as z:
        for name in z.namelist():
            if not name.startswith('XBRL_TO_CSV/') or not name.lower().endswith('.csv'):continue
            with z.open(name) as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t'):
                    tag=r.get('要素ID','');label=r.get('項目名','') or '';cid=r.get('コンテキストID','');scope=r.get('連結・個別','')
                    if tag in TAGS['op']:audit[(cid,scope,r.get('ユニットID',''))]+=1
                    if tag not in names and not re.search(r'Cash|Deposit|Borrow|Loan|Debt|Bond|Lease|CommercialPaper|現金|預金|借入|社債|リース債務|リース負債',tag+' '+label,re.I):continue
                    if scope!='連結' or r.get('ユニットID')!='JPY':continue
                    matches=idx.get(cid,set())
                    if len(matches)!=1:
                        if tag in TAGS['op']:reject['unknown_or_conflicting_context']+=1
                        continue
                    start,end,instant,dims,segmented=next(iter(matches))
                    canonical=periods.get((start,end,instant))
                    if not canonical or dims or segmented:
                        if tag in TAGS['op']:reject['not_exact_primary_period']+=1
                        continue
                    try:
                        v=Decimal(r['値'])
                        if not v.is_finite():continue
                    except (InvalidOperation,KeyError,TypeError):continue
                    rows.append(dict(element=tag,label=label,context=canonical,source_context=cid,unit='JPY',value=str(v),source_file=name,
                        period_start=start,period_end=end,instant=instant,period_verified=True))
    return rows,audit,reject,len(idx)

def main():
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('output');a=p.parse_args()
    source=json.loads(Path(a.input).read_text())
    if source['quality']!='INTERIM_SOURCE_DISCOVERY_ONLY' or source['errors'] or source['attempted']!=source['usable']:raise ValueError('incomplete source')
    key=os.environ['EDINET_API_KEY'];s=requests.Session();rows=[];errors={};audit=Counter();reject=Counter()
    for old in source['rows']:
        r=old['report'];doc=r['docID']
        try:
            blobs=[]
            for typ in (5,1):
                resp=s.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+doc,params={'type':typ,'Subscription-Key':key},timeout=60)
                resp.raise_for_status();blobs.append(resp.content)
            facts,counts,blocked,n=recover(*blobs,r)
            audit.update(counts);reject.update(blocked)
            rows.append(dict(report=r,sha256=hashlib.sha256(blobs[0]).hexdigest(),xbrl_sha256=hashlib.sha256(blobs[1]).hexdigest(),
                prior_csv_sha256=old['sha256'],facts=facts,context_count=n))
        except Exception as e:errors[doc]=type(e).__name__
        time.sleep(1)
    def has(r,ctx):return any(f['element'] in TAGS['op'] and f['context']==ctx for f in r['facts'])
    result=dict(quality='INTERIM_SOURCE_DISCOVERY_ONLY',context_basis='EXACT_XBRL_PERIODS',start=source['start'],end=source['end'],attempted=len(source['rows']),usable=len(rows),errors=errors,
        current_op_reports=sum(has(r,'CurrentInterimDuration') for r in rows),prior_op_reports=sum(has(r,'Prior1InterimDuration') for r in rows),
        both_op_reports=sum(has(r,'CurrentInterimDuration') and has(r,'Prior1InterimDuration') for r in rows),
        raw_op_contexts=[dict(context=k[0],scope=k[1],unit=k[2],count=v) for k,v in audit.most_common(40)],rejections=dict(reject),
        official_pass_count=None,rows=rows,limitations=['exact XBRL period and consolidated CSV scope required','dimensional and segmented contexts excluded','original annual correction history and debt completeness not certified'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    print('Interim context recovery',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    if not rows or errors:raise ValueError('incomplete recovery')
if __name__=='__main__':main()
