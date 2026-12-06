"""Extract auditable annual facts from EDINET CSV archives. Debt components are candidates only."""
import csv,io,json,os,zipfile,argparse,time,hashlib,datetime,re,unicodedata
from pathlib import Path
import requests
from html.parser import HTMLParser
from dividend_policy_candidates import extract as extract_policy
from dividend_component_candidates import extract as extract_components

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]
    def handle_data(self,data): self.parts.append(data)

def policy_text(value):
    p=Text(); p.feed(value or ''); return ' '.join(p.parts)

TAGS={
'net_assets':{'jppfs_cor:NetAssets'},
'minority':{'jppfs_cor:NoncontrollingInterests'},
'options':{'jppfs_cor:SubscriptionRightsToShares'},
'shareholders':{'jppfs_cor:ShareholdersEquity'},
'oci':{'jppfs_cor:ValuationAndTranslationAdjustments'},
'cash':{'jppfs_cor:CashAndCashEquivalents','jpigp_cor:CashAndCashEquivalentsIFRS'},
'op':{'jppfs_cor:OperatingIncome','jpigp_cor:OperatingProfitLossIFRS'},
'cf':{'jppfs_cor:NetCashProvidedByUsedInOperatingActivities','jpigp_cor:NetCashProvidedByUsedInOperatingActivitiesIFRS'},
'investing_cf':{'jppfs_cor:NetCashProvidedByUsedInInvestmentActivities','jpigp_cor:NetCashProvidedByUsedInInvestingActivitiesIFRS'},
'ppe_purchase':{'jppfs_cor:PurchaseOfPropertyPlantAndEquipmentInvCF','jppfs_cor:PurchaseOfPropertyPlantAndEquipment','jpigp_cor:PurchaseOfPropertyPlantAndEquipmentIFRS'},
'intangible_purchase':{'jppfs_cor:PurchaseOfIntangibleAssetsInvCF','jppfs_cor:PurchaseOfIntangibleAssets','jpigp_cor:PurchaseOfIntangibleAssetsIFRS'},
'cash_dividends_paid':{'jppfs_cor:CashDividendsPaidFinCF','jppfs_cor:CashDividendsPaid','jpigp_cor:DividendsPaidIFRS'},
'noncurrent_purchase':{'jppfs_cor:PurchaseOfNoncurrentAssetsInvCF'},
'equity':{'jpigp_cor:EquityAttributableToOwnersOfParentIFRS'},
}
DEBT={'jppfs_cor:'+x for x in ['ShortTermLoansPayable','LongTermLoansPayable','CurrentPortionOfLongTermLoansPayable','BondsPayable','CurrentPortionOfBondsPayable','CommercialPapersLiabilities','LeaseObligationsCL','LeaseObligationsNCL']}
def extract(blob, audit=None):
    facts=[]
    audit={} if audit is None else audit
    audit.update(csv_files=0,rows=0,known_tags=0,contexts={},units={},consolidation={},cashflow_tag_candidates={},dividend_policy_candidates=[],policy_block_tags={},dividend_component_candidates=[],dps_fact_candidates=[],share_basis_candidates=[])
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.lower().endswith('.csv') or not name.startswith('XBRL_TO_CSV/'):continue
            audit['csv_files']+=1
            with z.open(name) as f:
                reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-16'),delimiter='\t')
                audit['headers']=reader.fieldnames
                for r in reader:
                    audit['rows']+=1
                    tag=r.get('要素ID',''); ctx=r.get('コンテキストID','')
                    label=r.get('項目名','') or ''
                    if ('DividendPerShare' in tag or 'DividendsPerShare' in tag or 'DividendPaidPerShare' in tag or '1株当たり配当' in label or '１株当たり配当' in label) and 'TextBlock' not in tag:
                        audit['dps_fact_candidates'].append(dict(element=tag,context=ctx,label=label,unit=r.get('ユニットID'),consolidation=r.get('連結・個別'),value=r.get('値'),source_file=name))
                    if ('TextBlock' in tag or 'テキストブロック' in label) and ('SummaryOfBusinessResults' in tag or 'DividendPolicy' in tag or 'StockSplit' in tag or '主要な経営指標' in label or '株式分割' in label):
                        text=unicodedata.normalize('NFKC',policy_text(r.get('値')))
                        for m in re.finditer(r'株式分割|株式併合|分割前|分割後|遡及',text):
                            if len(audit['share_basis_candidates'])>=100:break
                            audit['share_basis_candidates'].append(dict(element=tag,context=ctx,source_file=name,text=text[max(0,m.start()-140):m.end()+180],verified=False))
                    if ('DividendPolicy' in tag or 'PolicyOnDistributionOfSurplus' in tag or '配当政策' in label or '剰余金の配当' in label) and ('TextBlock' in tag or 'テキストブロック' in label):
                        audit['policy_block_tags'][tag+'|'+ctx]=label
                        if ctx.startswith('CurrentYear') or ctx in ('FilingDateInstant','FilingDateDuration'):
                            text=policy_text(r.get('値'))
                            audit['dividend_component_candidates'].extend({**x,'element':tag,'context':ctx,'source_file':name} for x in extract_components(text))
                            for item in extract_policy(text,None):
                                if len(audit['dividend_policy_candidates'])>=100: break
                                audit['dividend_policy_candidates'].append({**item,'element':tag,'context':ctx,'source_file':name})
                    if ctx in ('CurrentYearDuration','Prior1YearDuration') and r.get('連結・個別')=='連結' and r.get('ユニットID')=='JPY' and any(k in r.get('項目名','') for k in ('固定資産の取得','無形資産の取得','配当金の支払','配当金の支払い','設備の取得')):
                        audit['cashflow_tag_candidates'][tag]=r.get('項目名','')
                    if tag not in DEBT and not any(tag in tags for tags in TAGS.values()):continue
                    audit['known_tags']+=1
                    for k,v in [('contexts',ctx),('units',r.get('ユニットID')),('consolidation',r.get('連結・個別'))]:
                        v=str(v); audit[k][v]=audit[k].get(v,0)+1
                    if ctx not in ('CurrentYearInstant','CurrentYearDuration','Prior1YearInstant','Prior1YearDuration') or r.get('連結・個別')!='連結' or r.get('ユニットID')!='JPY':continue
                    facts.append(dict(element=tag,context=ctx,value=r.get('値'),unit='JPY',source_file=name))
    return facts
def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=20);p.add_argument('--priority-universe');a=p.parse_args()
    reports=json.loads(Path('edinet_history/reports.json').read_text())
    reports=[r for r in reports if r.get('docTypeCode')=='120' and r.get('csvFlag')=='1' and r.get('withdrawalStatus')=='0' and r.get('disclosureStatus')=='0']
    reports=sorted(reports,key=lambda r:(r['submitDateTime'],r['docID']))
    eligible=len(reports)
    priority=set()
    if a.limit>0 and a.priority_universe:
        with open(a.priority_universe,encoding='utf-8-sig') as f:
            priority=set(sorted({r['code'] for r in csv.DictReader(f)})[:40])
        reports.sort(key=lambda r:((r.get('secCode') or '')[:4] not in priority,r['submitDateTime'],r['docID']))
    if a.limit>0: reports=reports[:a.limit]
    print('EDINET targeted pilot priority matches',sum((r.get('secCode') or '')[:4] in priority for r in reports),'of',len(reports))
    key=os.environ['EDINET_API_KEY']; session=requests.Session();out=[]
    root=Path('edinet_history/documents');root.mkdir(exist_ok=True)
    for r in reports:
        row=dict(report=r)
        try:
            resp=session.get('https://api.edinet-fsa.go.jp/api/v2/documents/'+r['docID'],params={'type':5,'Subscription-Key':key},timeout=60)
            resp.raise_for_status()
            row['audit']={}
            row['facts']=extract(resp.content,row['audit']);row['status']='facts_found' if row['facts'] else 'no_matching_facts'
            row['sha256']=hashlib.sha256(resp.content).hexdigest()
            row['retrieved_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
            path=root/(r['docID']+'_'+row['sha256']+'.json')
            if not path.exists():
                with path.open('x') as f: json.dump(row,f,ensure_ascii=False)
        except Exception as e:row.update(status='error',error=type(e).__name__)
        out.append(row)
        print('EDINET audit',r['docID'],r.get('secCode'),row['status'],row.get('error'),json.dumps(row.get('audit',{}),ensure_ascii=False))
        time.sleep(1)
    Path('edinet_history/facts_pilot.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
    summary=dict(eligible=eligible,attempted=len(out),coverage='FULL_ELIGIBLE_ATTEMPT' if len(out)==eligible else 'PILOT',facts_found=sum(r['status']=='facts_found' for r in out),share_basis_reports=sum(bool(r.get('audit',{}).get('share_basis_candidates')) for r in out),dps_fact_reports=sum(bool(r.get('audit',{}).get('dps_fact_candidates')) for r in out),component_candidate_reports=sum(bool(r.get('audit',{}).get('dividend_component_candidates')) for r in out),policy_candidate_reports=sum(bool(r.get('audit',{}).get('dividend_policy_candidates')) for r in out),errors=sum(r['status']=='error' for r in out),official_pass_count=None)
    Path('edinet_history/extraction_summary.json').write_text(json.dumps(summary,indent=2))
    print('EDINET extraction summary',summary)
    print('reports',len(out),'with facts',sum(r['status']=='facts_found' for r in out))
    if not any(r['status']=='facts_found' for r in out):raise SystemExit('No matching facts')
if __name__=='__main__':main()
