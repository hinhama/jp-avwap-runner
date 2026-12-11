"""Dated EP value/dividend overlay check; it does not assign a formal grade."""
from argparse import ArgumentParser
from decimal import Decimal
from datetime import date
from pathlib import Path
import json


def dec(value):
    if isinstance(value,bool):
        raise ValueError("not an amount")
    v=Decimal(str(value))
    if not v.is_finite() or v<0:
        raise ValueError("amount missing, negative or invalid")
    return v


def evaluate(row,rules):
    if rules["version"]!="EP_HUNTER_V1":
        raise ValueError("unexpected rule version")
    p,d=row["price"],row["dividend"]
    if (date.fromisoformat(p["session"])!=date.fromisoformat(row["asof"])
            or date.fromisoformat(d["disclosed"])>date.fromisoformat(row["asof"])):
        raise ValueError("source session mismatch")
    if date.fromisoformat(d["fiscal_end"])<=date.fromisoformat(row["asof"]):
        raise ValueError("forecast period is not open")
    if p["share_basis"]!=d["share_basis"] or p.get("basis")!="session_close":
        raise ValueError("price/share basis mismatch")
    price,total,special=map(dec,(p["yen"],d["total_yen"],d["special_yen"]))
    ordinary=sum(map(dec,(d["interim_ordinary_yen"],d["year_end_ordinary_yen"])))
    if price<=0 or ordinary+special!=total:
        raise ValueError("dividend reconciliation failed")
    threshold=dec(rules["value_dividend_overlay"]["forecast_ordinary_yield_min"])
    if not 0<threshold<1:
        raise ValueError("invalid yield threshold")
    return dict(code=row["code"],asof=row["asof"],price_yen=str(price),ordinary_dps_yen=str(ordinary),
                total_dps_yen=str(total),ordinary_yield=float(ordinary/price),total_yield=float(total/price),
                max_price_at_ordinary_yield_threshold_yen=str((ordinary/threshold).normalize()),
                threshold=float(threshold),ordinary_yield_gate="MET" if ordinary/price>=threshold else "BELOW",
                quality="DATED_RESEARCH_OVERLAY_ONLY",official_pass=None,official_trade_permission=None)


def main():
    p=ArgumentParser()
    for n in ("evidence","rules","output"):
        p.add_argument(n,type=Path)
    a=p.parse_args()
    r=evaluate(*(json.loads(x.read_text(encoding="utf-8")) for x in (a.evidence,a.rules)))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print("Dated EP overlay",json.dumps(r,allow_nan=False))

if __name__=="__main__":
    main()
