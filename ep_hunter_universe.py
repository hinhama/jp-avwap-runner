"""Merge full primary funnel and strict grades into all-market status ledger."""
import argparse,json,math
from collections import Counter
from pathlib import Path
from financial_shared_reader import load
from ep_hunter_full_history import candidates
from ep_hunter_formal import check,ge,gt,conjunction

def unique(rows):
    out={r['code']:r for r in rows}
    if len(out)!=len(rows):raise ValueError('duplicate source code')
    return out

def build(refs,asof,primary,history,formal,rules,market_regime=None):
    if primary.get('quality')!='PRIMARY_ANNUAL_RESEARCH_ONLY' or primary.get('errors') or primary.get('attempted')!=primary.get('usable'):raise ValueError('invalid primary')
    if history.get('quality')!='EP_PRIORITY_EVIDENCE_ONLY' or history.get('errors') or history.get('asof')!=asof or history.get('coverage')!='FULL_ELIGIBLE_PRIMARY_MARCH_COHORT':raise ValueError('invalid history')
    if formal.get('quality')!='FORMAL_RULE_PARTIAL_COVERAGE' or formal.get('asof')!=asof or formal.get('rule_version')!=rules['version']:raise ValueError('invalid formal result')
    aa=unique(primary['rows']);hh=unique(history['rows']);ff=unique(formal['rows'])
    eligible={r['code'] for r in candidates(primary['rows'],refs,rules)}
    if set(hh)!=eligible or not set(ff)<=eligible or not eligible<=set(refs):raise ValueError('coverage mismatch')
    # All required numeric checks can be evaluated when present; an earlier
    # numerical fail remains a screening result, never a certified rejection.
    a=rules['annual'];s=rules['s'];out=[]
    for code,ref in sorted(refs.items()):
        status='NOT_EVALUABLE';reason=[];numeric='NOT_EVALUABLE';numeric_grade=None
        row=dict(code=code,formal_status=status,official_grade=None,official_pass=None,official_buy_permission=False)
        if code in ff:
            r=ff[code];row.update(r)
            numeric=r['numerical_screening']
            if numeric=='PASS':
                sc=[check(r.get('annual_ep_ev'),ge,s['ep_ev_min']),check((r.get('checks') or {}).get('annual_roic_value'),ge,s['roic_min']),check(r.get('ttm_ep_yoy'),ge,s['ttm_growth_min'])]
                # The exact ROIC is derivable from the matched annual source.
                h=hh[code];roic=h['spread']+rules['wacc']
                sc[1]=check(roic,ge,s['roic_min'])
                numeric_grade='S_EQUIVALENT' if all(x is True for x in sc) else 'A_EQUIVALENT'
            reason=r.get('missing',[])
        elif code in hh:
            h=hh[code]
            checks={'five_year_positive_increasing_ep':h.get('increasing_positive_ep'),'five_year_operating_cf':h.get('operating_cf_all_positive'),'latest_ep_growth':check(h.get('annual_ep_growth'),ge,a['latest_growth_min'])}
            result=conjunction(checks)
            numeric='FAIL' if result=='FAIL' else 'NOT_EVALUABLE'
            reason=['missing_ttm_forecast_or_verified_sources']+[k for k,v in checks.items() if v is None]
            row['annual_screening_checks']=checks
        elif code in aa:
            p=aa[code]
            if ref.get('status')!='ok' or p.get('period')!=ref.get('financial_date') or not p.get('same_archive_hash'):
                reason=['annual_reference_unaligned']
            elif not p['period'].endswith('-03-31'):
                reason=['non_march_year_end_not_covered']
            else:
                reason=['annual_numeric_gate_failed_or_missing']
                # Distinguish failure from missing values using available primary metrics.
                cur=p['current'];cap=ref.get('market_cap');debt=cur.get('debt_candidate');cash=cur.get('cash_equivalents')
                finite=lambda x:isinstance(x,(int,float)) and math.isfinite(x)
                ev=cap+debt-cash if all(finite(x) for x in (cap,debt,cash)) else None
                ep=p.get('annual_ep_candidate');spread=p.get('annual_spread_candidate')
                checks={'ep_positive':check(ep,gt,0),'stress_positive':check(p.get('annual_ep_wacc8_candidate'),gt,0),'spread':check(spread,ge,a['spread_min']),
                    'roic':check(spread+rules['wacc'] if finite(spread) else None,ge,a['roic_min']),
                    'ep_ev':check(ep/ev if finite(ep) and finite(ev) and ev>0 else None,ge,a['ep_ev_min'])}
                numeric='FAIL' if conjunction(checks)=='FAIL' else 'NOT_EVALUABLE'
                row['annual_screening_checks']=checks
        else:reason=['matched_primary_annual_source_missing']
        row.update(numerical_screening=numeric,numerical_grade=numeric_grade,source_status=ref.get('status'),remaining_evidence=reason)
        out.append(row)
    counts=dict(Counter(r['formal_status'] for r in out))
    nums=dict(Counter(r['numerical_screening'] for r in out))
    missing=counts.get('NOT_EVALUABLE',0)
    return dict(asof=asof,rule_version=rules['version'],quality='FULL_UNIVERSE_STATUS_LEDGER',coverage='FULL_UNIVERSE_ATTEMPT',
        universe=len(out),attempted=len(out),matched_primary=len(set(aa)&set(refs)),annual_candidate_count=len(hh),detailed_count=len(ff),
        evaluated=counts.get('PASS',0)+counts.get('FAIL',0),not_evaluable=missing,official_pass_count=counts.get('PASS',0) if missing==0 else None,
        confirmed_pass_count=counts.get('PASS',0),formal_counts=counts,numerical_counts=nums,
        numerical_grade_candidates=[dict(code=r['code'],grade=r['numerical_grade']) for r in out if r['numerical_grade']],
        confirmed_pass_codes=[r['code'] for r in out if r['official_pass'] is True],
        market_regime=market_regime,official_buy_permission=False,rows=out,
        note='All universe rows assigned status; missing evidence is not a formal rejection. Numerical grades are estimates, not certified grades.')

def main():
    p=argparse.ArgumentParser()
    for k in ('financial','primary','history','formal','rules','output'):p.add_argument(k)
    a=p.parse_args();root=Path(a.financial);asof=json.loads((root/'index.json').read_text())['asof']
    pp,h,f,rules=[json.loads(Path(getattr(a,k)).read_text()) for k in ('primary','history','formal','rules')]
    result=build(load(root,asof),asof,pp,h,f,rules,f.get('market_regime'))
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('EP universe result',json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
if __name__=='__main__':main()
