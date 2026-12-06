"""Review packets from actual dated source candidates. Never certify forecast scope automatically."""
import argparse,json,math
from pathlib import Path
from collections import Counter

def packet(row):
    c=row.get('evidence_candidates') or {}
    items=[]
    for r in c.get('component_candidates') or []:
        try:
            a,b,t=[float(r[k]) for k in ('ordinary_dps_candidate','special_dps_candidate','total_dps_candidate')]
            if not all(math.isfinite(x) for x in (a,b,t)) or a<0 or b<=0 or not math.isclose(a+b,t,abs_tol=1e-8): continue
            if r.get('verified') is not False: continue
            items.append({k:r.get(k) for k in ('source','document','source_date','scope','ordinary_dps_candidate','special_dps_candidate','total_dps_candidate','text','page','element','context')})
        except (KeyError,ValueError,TypeError):continue
    annual=(c.get('annual_candidate') or {})
    return dict(code=row['code'],name=row.get('name',''),asof=None,
        latest_observed_tdnet=c.get('latest_observed_tdnet'),fiscal_end_candidate=c.get('fiscal_end_candidate'),
        forecast_total_dps_candidate=c.get('forecast_total_dps_candidate'),prior_total_dps_candidate=c.get('prior_total_dps_candidate'),
        policy_kinds=c.get('policy_kinds',[]),annual_document=annual.get('doc_id'),annual_period=annual.get('period_end'),
        component_candidates=items,annual_components=sum(r['scope']=='annual_candidate' for r in items),
        decision='MANUAL_SOURCE_REVIEW' if items else 'ORDINARY_DPS_UNRESOLVED',official_pass=None)

def run(full,review,out):
    full=Path(full); review=Path(review); out=Path(out)
    idx=json.loads((full/'index.json').read_text()); rows=json.loads((full/'all.json').read_text())
    pri=json.loads((review/'priority_review.json').read_text()); r_idx=json.loads((review/'index.json').read_text())
    if idx.get('coverage')!='FULL_ATTEMPT' or idx.get('asof')!=r_idx.get('asof') or len(rows)!=idx.get('universe') or r_idx.get('attempted')!=len(rows):raise ValueError('snapshot mismatch')
    by={r['code']:r for r in rows}
    if len(by)!=len(rows) or len({r['code'] for r in pri})!=len(pri):raise ValueError('duplicate code')
    packets=[dict(packet(by[r['code']]),asof=idx['asof']) for r in pri]
    packets.sort(key=lambda r:(-r['annual_components'],-len(r['component_candidates']),r['code']))
    summary=dict(asof=idx['asof'],priority=len(packets),decisions=dict(Counter(r['decision'] for r in packets)),annual_component_codes=sum(r['annual_components']>0 for r in packets),official_pass_count=None)
    out.mkdir(parents=True,exist_ok=True)
    (out/'ordinary_review_packets.json').write_text(json.dumps(packets,ensure_ascii=False,indent=2,allow_nan=False))
    (out/'ordinary_review_summary.json').write_text(json.dumps(summary,indent=2))
    print('Ordinary review summary',summary)
    # Only codes and scope, not long company text, in public logs.
    print('Annual component review codes',[r['code'] for r in packets if r['annual_components']])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('full');p.add_argument('review');p.add_argument('out');a=p.parse_args();run(a.full,a.review,a.out)
