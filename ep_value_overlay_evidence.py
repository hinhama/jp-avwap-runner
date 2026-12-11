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
    price,total=map(dec,(p["yen"],d["total_yen"]))
    if price<=0:
        raise ValueError("invalid close")
    ordinary=None
    breakdown=d.get("ordinary_breakdown","verified_components")
    fields=("interim_ordinary_yen","year_end_ordinary_yen","special_yen")
    if breakdown=="verified_components":
        interim,final,special=map(dec,(d[key] for key in fields))
        ordinary=interim+final
        if ordinary+special!=total:
            raise ValueError("dividend reconciliation failed")
    elif breakdown!="unverified_upper_bound" or any(d.get(key) is not None for key in fields):
        raise ValueError("inconsistent dividend evidence mode")
    threshold=dec(rules["value_dividend_overlay"]["forecast_ordinary_yield_min"])
    if not 0<threshold<1:
        raise ValueError("invalid yield threshold")
    total_yield=total/price
    ordinary_yield=ordinary/price if ordinary is not None else None
    status=("MET" if ordinary_yield>=threshold else "BELOW") if ordinary_yield is not None else (
        "BELOW_EVEN_IF_ALL_ORDINARY" if total_yield<threshold else "NOT_EVALUABLE")
    return dict(code=row["code"],asof=row["asof"],price_yen=str(price),
                ordinary_dps_yen=str(ordinary) if ordinary is not None else None,
                total_dps_yen=str(total),ordinary_yield=float(ordinary_yield) if ordinary_yield is not None else None,
                total_yield=float(total_yield),ordinary_yield_upper_bound=float(total_yield),
                max_price_at_ordinary_yield_threshold_yen=format((ordinary/threshold).normalize(),"f") if ordinary is not None else None,
                upper_bound_price_at_threshold_yen=format((total/threshold).normalize(),"f"),
                threshold=float(threshold),ordinary_yield_gate=status,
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
