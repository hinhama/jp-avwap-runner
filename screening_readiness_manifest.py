"""Notification handoff: data readiness is not a formal pass or trade authorization."""
import argparse,json
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import exchange_calendars as xc
JST=ZoneInfo('Asia/Tokyo')

def expected_session(now):
    local=now.astimezone(JST)
    cal=xc.get_calendar('XTKS')
    day=local.date()
    if local.hour<16:day-=timedelta(days=1)
    return str(cal.date_to_session(str(day),direction='previous').date())

def load(root,path):
    try:return json.loads((Path(root)/path).read_text())
    except (OSError,ValueError):return {}

def build(root,asof):
    t=load(root,'technical_diagnostics/index.json')
    d=load(root,'dividend_diagnostics/index.json')
    f=load(root,'shared_financial/index.json')
    receipt=load(root,'analyst/latest_run.json'); a=receipt.get('summary',{})
    sources={'technical':t,'dividend':d,'financial':f,'analyst':a}
    valid={}
    for k,s in sources.items():
        ok=s.get('asof')==asof and isinstance(s.get('universe'),int) and s['universe']>0 and s.get('official_pass_count','missing') is None
        if k in ('technical','dividend'):
            ok=ok and s.get('quality')=='DIAGNOSTIC_ONLY' and s.get('coverage')=='FULL_ATTEMPT' and s.get('attempted')==s.get('universe') and not s.get('provider_outage',True)
            ok=ok and isinstance(s.get('usable'),int) and s['usable']>0 and s['usable']+s.get('unavailable',-1)==s['universe']
        elif k=='financial':
            ok=ok and s.get('quality')=='ANNUAL_PROXY_ONLY' and sum(s.get('statuses',{}).values())==s.get('universe')
        else:
            ok=ok and s.get('quality')=='DIAGNOSTIC_ONLY' and s.get('coverage')=='ELIGIBLE_ATTEMPT' and s.get('eligible')==s.get('attempted') and 0<s.get('eligible',0)<=s.get('universe',0) and receipt.get('collector')=='success'
        valid[k]=bool(ok)
    universes={s['universe'] for k,s in sources.items() if valid[k]}
    consistent=len(universes)==1
    if not consistent:valid={k:False for k in valid}
    market=t.get('market',{}).get('hysteresis',{})
    regime=market.get('research_grade') if valid['technical'] and market.get('asof')==asof and market.get('research_grade') in ('A','B','C') else None
    methods={}
    def put(name,deps,observed,blockers):
        ready=all(valid[k] for k in deps)
        methods[name]=dict(data_status='FULL_RESEARCH_INPUT' if ready else 'INPUT_NOT_READY',sources=deps,
            research_observations=observed if ready else None,formal_status='NOT_EVALUABLE',official_pass_count=None,
            blockers=blockers+([] if ready else ['missing_stale_or_partial_source']))
    put('Pattern-0',['technical'],{'usable':t.get('pattern_usable'),'p5_research':t.get('categories',{}).get('p5_research')},['formal_geometry_and_score','verified_E_AVWAP','formal_market_gate'])
    put('2W',['technical','financial'],{'usable':t.get('two_week_usable'),'watch':t.get('two_week_watch')},['verified_fundamental_safety','catalyst_3_to_15_sessions','support_recovery','session_VWAP'])
    put('Fujiko4',['technical'],{'usable':t.get('fujiko_usable'),'watch':t.get('fujiko_watch'),'fresh':t.get('fujiko_fresh')},['formal_RSR_RSM','formal_phase_and_ignition_rules'])
    put('Kabu-oji',['technical','financial'],{'usable':t.get('kabuoji_usable'),'overlap':t.get('kabuoji_fujiko_overlap')},['business_location','formal_financial_and_technical_scores','mandatory_gates'])
    put('EP',['financial'],{'annual_proxy_ok':f.get('statuses',{}).get('ok')},['verified_debt_and_capital','point_in_time_TTM','formal_EP_grade'])
    ep=load(root,'ep_formal/latest.json')
    if ep.get('rule_version')=='EP_HUNTER_V1' and ep.get('asof')==asof and ep.get('quality')=='FORMAL_RULE_PARTIAL_COVERAGE' and ep.get('coverage')=='PRIORITY_COHORT_ONLY' and ep.get('official_pass_count','missing') is None:
        rows=ep.get('rows',[])
        if isinstance(rows,list) and len(rows)==ep.get('selected') and len({r.get('code') for r in rows})==len(rows) and all(r.get('formal_status') in ('PASS','FAIL','NOT_EVALUABLE') for r in rows):
            counts={k:sum(r['formal_status']==k for r in rows) for k in ('PASS','FAIL','NOT_EVALUABLE')}
            if counts['PASS']==ep.get('cohort_pass_count') and counts['NOT_EVALUABLE']==ep.get('cohort_not_evaluable') and counts['PASS']+counts['FAIL']==ep.get('evaluated'):
                methods['EP'].update(rule_version=ep['rule_version'],formal_status='PARTIAL_COVERAGE',formal_cohort=dict(selected=len(rows),evaluated=ep['evaluated'],passed=counts['PASS'],not_evaluable=counts['NOT_EVALUABLE'],passed_codes=[r['code'] for r in rows if r['formal_status']=='PASS'],market_regime=ep.get('market_regime')),
                    blockers=['whole_market_formal_coverage']+sorted({x for r in rows for x in r.get('missing',[])}))
    put('HighDividend',['dividend','technical'],{'usable':d.get('usable'),'watch':d.get('watch_count'),'verified_evidence':d.get('verified_evidence_rows')},['verified_ordinary_DPS_and_history','verified_dividend_safety','formal_market_gate'])
    put('AnalystHunter',['analyst'],{'eligible':a.get('eligible'),'basic_gate':a.get('basic_gate'),'consensus_usable':a.get('consensus_usable'),'revision_1m':a.get('field_coverage',{}).get('target_revision_1m'),'revision_3m':a.get('field_coverage',{}).get('target_revision_3m')},['verified_target_revision_history','verified_share_basis','formal_fundamental_and_technical_score'])
    return dict(asof=asof,quality='NOTIFICATION_RESEARCH_READINESS_ONLY',sources={k:dict(asof=s.get('asof'),universe=s.get('universe'),valid=valid[k]) for k,s in sources.items()},
        research_regime=regime,official_regime=None,methods=methods,official_pass_count=None,formal_buy_permission=None,
        research_inputs_ready=sum(m['data_status']=='FULL_RESEARCH_INPUT' for m in methods.values()),
        formal_methods_ready=0,notes='Missing evidence is not zero passes. Published full indices preferred over pilot receipts. Analyst receipt must itself be full; a pilot is rejected.')

def dividend_handoff_session(root, expected, run_id=None, run_sha=None, repair=False):
    idx=load(root,'dividend_diagnostics/index.json')
    receipt=load(root,'dividend_diagnostics/published_run.json')
    existing=load(root,'screening_readiness/latest.json')
    if not all(isinstance(x,dict) for x in (idx,receipt,existing)):
        return None
    if receipt.get('collector')!='success' or receipt.get('publish')!='success' or receipt.get('summary')!=idx:
        return None
    session=idx.get('asof')
    if not isinstance(session,str):
        return None
    if not receipt.get('run_id') or not receipt.get('sha'):
        return None
    if repair:
        # A code push may repair only the already published session, never
        # promote an older upstream publication to today's readiness.
        if session>expected or existing.get('asof')!=session or existing.get('sources',{}).get('dividend',{}).get('valid') is not False:
            return None
    elif (not run_id or not run_sha or str(receipt.get('run_id'))!=str(run_id)
          or receipt.get('sha')!=run_sha or session!=expected or existing.get('asof','')>session):
        return None
    candidate=build(root,session)
    if not candidate['sources']['dividend']['valid']:
        return None
    if repair and any(v.get('valid') is True and not candidate['sources'].get(k,{}).get('valid')
                      for k,v in existing.get('sources',{}).items()):
        return None
    return session


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='data');p.add_argument('--output',required=True);p.add_argument('--asof');p.add_argument('--dividend-run-id');p.add_argument('--dividend-run-sha');p.add_argument('--repair-current-manifest',action='store_true');a=p.parse_args()
    asof=a.asof or expected_session(datetime.now(JST))
    if a.dividend_run_id is not None or a.dividend_run_sha is not None or a.repair_current_manifest:
        asof=dividend_handoff_session(a.root,asof,a.dividend_run_id,a.dividend_run_sha,a.repair_current_manifest)
        if asof is None:
            print('No eligible full dividend publication; readiness unchanged')
            return
    result=build(a.root,asof)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    print('Screening readiness',json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
