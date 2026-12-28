"""Exact-document annual-source lag diagnostics. Does not publish model inputs."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

from edinet_history_facts import extract, TAGS
from ep_cash_debt_source_audit import extract as extract_debt_cash

def select_metadata(payload, code, doc_id, filing_date, period):
    if str(payload.get("metadata", {}).get("status")) != "200":
        raise ValueError("EDINET metadata unavailable")
    matches = [r for r in payload.get("results", []) if r.get("docID") == doc_id]
    if len(matches) != 1:
        raise ValueError("exact filing missing or duplicate")
    r = matches[0]
    if (r.get("secCode") != code + "0" or r.get("periodEnd") != period
        or r.get("docTypeCode") != "120" or r.get("csvFlag") != "1"
        or r.get("withdrawalStatus") != "0" or r.get("disclosureStatus") != "0"
        or str(r.get("submitDateTime", ""))[:10] != filing_date):
        raise ValueError("filing identity, status or publication date mismatch")
    return {k:r[k] for k in ("docID","edinetCode","secCode","periodStart","periodEnd","submitDateTime","docTypeCode")}

def shared_row(root, code):
    index = json.loads((root / "index.json").read_text())
    part = "part-" + code[:2] + ".csv"
    matches = [r for r in index["parts"] if r["path"] == part]
    raw = (root / part).read_bytes()
    if len(matches) != 1 or hashlib.sha256(raw).hexdigest() != matches[0]["sha256"]:
        raise ValueError("shared source hash mismatch")
    rows = [r for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))) if r["code"] == code]
    if len(rows) != 1 or rows[0]["price_date"] != index["asof"]:
        raise ValueError("shared source row/session mismatch")
    return {k:rows[0][k] for k in ("code","status","financial_date","price_date","operating_income")}

def classify(period, stored, dates):
    if stored["financial_date"] >= period:
        return "STORED_PERIOD_CURRENT"
    income, balance = set(dates["income"]), set(dates["balance"])
    if not income or not balance:
        return "PROVIDER_FRESH_CHECK_UNAVAILABLE"
    if period not in income or period not in balance:
        return "PROVIDER_LATEST_PERIOD_MISSING"
    return "PROVIDER_CURRENT_BUT_STORED_OLDER"

def exact_values(facts, tags, context):
    values = {Decimal(r["value"]) for r in facts if r["element"] in tags and r["context"] == context}
    if len(values) != 1 or not next(iter(values)).is_finite():
        return None
    return str(next(iter(values)))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--code",required=True);p.add_argument("--doc-id",required=True)
    p.add_argument("--filing-date",required=True);p.add_argument("--period",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    if not re.fullmatch(r"[0-9A-Z]{4}",a.code) or not re.fullmatch(r"S[0-9A-Z]{7}",a.doc_id):
        raise ValueError("invalid document key")
    if date.fromisoformat(a.period)>date.fromisoformat(a.filing_date):
        raise ValueError("invalid period")
    base="https://api.edinet-fsa.go.jp/api/v2"
    key=os.environ["EDINET_API_KEY"]
    session=requests.Session()
    response=session.get(base+"/documents.json",params={"date":a.filing_date,"type":2,"Subscription-Key":key},timeout=30)
    response.raise_for_status()
    meta=select_metadata(response.json(),a.code,a.doc_id,a.filing_date,a.period)
    source=session.get(base+"/documents/"+a.doc_id,params={"type":5,"Subscription-Key":key},timeout=60)
    source.raise_for_status()
    facts=extract(source.content)
    op=exact_values(facts,TAGS["op"],"CurrentYearDuration")
    if op is None: raise ValueError("current-year consolidated operation profit missing or ambiguous")
    stored=shared_row(Path("data/shared_financial"),a.code)
    dates={"income":[],"balance":[],"cashflow":[]}
    try:
        ticker=yf.Ticker(a.code+".T")
        frames=(ticker.income_stmt,ticker.balance_sheet,ticker.cashflow)
        for k,f in zip(dates,frames):
            dates[k]=sorted(str(pd.Timestamp(d).date()) for d in f.columns)
    except Exception as exc:
        print("Fresh provider diagnostic unavailable:",type(exc).__name__)
    result=dict(quality="SOURCE_LAG_AUDIT_ONLY",metadata=meta,sha256=hashlib.sha256(source.content).hexdigest(),
                observed_at=datetime.now(timezone.utc).isoformat(),official_operating_profit_yen=op,
                stored=stored,provider_periods=dates,diagnosis=classify(a.period,stored,dates),
                original_facts=facts,cash_debt_facts=extract_debt_cash(source.content),
                official_pass_count=None,buy_permission=False)
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n")
    print("Annual source lag",json.dumps({k:v for k,v in result.items() if k not in ("original_facts","cash_debt_facts")},ensure_ascii=False))
if __name__=="__main__":
    main()
