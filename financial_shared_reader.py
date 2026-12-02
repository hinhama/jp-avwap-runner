"""Validate shared financial manifest before joining a same-session technical snapshot."""
import json,hashlib,io,re
from pathlib import Path
import pandas as pd

def load(root,asof):
    root=Path(root)
    idx=json.loads((root/'index.json').read_text(encoding='utf-8'))
    if idx['asof']!=asof or idx['quality']!='ANNUAL_PROXY_ONLY': raise ValueError('stale or unsupported financial data')
    frames=[]; names=set()
    for part in idx['parts']:
        name=part['path']
        if not re.fullmatch(r'part-[0-9A-Z]{2}\.csv',name) or name in names: raise ValueError('invalid part name')
        names.add(name)
        raw=(root/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=part['sha256']: raise ValueError('financial hash mismatch')
        a=pd.read_csv(io.BytesIO(raw),dtype={'code':str})
        if len(a)!=part['count'] or not a.code.str.fullmatch('[0-9A-Z]{4}').all() or not a.code.str.startswith(name[5:7]).all():
            raise ValueError(f'financial part mismatch: {name}, rows={len(a)}, expected={part["count"]}, invalid_codes={a.loc[~a.code.str.fullmatch("[0-9A-Z]{4}", na=False) | ~a.code.str.startswith(name[5:7], na=False), "code"].tolist()[:20]}')
        frames.append(a)
    if not frames: raise ValueError('empty financial manifest')
    a=pd.concat(frames,ignore_index=True)
    if len(a)!=idx['universe'] or a.code.duplicated().any() or a.status.value_counts().to_dict()!=idx['statuses']:
        raise ValueError('financial totals mismatch')
    return a.set_index('code').to_dict('index')
