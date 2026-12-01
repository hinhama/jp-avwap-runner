"""Point-in-time annual fact ledger. Never infer missing debt as zero."""
import json,sqlite3,argparse,datetime as dt
from pathlib import Path
def ingest(db,rows):
    db.execute("""CREATE TABLE IF NOT EXISTS filings(doc_id TEXT PRIMARY KEY, code TEXT NOT NULL, period_end TEXT NOT NULL, published TEXT NOT NULL, payload TEXT NOT NULL)""")
    for row in rows:
        if row.get('status')!='facts_found':continue
        r=row['report']
        if r.get('docTypeCode')!='120':continue
        code=r['secCode']; published=r['submitDateTime']; dt.datetime.fromisoformat(published)
        dt.date.fromisoformat(r['periodEnd'])
        payload=json.dumps({k:v for k,v in row.items() if k!='retrieved_at'},ensure_ascii=False,sort_keys=True)
        old=db.execute('SELECT payload FROM filings WHERE doc_id=?',(r['docID'],)).fetchone()
        if old and json.loads(old[0])!=json.loads(payload):raise ValueError('immutable filing conflict')
        db.execute('INSERT OR IGNORE INTO filings VALUES(?,?,?,?,?)',(r['docID'],code,r['periodEnd'],published,payload))
    db.commit()
def asof(db,code,cutoff):
    # EDINET timestamps are JST. Require a full local timestamp, not a date.
    t=dt.datetime.fromisoformat(cutoff)
    if 'T' not in cutoff and ' ' not in cutoff:raise ValueError('timestamp required')
    if t.tzinfo is not None:raise ValueError('use naive JST timestamp')
    rows=db.execute('SELECT payload FROM filings WHERE code=? AND replace(published,\'T\',\' \')<=? ORDER BY period_end,published,doc_id',(code,t.isoformat(sep=' '))).fetchall()
    return [json.loads(r[0]) for r in rows]
def main():
    p=argparse.ArgumentParser();p.add_argument('--input',default='edinet_history/facts_pilot.json');p.add_argument('--db',default='edinet_history/filings.sqlite');a=p.parse_args()
    with sqlite3.connect(a.db) as db:
        ingest(db,json.loads(Path(a.input).read_text()))
        n=db.execute('SELECT count(*) FROM filings').fetchone()[0]
        print('immutable original annual filings:',n)
        if not n:raise SystemExit('empty ledger')
if __name__=='__main__':main()
