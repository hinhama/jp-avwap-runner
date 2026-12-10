"""Read-only annual debt replay for the two reconciled FY26 audit leads."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from ep_annual_debt_replay import annual_gates, cases, near, number
from ep_cohort_debt_audit import audit_one

SCOPE = {"6674": ("S100YH71", 117_161_000_000, 101_808_000_000),
         "9934": ("S100YFJE", 5_792_000_000, 6_050_000_000)}
ASOF = "2026-12-07"


def endpoints(proof):
    scope = proof.get("bond_scope")
    if scope == "EXPLICIT_NO_SEPARATE_BONDS":
        bonds = (0, 0)
    elif scope == "SEPARATE_BONDS_ADDED":
        bonds = tuple(proof.get(k) for k in ("opening_separate_bonds_yen", "closing_separate_bonds_yen"))
    else:
        return None
    return tuple(number(proof[k]) + number(b) for k, b in
                 zip(("opening_schedule_yen", "closing_schedule_yen"), bonds))


def valuation(pair, market_cap, cash):
    for row in pair:
        ev = number(market_cap) + row["closing_debt_yen"] - number(cash)
        if ev <= 0:
            raise ValueError("non-positive EV")
        row.update(ev_yen=ev, ep_ev=row["ep_yen"]/ev)


def continuity(periods):
    return len(periods) == 5 and all(
        left["after"]["closing_debt_yen"] == right["after"]["opening_debt_yen"]
        for left, right in zip(periods, periods[1:]))


def latest_checks(row, thresholds):
    return {"annual_ep_ev": row["ep_ev"] >= thresholds["ep_ev_min"],
            "annual_roic": row["roic"] >= thresholds["roic_min"],
            "annual_spread": row["spread"] >= thresholds["spread_min"],
            "annual_wacc8": row["stress_ep_yen"] > 0}


def build(history, formal, rules):
    if history["asof"] != ASOF or formal["asof"] != ASOF or rules["version"] != "EP_HUNTER_V1":
        raise ValueError("wrong dated source or rules")
    output = {}
    for code, (doc, opening, closing) in SCOPE.items():
        h, = (row for row in history["rows"] if row["code"] == code)
        f, = (row for row in formal["rows"] if row["code"] == code)
        series = h["history"]
        if [x["report"]["periodEnd"] for x in series] != [f"{y}-03-31" for y in range(2022, 2027)]:
            raise ValueError("wrong fiscal windows")
        with ThreadPoolExecutor(max_workers=4) as pool:
            proof = list(pool.map(lambda row: audit_one(code, row, None), series))
        entries = []
        for old, new in zip(series, proof):
            if (code == "6674" and new["source_doc_id"] == "S100R915"
                    and new.get("fiscal_period") == "2023-03-31"
                    and new.get("bond_scope") == "BOND_TOTAL_UNCONFIRMED"
                    and new.get("opening_schedule_yen") == 70_280_000_000
                    and new.get("closing_schedule_yen") == 94_030_000_000
                    and new.get("source_sha256")):
                # Independently read consolidated bond total on PDF page 117.
                # The parenthetical 10bn is included in the reported 20bn.
                new.update(bond_scope="SEPARATE_BONDS_ADDED",
                           bond_evidence="MANUALLY_RECONCILED_PRINTED_TOTAL",
                           opening_separate_bonds_yen=20_000_000_000,
                           closing_separate_bonds_yen=20_000_000_000)
            total = endpoints(new)
            item = {"evidence": new}
            if total is not None:
                before, after = cases(old, {"reported_schedule_total_yen": total}, rules)
                item.update(before=before, after=after)
            entries.append(item)
        if proof[-1]["source_doc_id"] != doc or endpoints(proof[-1]) != (opening, closing):
            raise ValueError("latest source or independently read totals mismatch: " + code)
        before, after = (entries[-1][k] for k in ("before", "after"))
        valuation((before, after), h["market_cap"], series[-1]["current"]["cash_equivalents"])
        near(before["ep_yen"], f["annual_ep"], "latest EP")
        near(before["ep_ev"], f["annual_ep_ev"], "latest EP/EV")
        threshold = rules["annual"]
        checks = [latest_checks(x, threshold) for x in (before, after)]
        full = all("after" in x for x in entries) and continuity(entries)
        if full:
            checks = [annual_gates([row[k] for row in entries], threshold)[1] for k in ("before", "after")]
        for key, passed in checks[0].items():
            if f["checks"].get(key) is not passed:
                raise ValueError("archived gate mismatch: " + key)
        output[code] = dict(periods=entries, five_year_aligned=full, numerical_before=checks[0],
                            numerical_after=checks[1],
                            changed=[key for key in checks[0] if checks[0][key] != checks[1][key]],
                            archived_formal_status=f["formal_status"], official_pass=None)
    return {"version":"EP_SCOPE_DEBT_REPLAY_V1","asof":ASOF,"source_run":48017819727,
            "status":"ANNUAL_RESEARCH_ONLY","rows":output,
            "limitations":"Only disclosed annual debt totals replaced. No TTM, forecast, price or official grading update."}


def main():
    p = ArgumentParser()
    for name in ("history", "formal", "rules", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    out = build(*(json.loads(p.read_text(encoding="utf-8")) for p in (a.history,a.formal,a.rules)))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for code, r in out["rows"].items():
        e=r["periods"][-1]
        print("Replay",code,json.dumps(dict(before=e["before"],after=e["after"],five_year_aligned=r["five_year_aligned"],
              available=[(x["evidence"]["source_doc_id"],x["evidence"].get("bond_scope"),"after" in x,
                          x.get("after",{}).get("ep_yen")) for x in r["periods"]],
              changed=r["changed"],checks=r["numerical_after"],archived_status=r["archived_formal_status"])))

if __name__ == "__main__":
    main()
