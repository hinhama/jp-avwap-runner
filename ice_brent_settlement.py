"""Read-only validator for a locally supplied ICE Europe futures EOD export.

A receipt validates the date/contract/field shape, not vendor authenticity or a
credit grade. Do not put subscription exports or credentials in GitHub.
"""
from argparse import ArgumentParser
import csv
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

MAX_BYTES=25_000_000
ICE_SCHEMA="https://www.ice.com/publicdocs/futures/ICE_Futures_Data_MFT_User_Guide.pdf#page=14"
FIELDS={"TRADE_DATE","LONG_NAME","COMMODITY","STRIP","SETTLEMENT_PRICE"}
NAME=re.compile(r"^ICE\s+BRENT\s+(?:CRUDE\s+)?FUTURES?$|^BRENT\s+(?:CRUDE\s+)?FUTURES?$",re.I)


def as_date(value):
    value=value.strip()
    for f in ("%Y-%m-%d","%Y%m%d","%m/%d/%Y"):
        try:
            return datetime.strptime(value,f).date().isoformat()
        except ValueError:
            pass
    raise ValueError("invalid ICE trade date")


def as_month(value):
    value=value.strip()
    formats={4:("%b%y",),5:("%b%y",),6:("%Y%m",),7:("%Y-%m",),8:("%Y%m%d",),10:("%Y-%m-%d",)}
    for f in formats.get(len(value),()):
        try:
            return datetime.strptime(value,f).date().isoformat()[:7]
        except ValueError:
            pass
    raise ValueError("invalid ICE delivery strip")


def parse_export(raw,trade_date,delivery_month):
    if not re.fullmatch(r"\d{4}-\d\d-\d\d",trade_date) or date.fromisoformat(trade_date).isoformat()!=trade_date:
        raise ValueError("trade_date must be ISO date")
    if not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])",delivery_month):
        raise ValueError("delivery_month must be YYYY-MM")
    if delivery_month<=trade_date[:7]:
        raise ValueError("delivery month must be explicit and later than trade month")
    stream=StringIO(raw.decode("utf-8-sig"))
    reader=csv.DictReader(stream)
    header=[h.strip().upper() for h in (reader.fieldnames or [])]
    if len(header)!=len(set(header)) or not FIELDS<=set(header) or set(header)&{"PUT_CALL","STRIKE"}:
        raise ValueError("not an unambiguous ICE EOD futures CSV")
    reader.fieldnames=header
    matches=[]
    for r in reader:
        if not NAME.fullmatch(" ".join((r.get("LONG_NAME") or "").split())):
            continue
        if (r.get("COMMODITY") or "").strip().upper()!="B":
            continue
        if as_date(r.get("TRADE_DATE") or "")!=trade_date or as_month(r.get("STRIP") or "")!=delivery_month:
            continue
        matches.append(r)
    if len(matches)!=1:
        raise ValueError("no unique date/contract ICE Brent row")
    amount=(matches[0].get("SETTLEMENT_PRICE") or "").strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,7})?",amount) or Decimal(amount)<=0:
        raise ValueError("empty or invalid settlement price; no substitute permitted")
    return dict(status="LOCAL_ICE_EOD_EXPORT_VALIDATED_NOT_AUTHENTICATED",trade_date=trade_date,
                product="ICE Futures Europe Brent Crude Futures",commodity="B",delivery_month=delivery_month,
                settlement_usd_per_barrel=str(Decimal(amount)),sha256=sha256(raw).hexdigest(),
                format_reference=ICE_SCHEMA,credit_grade=None,production_publish=False)


def main():
    p=ArgumentParser()
    p.add_argument("csv",type=Path,help="locally available licensed ICE EOD futures export")
    p.add_argument("--trade-date",required=True)
    p.add_argument("--delivery-month",required=True)
    a=p.parse_args()
    with a.csv.open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("export exceeds size limit")
    print(json.dumps(parse_export(raw,a.trade_date,a.delivery_month),indent=2,allow_nan=False))

if __name__=="__main__":
    main()
