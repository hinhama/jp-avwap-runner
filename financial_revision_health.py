"""Observe source-confirmed restatements without changing model inputs."""
import csv
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import io
import json
import re

REGISTRY = "ep_formal/evidence_reviews/financial_revision_registry.json"


def checks(root, expected):
    registry=root/REGISTRY
    if not registry.exists():
        return []
    try:
        obj=json.loads(registry.read_text(encoding="utf-8"))
        if obj["version"]!="FINANCIAL_REVISION_REGISTRY_V1" or not isinstance(obj["rows"],list):
            raise ValueError("registry")
        return [check_row(root, expected, r) for r in obj["rows"]]
    except (OSError,ValueError,KeyError,TypeError):
        return [("Financial revision registry","REVISION_REGISTRY_UNAVAILABLE",None)]


def check_row(root, expected, record):
    code, period=record["code"],record["period"]
    if not re.fullmatch(r"[0-9A-Z]{4}",code) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",period):
        raise ValueError("invalid code or period")
    latest = record.get("kind") == "ANNUAL_FILING_PERIOD"
    name=f"Annual filing period {code}" if latest else f"Financial revision {code}"
    if expected<record["published"]:
        return name,"REVISION_NOT_YET_EFFECTIVE",None
    try:
        path=root/"shared_financial"
        idx=json.loads((path/"index.json").read_text(encoding="utf-8"))
        if idx["asof"]!=expected or idx["quality"]!="ANNUAL_PROXY_ONLY":
            return name,"REVISION_INPUT_SESSION_MISMATCH",idx.get("asof")
        filename=f"part-{code[:2]}.csv"
        matches=[r for r in idx["parts"] if r["path"]==filename]
        if len(matches)!=1:
            raise ValueError("part missing or duplicated")
        buf=(path/filename).read_bytes()
        if sha256(buf).hexdigest()!=matches[0]["sha256"]:
            raise ValueError("part hash mismatch")
        matches=[r for r in csv.DictReader(io.StringIO(buf.decode("utf-8"))) if r["code"]==code]
        if len(matches)!=1 or matches[0]["status"]!="ok" or matches[0]["price_date"]!=expected:
            raise ValueError("financial row unavailable")
        row=matches[0]
        if latest:
            from datetime import date
            used=date.fromisoformat(row["financial_date"])
            floor=date.fromisoformat(period)
            if used>date.fromisoformat(expected):
                return name,"ANNUAL_INPUT_PERIOD_IN_FUTURE",str(used)
            return name,("ANNUAL_INPUT_PERIOD_BEHIND" if used<floor else "ANNUAL_INPUT_PERIOD_CURRENT"),str(used)
        if row["financial_date"]>period:
            return name,"REVISION_HISTORICAL_ROW_NOT_CHECKED",expected
        if row["financial_date"]!=period:
            return name,"REVISION_PERIOD_MISMATCH",expected
        actual=Decimal(row["operating_income"])
        if not actual.is_finite(): raise ValueError("non-finite value")
        million=Decimal(1_000_000)
        # Published PDF is in integer millions; compare only at that precision,
        # not at invented yen precision.
        published_million=int(actual/million)
        if published_million==record["corrected_operating_profit_million_yen"]:
            return name,"REVISION_OPERATING_PROFIT_MATCH",expected
        if published_million==record["superseded_operating_profit_million_yen"]:
            return name,"SUPERSEDED_OPERATING_PROFIT",expected
        return name,"OPERATING_PROFIT_RECONCILIATION_NEEDED",expected
    except (OSError,ValueError,TypeError,KeyError,InvalidOperation):
        return name,"REVISION_INPUT_UNAVAILABLE",None

if __name__=="__main__":
    from argparse import ArgumentParser
    from pathlib import Path
    p=ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("data"))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    manifest=json.loads((a.root/"shared_financial/index.json").read_text(encoding="utf-8"))
    asof=manifest["asof"]
    rows=checks(a.root,asof)
    if not rows: raise SystemExit("financial revision registry not present")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps({"asof":asof,"purpose":"AUDIT_ONLY","rows":rows},indent=2)+"\n")
    for row in rows: print(*row)
