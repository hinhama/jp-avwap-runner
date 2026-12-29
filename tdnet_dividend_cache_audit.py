"""Read-only reconciliation of full TDnet dividend document archives."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re

def key(row):
    k=tuple(row[x] for x in ("code","disclosure_date","source_url","pdf_sha256"))
    if not re.fullmatch("[0-9a-f]{64}",k[3]):
        raise ValueError("invalid document hash")
    return k

def parsed(row):
    return {tuple(p.get(k) for k in ("fiscal_year","fiscal_month","forecast_total_dps","prior_total_dps"))
            for p in (row.get("total_dps_candidates") or []) if p.get("forecast_total_dps") is not None}

def index(rows):
    result={}
    for r in rows:
        if r.get("quality")!="CANDIDATE_ONLY" or r.get("verified") is not False:
            raise ValueError("non-candidate evidence")
        k=key(r)
        if k in result: raise ValueError("duplicate document")
        result[k]=r
    return result

def read(root):
    root=Path(root);summary=json.loads((root/"index.json").read_text());rows=json.loads((root/"candidates.json").read_text())
    if (summary.get("coverage")!="FULL_ELIGIBLE_ATTEMPT" or summary.get("quality")!="CANDIDATE_ONLY"
        or summary.get("official_pass_count","missing") is not None
        or summary.get("attempted")!=len(rows) or summary.get("eligible_documents")!=len(rows)
        or summary.get("candidate")!=sum(r.get("status")=="candidate" for r in rows)
        or summary.get("parsed_total_dps")!=sum(bool(parsed(r)) for r in rows)):
        raise ValueError("not an internally consistent full candidate archive")
    return index(rows)

def compare(old,new):
    common=old.keys()&new.keys();removed=old.keys()-new.keys();added=new.keys()-old.keys()
    counts=Counter(old_docs=len(old),new_docs=len(new),exact_common=len(common),removed_docs=len(removed),added_docs=len(added))
    details=[]
    for k in sorted(common):
        a,b=old[k],new[k];ap,bp=parsed(a),parsed(b)
        if a["status"] in ("candidate","no_dividend_text") and b["status"]=="unavailable":
            counts["common_success_to_unavailable"]+=1;details.append({"key":k,"kind":"common_success_to_unavailable"})
        if a["status"]=="candidate" and b["status"]!="candidate":
            counts["common_candidate_lost"]+=1;details.append({"key":k,"kind":"common_candidate_lost","after":b["status"]})
        if ap:
            counts["common_old_parsed"]+=1
            if ap <= bp: counts["common_old_parsed_preserved"]+=1
            else:
                counts["common_old_parsed_lost_or_changed"]+=1
                details.append({"key":k,"kind":"common_old_parsed_lost_or_changed","before":sorted(ap),"after":sorted(bp)})
        if bp and not ap:
            counts["common_new_parsed"]+=1;details.append({"key":k,"kind":"common_new_parsed","after":sorted(bp)})
    for keys,rows,prefix in [(removed,old,"removed"),(added,new,"added")]:
        for k in sorted(keys):
            r=rows[k]
            if r["status"]=="candidate":counts[prefix+"_candidate"]+=1
            if parsed(r):
                counts[prefix+"_parsed"]+=1
                details.append({"key":k,"kind":prefix+"_parsed","values":sorted(parsed(r))})
    counts["current_retained"]=sum(r.get("acquisition")=="retained_exact_hash_after_unavailable" for r in new.values())
    counts["current_replayed"]=sum(r.get("acquisition")=="replayed_exact_excerpt" for r in new.values())
    counts["current_reused"]=sum(r.get("acquisition")=="reused_exact_hash" for r in new.values())
    return {"quality":"RESEARCH_CANDIDATE_CACHE_AUDIT_ONLY","official_pass_count":None,"buy_permission":False,"counts":dict(counts),"details":details}

def main():
    p=argparse.ArgumentParser();p.add_argument("old");p.add_argument("new");p.add_argument("output");a=p.parse_args()
    result=compare(read(a.old),read(a.new))
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("Exact TDnet archive comparison",json.dumps(result["counts"],ensure_ascii=False))
    for r in result["details"]:
        if r["kind"] in ("common_success_to_unavailable","common_candidate_lost","common_old_parsed_lost_or_changed","common_new_parsed"):
            print(r["key"][0],r["key"][1],r["kind"])
if __name__=="__main__":main()
