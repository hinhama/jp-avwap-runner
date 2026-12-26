"""Pinned public AVWAP and private TDnet cross-check for final watch candidates.
No official anchor certification or buy permission.
"""
import argparse,csv,hashlib,json,math,re,sys
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError,URLError
from http.client import IncompleteRead
from time import sleep
from io import StringIO

VERSION="CANDIDATE_AVWAP_AUDIT_V1"

class SnapshotNotReady(ValueError):
    """Independently published inputs are temporarily out of sync."""

TRANSIENT_HTTP={408,429,500,502,503,504}

def fetch_public(public_sha,path,attempts=3):
    """Retry transient transport errors for the same immutable public object."""
    url="https://raw.githubusercontent.com/hinhama/jp-avwap-data/"+public_sha+"/"+path
    for attempt in range(attempts):
        try:
            with urlopen(url,timeout=30) as f:
                return f.read().decode("utf-8-sig")
        except HTTPError as exc:
            if exc.code not in TRANSIENT_HTTP:
                raise
            failure=exc
        except (URLError,TimeoutError,ConnectionError,IncompleteRead) as exc:
            failure=exc
        if attempt+1<attempts:
            sleep(2**attempt)
    # The workflow retries a fresh coherent snapshot using its bounded
    # EX_TEMPFAIL protocol; schema/count errors remain hard failures.
    raise SnapshotNotReady("public transport temporarily unavailable: "+path+
                           " ("+type(failure).__name__+")") from failure

def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def csv_rows(body):
    rows=list(csv.DictReader(StringIO(body.lstrip("\ufeff"))))
    if not rows or any(not re.fullmatch("[0-9A-Z]{4}",r.get("code","")) for r in rows):
        raise ValueError("invalid CSV codes")
    if len({r["code"] for r in rows})!=len(rows):raise ValueError("duplicate CSV codes")
    return {r["code"]:r for r in rows}
def positive(x):
    try:
        v=float(x)
        return v if math.isfinite(v) and v>0 else None
    except (ValueError,TypeError):return None
def same(a,b):
    a,b=positive(a),positive(b)
    return a is not None and b is not None and math.isclose(a,b,rel_tol=1e-8,abs_tol=.0001)
def row_audit(candidate,raw,td,technical,asof):
    out=dict(code=candidate["code"],name=candidate.get("name"),status="HOLD",buy_permission=False,
        official_grade=None,latest_release_verified=False,trade_eligible=False)
    if not raw or raw.get("status")!="ok" or raw.get("price_date")!=asof or raw.get("stale_sessions")!="0":
        return dict(out,reason="missing_stale_or_invalid_public_row")
    if not same(candidate.get("close"),raw.get("close_adjusted")):
        return dict(out,reason="candidate_public_close_mismatch")
    if raw.get("data_basis")!="auto_adjusted_daily_typical_price_volume":
        return dict(out,reason="unexpected_price_basis")
    values={k:positive(raw.get(k+"_avwap")) for k in "yes"}
    if any(v is None for v in values.values()):
        return dict(out,reason="missing_AVWAP_value",values=values)
    close=float(raw["close_adjusted"])
    out.update(close=close,values=values,gap_pct={k:100*(close/v-1) for k,v in values.items()},
        anchors={k:raw.get(k+"_anchor") for k in "yes"},e_source=raw.get("e_source"),
        e_event_grade=None,event_match=False,above_count=sum(close>v for v in values.values()),
        price_basis=raw["data_basis"],status="POSITION_ALIGNED")
    if td and td.get("price_date")==asof and raw.get("e_anchor") and td.get("e_anchor")==raw.get("e_anchor") and td.get("event_grade") in ("E1_EVENT","E2","E3","UNMATCHED") and td.get("decision")=="watch_only":
        out.update(event_match=True,e_event_grade=td["event_grade"],official_time=td.get("official_time"),status="POSITION_EVENT_ALIGNED")
    if technical and technical.get("status")=="ok" and same(technical.get("close"),close):
        av=technical.get("avwap") or {};tv=av.get("values") or {}
        aligned=all(same((tv.get(k) or {}).get("value"),v) for k,v in values.items())
        if aligned:
            out["technical_position_match"]=True
            out["history_research"]={k:{field:(tv[k]).get(field) for field in ("slope5","retest_long","quality","history_quality","history_reason")} for k in values}
            # Only reproduce a research label if endpoint and event grade agree.
            if out["event_match"] and (av.get("tdnet_event") or {}).get("event_grade")==out["e_event_grade"]:
                out["research_grade"]=av.get("grade")
        else:out["technical_position_match"]=False
    return out

def collect(root,public_sha,fetch):
    root=Path(root);f=read(root/"final_candidates/latest.json");m=read(root/"multi_screen/latest.json")
    asof=f["asof"]
    if m["asof"]!=asof or m["regime"]!=f["regime"] or f["input_count"]!=sum(r["operational_count"]>=2 for r in m["rows"]):
        raise SnapshotNotReady("final/multi mismatch")
    candidates=f["rows"];codes=[r["code"] for r in candidates]
    if len(codes)!=f["watch_count"] or len(set(codes))!=len(codes):raise ValueError("candidate count mismatch")
    idx=json.loads(fetch("data/avwap_index.json"))
    if idx["price_date"]!=asof:raise SnapshotNotReady("public AVWAP session mismatch")
    if sum(v["count"] for v in idx["chunks"].values())!=idx["total_rows"]:raise ValueError("public index count mismatch")
    tech=read(root/"technical_diagnostics/index.json");tdidx=read(root/"tdnet/index.json")
    if tech["asof"]!=asof or tech.get("tdnet_run_id")!=tdidx["run_id"]:raise SnapshotNotReady("technical/TDnet run mismatch")
    td=csv_rows((root/"tdnet/avwap_verification.csv").read_text(encoding="utf-8-sig"))
    if len(td)!=idx["total_rows"]:raise ValueError("TDnet universe count mismatch")
    tr={}
    for p in tech["parts"]:
        for row in read(root/"technical_diagnostics"/p):
            if row["code"] in codes:
                if row["code"] in tr:raise ValueError("duplicate technical row")
                tr[row["code"]]=row
    rows={};chunks={}
    for k in sorted({c[:2].upper() for c in codes}):
        meta=idx["chunks"][k];path=meta["path"]
        if path!="data/chunks/"+k+".csv":raise ValueError("unexpected chunk path")
        batch=csv_rows(fetch(path))
        if len(batch)!=meta["count"] or any(c[:2]!=k for c in batch):raise ValueError("chunk count/prefix mismatch")
        chunks[k]=len(batch);rows.update(batch)
    result=[row_audit(c,rows.get(c["code"]),td.get(c["code"]),tr.get(c["code"]),asof) for c in candidates]
    return dict(version=VERSION,asof=asof,regime=f["regime"],public_sha=public_sha,public_total=idx["total_rows"],
        chunks_total=len(idx["chunks"]),chunks_fetched=len(chunks),public_rows_fetched=len(rows),chunk_counts=chunks,
        tdnet_run_id=tdidx["run_id"],attempted=len(result),position_aligned=sum(r["status"]!="HOLD" for r in result),
        event_aligned=sum(r.get("event_match",False) for r in result),
        technical_aligned=sum(r.get("technical_position_match",False) for r in result),
        official_anchor_verified=0,buy_permission=False,rows=result,
        limitations=["Candidate-only audit, not full universe retrieval.","E1_EVENT confirms listed event only; no latest release or anchor certification.","Adjusted prices and reconstructed slopes are research only."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--public-sha",required=True);p.add_argument("--output",required=True);p.add_argument("--root",default="data");a=p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}",a.public_sha):raise ValueError("invalid public revision")
    def fetch(path):
        return fetch_public(a.public_sha,path)
    try:
        x=collect(a.root,a.public_sha,fetch)
    except SnapshotNotReady as ex:
        # EX_TEMPFAIL: caller may fetch a new immutable snapshot and retry.
        # Never publish stale or mismatched evidence.
        print("SNAPSHOT_NOT_READY: "+str(ex),file=sys.stderr)
        sys.exit(75)
    p=Path(a.output);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in x.items() if k!="rows"},ensure_ascii=False))
