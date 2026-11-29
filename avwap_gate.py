"""Conservative AVWAP gate; unverified earnings never pass."""
import csv,json,math
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
BASE=Path('market_merged')
SOURCE=BASE/'avwap_market_quality.csv'
FIELDS='code name price_date close_adjusted y_gap_pct e_gap_pct s_gap_pct e_source disclosure_verified quality_flags screen_status avwap_grade avwap_gate nikkei_regime final_trade_permission reason'.split()
def number(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError): return None

def classify(r):
    if r.get('status')!='ok': return 'HOLD','HOLD','calculation_error'
    if r.get('screen_status')=='HOLD': return 'HOLD','HOLD',r.get('quality_flags') or 'data_incomplete'
    gaps=[number(r.get(k+'_gap_pct')) for k in ('y','e','s')]
    if any(v is None for v in gaps): return 'HOLD','HOLD','missing_avwap_gap'
    n=sum(v>0 for v in gaps)
    grade='A+' if min(gaps)>=3 else 'A' if n==3 else 'B' if n==2 else 'C'
    if n<=1: return grade,'AVOID_NEW_BUY','weak_avwap_position'
    if r.get('disclosure_verified')!='YES' or r.get('e_source')!='tdnet_verified_manual':
        return grade,'WATCH','earnings_disclosure_unverified;grade_provisional'
    return grade, 'PASS_PRELIMINARY' if n==3 else 'WATCH','earnings_disclosure_verified;other_checks_required'

def main():
    with SOURCE.open(encoding='utf-8-sig',newline='') as f: source=list(csv.DictReader(f))
    if not source: raise SystemExit('No quality rows')
    output=[]
    for r in source:
        grade,gate,reason=classify(r)
        row={k:r.get(k,'') for k in FIELDS}
        row.update(avwap_grade=grade,avwap_gate=gate,nikkei_regime='NOT_EVALUATED',final_trade_permission='NOT_AUTHORIZED',reason=reason)
        output.append(row)
    for name,rows in [('avwap_common_gate.csv',output),('avwap_common_pass.csv',[r for r in output if r['avwap_gate']=='PASS_PRELIMINARY']),('avwap_common_watch.csv',[r for r in output if r['avwap_gate']=='WATCH'])]:
        with (BASE/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    counts=dict(Counter(r['avwap_gate'] for r in output))
    (BASE/'avwap_gate_summary.json').write_text(json.dumps({'asof_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),'total':len(output),'gate_counts':counts,'notes':'Unverified E anchors cannot pass. Manual verification label is inherited, not independently audited. No trade authorized.'},ensure_ascii=False,indent=2),encoding='utf-8')
    print('AVWAP common gate:',len(output),counts,flush=True)
if __name__=='__main__': main()
