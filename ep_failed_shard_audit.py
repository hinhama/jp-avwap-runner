"""Read-only EP producer failure audit, including shards rejected before summary."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

SUCCESS = {"ok", "proxy_shares", "partial_cf"}
def classify(error):
    s = (error or "").lower()
    for needle, label in (
        ("rate limit", "rate_limit"), ("too many requests", "rate_limit"),
        ("429", "rate_limit"), ("raw price evidence unavailable", "raw_price"),
        ("missing reference-date raw close", "raw_price"),
        ("missing raw price", "raw_price"),
        ("missing verified shares outstanding", "shares"),
        ("four annual", "annual_history"), ("missing verified debt", "debt"),
        ("missing jpx sector", "sector"), ("nonpositive capital", "capital"),
        ("nonpositive capital/ev", "capital_ev"), ("edinet unavailable", "annual_field"),
        ("missing ", "missing_field"), ("timed out", "timeout"), ("timeout", "timeout"),
        ("nonfinite", "nonfinite"),
    ):
        if needle in s:
            return label
    return "other_error" if s else "no_error"

def audit(root, source_run):
    root = Path(root)
    shards = []
    codes = set()
    counts, reasons = Counter(), Counter()
    for i in range(20):
        p = root / f"ep-v8-part-{i}" / "ep_latest.csv"
        if not p.is_file():
            shards.append({"shard": i, "status": "ARTIFACT_MISSING"})
            continue
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        local, errors = Counter(), Counter()
        for r in rows:
            code = r["code"]
            if not code or code in codes:
                raise ValueError("empty or duplicated code across shards")
            codes.add(code)
            status = r["status"]
            local[status] += 1
            if status not in SUCCESS and status != "excluded_financial":
                errors[classify(r.get("error"))] += 1
        counts.update(local)
        reasons.update(errors)
        shards.append({"shard": i, "attempted": len(rows), "status_counts": dict(local),
                       "errors": dict(errors), "summary_present": (p.parent / "summary.json").is_file()})
    return {"source_run": source_run, "attempted": len(codes), "status_counts": dict(counts),
            "errors": dict(reasons), "shards": shards, "quality": "DIAGNOSTIC_ONLY",
            "publishable": False}

if __name__ == "__main__":
    report = audit(sys.argv[1], sys.argv[2])
    print(json.dumps(report, ensure_ascii=False, indent=2))
