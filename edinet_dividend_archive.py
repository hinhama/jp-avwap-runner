"""Rolling candidate archive: retain original publication dates and quarantine conflicting documents."""
import argparse,json,hashlib,re
from pathlib import Path
from datetime import date,datetime

def load(root):
    root=Path(root)
    meta=json.loads((root/'dividend_index.json').read_text())
    data=json.loads((root/'dividend_by_code.json').read_text())
    if meta.get('quality')!='CANDIDATE_ONLY' or meta.get('official_pass_count') is not None: raise ValueError('invalid quality')
    if meta.get('source_coverage') not in ('FULL_ELIGIBLE_ATTEMPT','ROLLING_FULL_MONTHS'): raise ValueError('not full collection')
    if sum(map(len,data.values()))!=meta.get('indexed'): raise ValueError('count mismatch')
    for code,records in data.items():
        if not re.fullmatch(r'[0-9A-Z]{4}',code): raise ValueError('invalid code')
        for r in records:
            if r.get('verified') is not False or r.get('quality')!='ANNUAL_CANDIDATE_ONLY' or not re.fullmatch(r'[0-9a-f]{64}',r.get('sha256','')): raise ValueError('invalid filing')
            p=date.fromisoformat(r['period_end']); s=datetime.fromisoformat(r['submitted_jst'])
            if s.tzinfo or p>s.date(): raise ValueError('invalid dates')
    return meta,data

def merge(sources):
    seen={}; conflicts=set(); months=set()
    for meta,data in sources:
        conflicts.update(meta.get('conflicting_document_ids',[]))
        for code,records in data.items():
            for r in records:
                doc=r['doc_id']; months.add(r['submitted_jst'][:7])
                if doc not in seen:
                    seen[doc]=(code,r)
                    continue
                old_code,old=seen[doc]
                # Same immutable document may be re-extracted with extra fields.
                # Merge additive fields only; never overwrite conflicting evidence.
                if old_code!=code or old.get('sha256')!=r.get('sha256') or any(old[k]!=r[k] for k in old.keys() & r.keys()):
                    conflicts.add(doc)
                else: seen[doc]=(code,{**old,**r})
        months.update(meta.get('filing_months',[]))
    out={}
    for doc,(code,r) in sorted(seen.items()):
        if doc not in conflicts:out.setdefault(code,[]).append(r)
    for records in out.values(): records.sort(key=lambda r:(r['period_end'],r['submitted_jst'],r['doc_id']))
    return dict(quality='CANDIDATE_ONLY',source_coverage='ROLLING_FULL_MONTHS',official_pass_count=None,
                indexed=sum(map(len,out.values())),codes=len(out),filing_months=sorted(months),conflicting_document_ids=sorted(conflicts)),out

def main():
    p=argparse.ArgumentParser();p.add_argument('roots',nargs='+');p.add_argument('--output',required=True);a=p.parse_args()
    meta,data=merge([load(x) for x in a.roots])
    if not data:raise ValueError('empty archive')
    root=Path(a.output);root.mkdir(parents=True,exist_ok=True)
    (root/'dividend_index.json').write_text(json.dumps(meta,indent=2))
    (root/'dividend_by_code.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False))
    print('EDINET rolling archive',meta)
if __name__=='__main__': main()
