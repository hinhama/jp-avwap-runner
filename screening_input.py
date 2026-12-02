"""Publish a compact, auditable AVWAP input shortlist, NOT screening passes."""
import argparse
import csv
import json
import math
import hashlib
import re
from pathlib import Path
from datetime import date

def build(rows, asof):
    date.fromisoformat(asof)
    seen=set()
    counts=dict(total=0, current=0, unusable=0, above_y_s=0, above_all_provisional=0)
    candidates=[]
    for row in rows:
        code=row['code']
        if not re.fullmatch(r'[0-9A-Z]{4}',code) or code in seen:
            raise ValueError('missing or duplicate code: '+code)
        seen.add(code)
        counts['total']+=1
        try:
            close,y,s=(float(row[k]) for k in ('close_adjusted','y_avwap','s_avwap'))
            valid=(row['status']=='ok' and row['price_date']==asof and
                   float(row['stale_sessions'])==0 and
                   all(math.isfinite(x) and x>0 for x in (close,y,s)))
        except (ValueError,TypeError,KeyError):
            valid=False
        if not valid:
            counts['unusable']+=1
            continue
        counts['current']+=1
        if not close>y or not close>s:
            continue
        counts['above_y_s']+=1
        try:
            e=float(row.get('e_avwap',''))
            above_e=math.isfinite(e) and e>0 and close>e
        except (ValueError,TypeError):
            above_e=False
        counts['above_all_provisional']+=int(above_e)
        candidates.append(dict(code=code,name=row.get('name',''),close=close,
            y_avwap=y,s_avwap=s,e_avwap=row.get('e_avwap',''),
            e_source=row.get('e_source',''),above_all_provisional=above_e,
            decision='input_only'))
    if not counts['current']:
        raise ValueError('no current usable rows')
    candidates.sort(key=lambda r:r['code'])
    return dict(asof=asof,quality='INPUT_ONLY',counts=counts,
                official_pass_count=None,candidates=candidates)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('csv'); p.add_argument('index'); p.add_argument('output')
    a=p.parse_args()
    idx=json.loads(Path(a.index).read_text())
    with open(a.csv,encoding='utf-8-sig',newline='') as f:
        result=build(csv.DictReader(f),idx['price_date'])
    if result['counts']['total']!=idx['total_rows']:
        raise ValueError('index row count mismatch')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    rows=result.pop('candidates')
    result['candidate_count']=len(rows)
    result['parts']=[]
    result['part_sha256']={}
    result['part_counts']={}
    for i in range(0,len(rows),50):
        name=f'part-{i//50:03d}.json'
        batch=rows[i:i+50]
        payload=json.dumps(batch,ensure_ascii=False,allow_nan=False).encode('utf-8')
        (out/name).write_bytes(payload)
        result['part_sha256'][name]=hashlib.sha256(payload).hexdigest()
        result['part_counts'][name]=len(batch)
        result['parts'].append(name)
    (out/'index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__': main()
