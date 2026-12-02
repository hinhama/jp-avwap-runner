"""Validate the complete published screening snapshot locally, without API calls."""
import hashlib
import json
import re
from pathlib import Path

def verify(root):
    root=Path(root)
    idx=json.loads((root/'index.json').read_text(encoding='utf-8'))
    parts=idx['parts']
    if len(parts)!=len(set(parts)) or any(not re.fullmatch(r'part-[0-9]{3,}.json',p) for p in parts):
        raise ValueError('invalid part manifest')
    if set(parts)!=set(idx['part_sha256']) or set(parts)!=set(idx['part_counts']):
        raise ValueError('manifest mismatch')
    if set(parts)!={p.name for p in root.glob('part-*.json')}:
        raise ValueError('unexpected or missing parts')
    rows=[]
    for p in parts:
        raw=(root/p).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=idx['part_sha256'][p]:
            raise ValueError('checksum mismatch: '+p)
        batch=json.loads(raw)
        if not isinstance(batch,list) or len(batch)!=idx['part_counts'][p] or not 1<=len(batch)<=50:
            raise ValueError('invalid part count: '+p)
        rows.extend(batch)
    codes=[r['code'] for r in rows]
    counts=idx['counts']
    if len(codes)!=len(set(codes)) or len(rows)!=idx['candidate_count'] or len(rows)!=counts['above_y_s']:
        raise ValueError('candidate count or uniqueness mismatch')
    if counts['total']!=counts['current']+counts['unusable'] or not 0<=len(rows)<=counts['current']:
        raise ValueError('universe count mismatch')
    if sum(r['above_all_provisional'] is True for r in rows)!=counts['above_all_provisional']:
        raise ValueError('provisional count mismatch')
    if idx['quality']!='INPUT_ONLY' or idx['official_pass_count'] is not None or any(r['decision']!='input_only' for r in rows):
        raise ValueError('unexpected promotion')
    return dict(asof=idx['asof'],parts=len(parts),verified_rows=len(rows),quality='INPUT_ONLY_VERIFIED')

if __name__=='__main__':
    import sys
    print(json.dumps(verify(sys.argv[1]),ensure_ascii=False))
