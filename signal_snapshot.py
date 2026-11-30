"""Immutable daily signal snapshots; no synthetic signals."""
import argparse,json,math
from pathlib import Path
from datetime import date
def save(root, day, rows):
    date.fromisoformat(day)
    seen=set()
    for r in rows:
        if r['signal_date']!=day or not r['id'] or r['id'] in seen: raise ValueError('invalid signal identity')
        seen.add(r['id'])
        if not isinstance(r['methods'],list) or not r['methods'] or r['regime'] not in ('A','B','C'): raise ValueError('invalid classification')
        if not all(math.isfinite(float(r[k])) for k in ('limit','stop','target')) or not 0<float(r['stop'])<float(r['limit'])<float(r['target']): raise ValueError('invalid levels')
    p=Path(root)/f'{day}.json'; p.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(sorted(rows,key=lambda r:r['id']),ensure_ascii=False,sort_keys=True,indent=2)+'\n'
    if p.exists():
        if p.read_text()!=data: raise ValueError('snapshot already frozen')
    else:
        with p.open('x') as f:f.write(data)
    return p
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('day');p.add_argument('input');p.add_argument('--root',default='data/signals');a=p.parse_args()
    print(save(a.root,a.day,json.loads(Path(a.input).read_text())))
