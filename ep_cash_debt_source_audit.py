"""Bounded source audit, no automatic field substitution or certification."""
import argparse,csv,io,json,math,os,re,time,zipfile,hashlib
from pathlib import Path
from collections import Counter
from decimal import Decimal,InvalidOperation
import requests
import pandas as pd
import yfinance as yf

def extract(blob):
    rows=[]
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.startswith('XBRL_TO_CSV/') or not name.lower().endswith('.csv'):continue
            with z.open(name) as f:
                for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t'):
                    tag=r.get('要素ID','');label=r.get('項目名','') or ''
                    if r.get('コンテキストID') not in ('CurrentYearInstant','Prior1YearInstant') or r.get('連結・個別')!='連結' or r.get('ユニットID')!='JPY':continue
                    if not re.search(r'Cash|Deposit|Borrow|Loan|Debt|Bond|Lease|CommercialPaper|現金|預金|借入|社債|リース債務|リース負債',tag+' '+label,re.I):continue
                    try:
                        value=Decimal(r['値'])
                        if not value.is_finite() or not math.isfinite(float(value)):continue
                    except (InvalidOperation,KeyError,TypeError):continue
                    rows.append(dict(tag=tag,label=label,context=r['コンテキストID'],value=float(value),source_file=name))
    return rows

def matches(rows,reference):
    if reference is None:return []
    ref=float(reference)
    if not math.isfinite(ref):return []
    return [r for r in rows if abs(r['value']-ref)<=max(abs(ref)*.01,1)]

def classify_cash(edinet,ref,provider):
    if not edinet or not ref:return 'missing'
    if edinet['within_1pct']:return 'already_agrees'
    fresh=provider.get('Cash And Cash Equivalents')
    if fresh is None:return 'provider_field_unavailable'
    old=ref['reference']
    if abs(fresh-old)>max(abs(old)*.01,1):return 'provider_snapshot_changed'
    return 'same_provider_definition_disagreement'

def main():
    p=argparse.ArgumentParser();p.add_argument('reconciliation');p.add_argument('output');p.add_argument('--limit',type=int,default=40);a=p.parse_args()
    obj=json.loads(Path(a.reconciliation).read_text())
    if obj.get('quality')!='ANNUAL_RECONCILIATION_RESEARCH_ONLY' or a.limit<1:raise ValueError('invalid source')
    # Sample evenly across discrepancies, not just largest outliers.
    rows=sorted([r for r in obj['rows'] if r['checks']['cash'] and not r['checks']['cash']['within_1pct']],key=lambda r:(r['checks']['cash']['relative_error'],r['code']))
    n=min(a.limit,len(rows)); selected=[rows[i*len(rows)//n] for i in range(n)]
    session=requests.Session();out=[];errors={}
    for r in selected:
        try:
            resp=session.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['doc_id'],params={'type':5,'Subscription-Key':os.environ['EDINET_API_KEY']},timeout=60)
            resp.raise_for_status()
            facts=extract(resp.content);current=[f for f in facts if f['context']=='CurrentYearInstant']
            provider={}; bs=yf.Ticker(r['code']+'.T').balance_sheet
            dates=[d for d in bs.columns if str(pd.Timestamp(d).date())==r['period']]
            if len(dates)==1:
                for k,v in bs[dates[0]].items():
                    if re.search(r'Cash|Debt|Lease|Deposit|Borrow|Bond|Investment',str(k),re.I) and pd.notna(v) and math.isfinite(float(v)):provider[str(k)]=float(v)
            cash=r['checks']['cash']; debt=r['checks']['debt']
            out.append(dict(code=r['code'],period=r['period'],doc_id=r['doc_id'],sha256=hashlib.sha256(resp.content).hexdigest(),
                cash_class=classify_cash(cash,cash,provider),cash_matches=matches(current,cash['reference']),
                debt_matches=matches(current,debt['reference']) if debt else [],provider_fields=provider,
                original_facts=facts,original_checks=r['checks'],official_pass=None))
        except Exception as e:errors[r['code']]=type(e).__name__
        time.sleep(1)
    result=dict(asof=obj['asof'],quality='SOURCE_AUDIT_ONLY',attempted=n,usable=len(out),errors=errors,
        cash_classes=dict(Counter(r['cash_class'] for r in out)),
        cash_matching_tags=dict(Counter(f['tag'] for r in out for f in r['cash_matches'])),
        debt_matching_tags=dict(Counter(f['tag'] for r in out for f in r['debt_matches'])),
        observed_debt_tags=dict(Counter(f['tag'] for r in out for f in r['original_facts'] if re.search('Borrow|Loan|Debt|Bond|Lease|CommercialPaper',f['tag'],re.I))),
        official_pass_count=None,rows=out)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    print('EP source audit',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
    if not out:raise ValueError('no source audit data')
if __name__=='__main__':main()
