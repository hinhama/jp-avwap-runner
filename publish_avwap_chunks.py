"""Build the public AVWAP CSV, chunks and index as one validated publication."""
import argparse,csv,hashlib,json,re,shutil
from pathlib import Path

def publish(source,dest,day,min_rows=3000):
    source,dest=Path(source),Path(dest)
    with source.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
    required={"code","status","price_date","asof_jst"}
    if not fields or not required.issubset(fields):raise ValueError("CSV schema")
    codes=[r["code"] for r in rows]
    if len(rows)<min_rows or len(set(codes))!=len(rows) or any(not re.fullmatch("[0-9A-Z]{4}",c) for c in codes):
        raise ValueError("universe count or codes")
    if any(r["asof_jst"]!=day or r["price_date"]>day for r in rows):
        raise ValueError("mixed or future sessions")
    if sum(r["status"]=="ok" and r["price_date"]==day for r in rows)<.95*len(rows):
        raise ValueError("insufficient target-session coverage")
    index=dest/"avwap_index.json"
    if index.exists() and json.loads(index.read_text()).get("price_date","")>day:
        raise ValueError("refuse overwrite of newer public session")
    dest.mkdir(parents=True,exist_ok=True)
    chunks=dest/"chunks";chunks.mkdir(exist_ok=True)
    groups={}
    for row in rows:groups.setdefault(row["code"][:2],[]).append(row)
    for p in chunks.glob("*.csv"):p.unlink()
    for key,group in sorted(groups.items()):
        with (chunks/(key+".csv")).open("w",encoding="utf-8",newline="") as f:
            wr=csv.DictWriter(f,fieldnames=fields);wr.writeheader();wr.writerows(group)
    target=dest/"avwap_market_latest.csv"
    shutil.copyfile(source,target)
    # Preserve the format of the existing public repository's split workflow.
    idx=dict(source="data/avwap_market_latest.csv",total_rows=len(rows),
        asof_jst=day,price_date=day,
        chunks={k:dict(path="data/chunks/"+k+".csv",count=len(v)) for k,v in sorted(groups.items())})
    index.write_text(json.dumps(idx,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    receipt=dict(version="AVWAP_ATOMIC_PUBLICATION_V1",price_date=day,total_rows=len(rows),
        source_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        chunk_sha256={k:hashlib.sha256((chunks/(k+".csv")).read_bytes()).hexdigest() for k in sorted(groups)})
    (dest/"avwap_publication.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("Prepared atomic publication",day,len(rows),len(groups))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source");p.add_argument("dest");p.add_argument("day");a=p.parse_args()
    publish(a.source,a.dest,a.day)
