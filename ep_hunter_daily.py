"""Daily EP evaluation using the existing full-market annual data.
V2 annual is the operational grade; V1 remains independent enhanced due diligence.
Never carry over a formal grade to a new trading session without fresh evidence.
"""
import argparse,json,math
from pathlib import Path
from collections import Counter
from datetime import date,datetime
from zoneinfo import ZoneInfo
import pandas as pd
from screening_readiness_manifest import expected_session
from financial_revision_health import REGISTRY
from ep_verified_operating_income import reviewed_operating_income
RULES=json.loads(Path(__file__).with_name('ep_hunter_rules_v2.json').read_text())

def number(x):
    try:
        v=float(x)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):return None

def annual(row,asof):
    def val(k):return number(row.get(k))
    def yes(k):return str(row.get(k,'')).lower()=='true'
    status=row.get('status')
    if status=='excluded_financial':return 'EXCLUDED_FINANCIAL',None
    if status!='ok' or row.get('price_date')!=asof or row.get('shares_source')!='dated_share_series' or not yes('cf_complete'):return 'NOT_EVALUABLE',None
    vals={k:val(k) for k in ('ep','ep_previous','ep_two_years_ago','ep_growth','ep_ev','ev','capital','spread','ep_wacc8','close','turnover20')}
    # Only current, valid ordinary-share inputs may receive an operational grade.
    if not isinstance(row.get('financial_date'),str) or row['financial_date']>asof:return 'NOT_EVALUABLE',None
    if vals['ev'] is None or vals['capital'] is None or vals['ev']<=0 or vals['capital']<=0:return 'NOT_EVALUABLE',None
    # Nonpositive previous EP is a known non-pass for the growth route.
    if vals['ep_previous'] is not None and vals['ep_previous']<=0:return 'FAIL',None
    if any(x is None for x in vals.values()) or vals['ev']<=0 or vals['capital']<=0:return 'NOT_EVALUABLE',None
    if str(row.get('base_pass','')).lower() not in ('true','false'):return 'NOT_EVALUABLE',None
    # base_pass includes three positive operating CF periods, not just cf_complete.
    a=RULES['annual'];s=RULES['s']
    passed=yes('base_pass') and vals['ep']>vals['ep_previous']>vals['ep_two_years_ago']>0 and vals['ep_growth']>=a['latest_ep_growth_min'] and vals['ep_ev']>=a['ep_ev_min'] and vals['spread']>=a['roic_minus_wacc_min'] and vals['ep_wacc8']>0 and vals['close']>=a['close_min'] and vals['turnover20']>=a['turnover20_min']
    if not passed:return 'FAIL',None
    strong=vals['ep_ev']>=s['ep_ev_min'] and vals['spread']+RULES['wacc']>=s['roic_min'] and vals['ep_growth']>=s['latest_ep_growth_min']
    return 'PASS','S_ANNUAL' if strong else 'A_ANNUAL'

def annual_source_issue(row, asof, period_records):
    code = row.get("code")
    for record in period_records:
        if record["code"] != code or asof < record["published"]:
            continue
        try:
            used = date.fromisoformat(row.get("financial_date"))
        except (TypeError, ValueError):
            return "ANNUAL_SOURCE_PERIOD_UNAVAILABLE"
        if used < date.fromisoformat(record["period"]):
            return "ANNUAL_SOURCE_PERIOD_BEHIND"
    value, _ = reviewed_operating_income(code, row.get("financial_date"), asof)
    if value is not None and number(row.get("operating_income")) != value:
        return "ANNUAL_SOURCE_OPERATING_INCOME_CONFLICT"
    return None

def load_annual_period_records():
    path=Path(__file__).parent / "data" / REGISTRY
    obj=json.loads(path.read_text(encoding="utf-8"))
    if obj["version"]!="FINANCIAL_REVISION_REGISTRY_V1" or not isinstance(obj["rows"],list):
        raise ValueError("invalid annual source registry")
    records=[r for r in obj["rows"] if r.get("kind")=="ANNUAL_FILING_PERIOD"]
    for r in records:
        if not isinstance(r["code"],str) or len(r["code"])!=4 or date.fromisoformat(r["period"])>date.fromisoformat(r["published"]):
            raise ValueError("invalid annual source period record")
    return records

def build(rows,summary,gate,formal,universe,expected,period_records=()):
    asof=gate.get('asof')
    if not asof or summary.get('issues') or summary.get('shards')!=20 or summary.get('asof')!=[asof] or len(rows)!=summary.get('attempted'):raise ValueError('incomplete merged source')
    codes=[r['code'] for r in rows]
    if len(codes)!=len(set(codes)):raise ValueError('duplicate universe codes')
    if Counter(r['status'] for r in rows)!=summary.get('status'):raise ValueError('source status totals mismatch')
    rows=[r for r in rows if isinstance(r['code'],str) and len(r['code'])==4 and r['code'].isalnum() and r['code']==r['code'].upper()]
    current=asof==expected and gate.get('fresh') is True and gate.get('grade') in ('A','B','C')
    fs={}
    if formal.get('asof')==asof and formal.get('rule_version')=='EP_HUNTER_V1' and formal.get('quality')=='FORMAL_RULE_PARTIAL_COVERAGE':
        rr=formal.get('rows',[])
        if len(rr)==formal.get('selected') and len({r['code'] for r in rr})==len(rr) and all(r.get('formal_status') in ('PASS','FAIL','NOT_EVALUABLE') for r in rr):fs={r['code']:r for r in rr}
    out=[];counts=Counter();fc=Counter();source_holds=Counter()
    for r in rows:
        c=r['code'];status,g=annual(r,asof)
        issue=annual_source_issue(r,asof,period_records) if r.get('status')=='ok' else None
        if issue:
            status,g='NOT_EVALUABLE',None
            source_holds[issue]+=1
        counts[status]+=1
        f=fs.get(c,{}) if current else {};strict=f.get('formal_status','NOT_EVALUABLE')
        if strict=='PASS' and not (f.get('official_pass') is True and f.get('official_grade') in ('A','S')):raise ValueError('invalid formal pass')
        fc[strict]+=1
        op_status=status if current else 'STALE'
        op_grade={'S_ANNUAL':'S','A_ANNUAL':'A'}.get(g) if current else None
        out.append(dict(code=c,operational_status=op_status,operational_grade=op_grade,operational_pass=(status=='PASS') if current and status in ('PASS','FAIL') else None,annual_status=status,annual_grade=g,annual_source_issue=issue,financial_date=r.get('financial_date') if isinstance(r.get('financial_date'),str) else None,
            annual_ep=number(r.get('ep')),annual_ep_ev=number(r.get('ep_ev')),annual_growth=number(r.get('ep_growth')),annual_roic=number(r.get('spread'))+.06 if number(r.get('spread')) is not None else None,
            formal_status=strict,official_grade=f.get('official_grade') if strict=='PASS' else None,official_pass=True if strict=='PASS' else False if strict=='FAIL' else None,
            timing='STALE' if not current else 'DEFER' if gate.get('grade')=='C' else 'WATCH',official_buy_permission=False))
    missing=fc['NOT_EVALUABLE']
    oc=Counter(r['operational_status'] for r in out)
    og=Counter(r['operational_grade'] for r in out if r['operational_grade'] is not None)
    result=dict(asof=asof,expected_asof=expected,fresh=current,rule_version='EP_HUNTER_V1',quality='DAILY_ANNUAL_SCREEN_AND_FORMAL_STATUS',coverage='FULL_UNIVERSE_ATTEMPT',
        operational_rule_version=RULES['version'],operational_counts=dict(oc),operational_grade_counts=dict(og),
        operational_confirmed_pass_count=oc['PASS'] if current else None,operational_not_evaluable=oc['NOT_EVALUABLE'] if current else None,
        operational_evaluated=oc['PASS']+oc['FAIL'] if current else None,operational_excluded=oc['EXCLUDED_FINANCIAL'] if current else None,
        annual_source_holds=dict(source_holds),universe=len(out),attempted=len(out),market_regime=gate.get('grade') if current else None,annual_counts=dict(counts),annual_model='3 annual EP periods; fixed tax30%, WACC6%/8%; CF3 positive via original base_pass; annual-only numerical grade',
        annual_candidates=sum(r['annual_grade'] is not None for r in out),strict_counts=dict(fc),confirmed_pass_count=fc['PASS'],not_evaluable=missing,
        official_pass_count=fc['PASS'] if current and not missing else None,official_buy_permission=False,formal_evidence_asof=formal.get('asof'),formal_evidence_rows=len(fs) if current else 0,
        limitations=['V2 operational S/A uses annual provider inputs, not strict V1 certification','strict V1 source evidence remains independent; never reuse an earlier session as current','no automatic buy permission'])
    return result,out

def main():
    p=argparse.ArgumentParser()
    for k in ('source','summary','gate','formal','universe','output'):p.add_argument(k)
    p.add_argument('--expected');a=p.parse_args()
    def read(path):
        try:return json.loads(Path(path).read_text())
        except FileNotFoundError:return {}
    df=pd.read_csv(a.source,dtype={'code':str});expected=a.expected or expected_session(datetime.now(ZoneInfo('Asia/Tokyo')))
    idx,rows=build(df.to_dict('records'),read(a.summary),read(a.gate),read(a.formal),read(a.universe),expected,load_annual_period_records())
    dest=Path(a.output);dest.mkdir(parents=True,exist_ok=True)
    (dest/'daily_index.json').write_text(json.dumps(idx,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    (dest/'operational_candidates.json').write_text(json.dumps(sorted([r for r in rows if r['operational_pass'] is True],key=lambda r:(r['operational_grade']!='S',-(r['annual_ep_ev'] or 0),r['code'])),ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    (dest/'daily_candidates.json').write_text(json.dumps(sorted([r for r in rows if r['annual_grade'] or r['official_pass'] is True],key=lambda r:(r['annual_grade']!='S_ANNUAL',-(r['annual_ep_ev'] or 0),r['code'])),ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    (dest/'daily_all.json').write_text(json.dumps(rows,ensure_ascii=False,allow_nan=False)+'\n')
    print('EP daily status',json.dumps(idx,ensure_ascii=False))
if __name__=='__main__':main()
