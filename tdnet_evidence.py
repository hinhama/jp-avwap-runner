"""Join TDnet event evidence without treating event verification as trade eligibility."""
import json,csv
from pathlib import Path

def load(index_path,csv_path):
    idx=json.loads(Path(index_path).read_text(encoding='utf-8'))
    with open(csv_path,encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    expected=idx['avwap_counts']
    counts={}
    lookup={}
    for row in rows:
        code=row['code']; grade=row['event_grade']
        if not code or code in lookup or grade not in ('E1_EVENT','E2','E3','UNMATCHED'):
            raise ValueError('invalid TDnet verification row')
        lookup[code]=row
        counts[grade]=counts.get(grade,0)+1
    if counts!={k:v for k,v in expected.items() if v}:
        raise ValueError('TDnet count mismatch')
    return idx,lookup

def match(row,lookup,asof):
    v=lookup.get(row['code'])
    if not v or row.get('price_date')!=asof or v.get('price_date')!=asof:
        return dict(event_grade='UNMATCHED',event_verified=False,reason='missing or stale session')
    anchor=row.get('e_anchor')
    if not isinstance(anchor,str) or not anchor or anchor!=v.get('e_anchor'):
        return dict(event_grade='UNMATCHED',event_verified=False,reason='anchor mismatch')
    grade=v['event_grade']
    return dict(event_grade=grade,event_verified=grade=='E1_EVENT',
                official_time=v.get('official_time'),latest_release_verified=False,
                trade_eligible=False)

def apply(evidence,event):
    evidence['tdnet_event']=event
    if 'e' in evidence.get('values',{}):
        evidence['values']['e']['event_verified']=event['event_verified']
    return evidence
