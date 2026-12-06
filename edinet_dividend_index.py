"""Index EDINET candidates by four-character JPX code; never certify policy or cash flow."""
import argparse,json,re
from datetime import date,datetime
from pathlib import Path
from dividend_cashflow_evidence import assess
from edinet_annual_dps import assess as assess_dps
from edinet_share_basis import assess as assess_basis

def build(rows):
    result={}; seen=set(); rejected=0
    for row in rows:
        r=row.get('report',{})
        code=r.get('secCode') or ''
        try:
            if not re.fullmatch(r'[0-9A-Z]{4}0',code) or r.get('docTypeCode')!='120' or r.get('withdrawalStatus')!='0' or r.get('disclosureStatus')!='0':
                raise ValueError()
            doc=r['docID']; sha=row['sha256']
            if not re.fullmatch(r'[0-9a-f]{64}',sha) or doc in seen: raise ValueError()
            submitted=datetime.fromisoformat(r['submitDateTime'])
            period=date.fromisoformat(r['periodEnd'])
            if submitted.tzinfo is not None or period>submitted.date(): raise ValueError()
            if row.get('status') not in ('facts_found','no_matching_facts'): raise ValueError()
        except (KeyError,TypeError,ValueError):
            rejected+=1; continue
        seen.add(doc)
        result.setdefault(code[:4],[]).append(dict(doc_id=doc,sha256=sha,period_end=period.isoformat(),
            submitted_jst=submitted.isoformat(),cashflow=assess(row.get('facts',[])),
            policy_candidates=row.get('audit',{}).get('dividend_policy_candidates',[]),
            component_candidates=row.get('audit',{}).get('dividend_component_candidates',[]),
            dps_fact_candidates=row.get('audit',{}).get('dps_fact_candidates',[]),
            reported_dps_history=assess_dps(row.get('audit',{}).get('dps_fact_candidates',[])),
            share_basis_candidates=row.get('audit',{}).get('share_basis_candidates',[]),
            extraction_version=2,verified=False,quality='ANNUAL_CANDIDATE_ONLY'))
        record=result[code[:4]][-1]
        record['share_basis_research']=assess_basis(record,submitted.date().isoformat())
    for records in result.values():
        records.sort(key=lambda r:(r['period_end'],r['submitted_jst'],r['doc_id']))
    return result,dict(attempted=len(rows),indexed=len(seen),rejected=rejected,codes=len(result),
        policy_codes=sum(any(r['policy_candidates'] for r in records) for records in result.values()),
        component_codes=sum(any(r['component_candidates'] for r in records) for records in result.values()),
        adjusted_annual_candidate_codes=sum(any(r['share_basis_research']['adjusted_annual_candidate'] is not None for r in records) for records in result.values()),
        share_basis_codes=sum(any(r['share_basis_candidates'] for r in records) for records in result.values()),
        five_year_dps_codes=sum(any(all(x['annual_status']=='unique' for x in r['reported_dps_history']) for r in records) for records in result.values()),
        dps_fact_codes=sum(any(r['dps_fact_candidates'] for r in records) for records in result.values()),
        cashflow_codes=sum(any(r['cashflow']['operating_cf'] is not None for r in records) for records in result.values()),
        official_pass_count=None,quality='CANDIDATE_ONLY')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='edinet_history');a=p.parse_args()
    root=Path(a.root)
    data,summary=build(json.loads((root/'facts_pilot.json').read_text()))
    summary['source_coverage']=json.loads((root/'extraction_summary.json').read_text())['coverage']
    (root/'dividend_by_code.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False))
    (root/'dividend_index.json').write_text(json.dumps(summary,indent=2))
    print('EDINET dividend index',summary)
if __name__=='__main__':main()
