"""Conservative historical fact quality audit; no automatic EP promotion."""
import json,math
from pathlib import Path
from collections import Counter
from edinet_history_facts import TAGS,DEBT
def audit(facts,period='CurrentYear'):
    def value(tags,suffix):
        v=set()
        for f in facts:
            if f['element'] in tags and f['context']==period+suffix:
                try:x=float(f['value'])
                except (ValueError,TypeError):return None
                if not math.isfinite(x):return None
                v.add(x)
        return next(iter(v)) if len(v)==1 else None
    a={k:value(tags,'Duration' if k in ('op','cf') else 'Instant') for k,tags in TAGS.items()}
    left=None if any(a[k] is None for k in ('net_assets','minority','options')) else a['net_assets']-a['minority']-a['options']
    right=None if any(a[k] is None for k in ('shareholders','oci')) else a['shareholders']+a['oci']
    if left is not None and right is not None:
        eq_status='reconciled' if abs(left-right)<=max(1,abs(left)*.001) else 'conflict'
    elif a['equity'] is not None: eq_status='direct_ifrs'
    else: eq_status='incomplete'
    parts={t:value({t},'Instant') for t in sorted(DEBT)}
    observed={k:v for k,v in parts.items() if v is not None}
    return dict(period=period,fields=a,equity_left=left,equity_right=right,equity_status=eq_status,debt_components=observed,debt_candidate=sum(observed.values()) if observed and all(v>=0 for v in observed.values()) else None,debt_status='unverified_components',ep_eligible=False)
def main():
    p=Path('edinet_history'); rows=json.loads((p/'facts_pilot.json').read_text())
    out=[dict(docID=r['report']['docID'],code=r['report']['secCode'],audit=[audit(r['facts'],period) for period in ('CurrentYear','Prior1Year')]) for r in rows if r['status']=='facts_found']
    (p/'quality_audit.json').write_text(json.dumps(dict(rows=out,equity_counts=dict(Counter(a['equity_status'] for r in out for a in r['audit'])),official_ep_count=0),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
