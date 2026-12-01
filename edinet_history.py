"""Collect historical EDINET annual report metadata, preserving publication timestamps.
Pilot only: no financial fact extraction or historical universe reconstruction.
"""
import argparse,datetime as dt,json,os,time
from pathlib import Path
import requests
def main():
    p=argparse.ArgumentParser();p.add_argument('--start',required=True);p.add_argument('--end',required=True);a=p.parse_args()
    start,end=map(dt.date.fromisoformat,(a.start,a.end))
    if not 0<=(end-start).days<=366:raise ValueError('pilot range limited to 367 days')
    key=os.environ['EDINET_API_KEY']; session=requests.Session(); rows={}; errors={}
    day=start
    while day<=end:
        try:
            response=session.get('https://api.edinet-fsa.go.jp/api/v2/documents.json',params={'date':str(day),'type':2,'Subscription-Key':key},timeout=30)
            response.raise_for_status(); obj=response.json()
            if str(obj.get('metadata',{}).get('status'))!='200' or not isinstance(obj.get('results'),list):raise ValueError('invalid EDINET response')
            for r in obj['results']:
                if r.get('docTypeCode') not in ('120','130') or not r.get('secCode'):continue
                fields=['docID','edinetCode','secCode','filerName','periodStart','periodEnd','submitDateTime','docTypeCode','parentDocID','withdrawalStatus','docInfoEditStatus','disclosureStatus','xbrlFlag','csvFlag']
                rows[r['docID']]={k:r.get(k) for k in fields}
        except Exception as e:errors[str(day)]=type(e).__name__
        day+=dt.timedelta(days=1);time.sleep(.5)
    out=Path('edinet_history');out.mkdir(exist_ok=True)
    (out/'reports.json').write_text(json.dumps(list(rows.values()),ensure_ascii=False,indent=2))
    (out/'summary.json').write_text(json.dumps(dict(start=str(start),end=str(end),reports=len(rows),errors=errors,quality='PARTIAL' if errors else 'METADATA_ONLY'),indent=2))
    if errors:raise SystemExit('Incomplete metadata collection')
if __name__=='__main__':main()
