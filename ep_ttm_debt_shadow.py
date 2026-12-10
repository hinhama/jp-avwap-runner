"""Replay dated TTM EP while keeping unproved interim debt out of certification."""
import argparse
import json
from datetime import date
from pathlib import Path
from ep_annual_debt_replay import number, near, EXPECTED_ASOF, EXPECTED_CODES

STRESS_DEBT_YEN=100_000_000

def end_weight(ttm_end):
    end=date.fromisoformat(ttm_end)
    march=date(end.year,3,31)
    prev=date(end.year-1,9,30)
    if (end.month,end.day)!=(9,30):
        raise ValueError("expected September period")
    return (end-march).days/(2*(end-prev).days)

def recalc(bridge, annual, evidence, rules, extra_latest=0):
    if bridge["annual_doc"]!=annual["report"]["docID"] or bridge["annual_doc"]!=evidence["doc_id"]:
        raise ValueError("March filing identity mismatch")
    year=bridge["ttm_end"][:4]
    if evidence["periods"][-1]!=year+"-03-31":
        raise ValueError("March period mismatch")
    avg=number(bridge["average_capital_candidate"])
    nopat=(1-rules["tax_rate"])*number(bridge["ttm_operating_income_candidate"])
    near(nopat-rules["wacc"]*avg,bridge["ttm_ep_candidate"],"TTM EP")
    near(nopat-rules["stress_wacc"]*avg,bridge["ttm_ep_wacc8_candidate"],"TTM stress EP")
    # The March midpoint always has half the trapezoidal weight. The
    # September input is retained as archived unless an explicit shock is run.
    delta=number(evidence["reported_schedule_total_yen"][1])-number(annual["current"]["debt_candidate"])
    updated=avg+.5*delta+end_weight(bridge["ttm_end"])*extra_latest
    if updated<=0: raise ValueError("non-positive adjusted TTM capital")
    return {"ep_yen":nopat-rules["wacc"]*updated,
            "wacc8_ep_yen":nopat-rules["stress_wacc"]*updated,
            "march_debt_adjustment_yen":delta,
            "hypothetical_additional_latest_debt_yen":extra_latest,
            "average_capital_yen":updated}

def unique(source,code):
    matches=[x for x in source["rows"] if x["code"]==code]
    if len(matches)!=1: raise ValueError("archived company row not unique")
    return matches[0]

def audit(history,ttm,financial,formal,evidence,rules):
    if any(s["asof"]!=EXPECTED_ASOF for s in [history,ttm,financial,formal,evidence]):
        raise ValueError("archived evidence dates differ")
    if rules["version"]!="EP_HUNTER_V1" or set(evidence["rows"])!=EXPECTED_CODES:
        raise ValueError("unexpected rule or coverage")
    out={}
    for code,d in evidence["rows"].items():
        h,t,f,o=[unique(s,code) for s in (history,ttm,financial,formal)]
        a0,a1=h["history"][-2:]
        ev_by_period={x["periods"][-1]:x for x in d["annual"]}
        cur,prev=t["ttm_capital_bridge"],f["prior_ttm"]
        ck,pk=cur["ttm_end"][:4]+"-03-31",prev["ttm_end"][:4]+"-03-31"
        before_growth=number(cur["ttm_ep_candidate"])/number(prev["ttm_ep_candidate"])-1
        near(before_growth,o["ttm_ep_yoy"],"published TTM growth")
        old_ratio=number(t["ttm_ep_ev_candidate"])
        near(old_ratio,o["ttm_ep_ev"],"published TTM EP/EV")
        ev=number(h["market_cap"])+number(cur["capital_snapshots"]["CurrentInterim"]["debt_candidate"])-number(cur["capital_snapshots"]["CurrentInterim"]["cash_equivalents"])
        if ev<=0: raise ValueError("nonpositive archived EV")
        near(number(cur["ttm_ep_candidate"])/ev,old_ratio,"archived enterprise value")
        prior=recalc(prev,a0,ev_by_period[pk],rules)
        if prior["ep_yen"]<=0: raise ValueError("nonpositive prior TTM EP")
        cases={}
        for name,extra in [("march_only",0),("latest_september_plus_100m",STRESS_DEBT_YEN)]:
            k=recalc(cur,a1,ev_by_period[ck],rules,extra)
            k["ep_yoy"]=k["ep_yen"]/prior["ep_yen"]-1
            k["ep_ev"]=k["ep_yen"]/(ev+extra)
            k["numeric_ttm_checks"]={"ttm_ep_growth":k["ep_yoy"]>=rules["ttm"]["growth_min"],
                "ttm_ep_ev":k["ep_ev"]>=rules["ttm"]["ep_ev_min"],"ttm_wacc8":k["wacc8_ep_yen"]>0}
            k["numeric_ttm_checks_changed"]=[q for q,v in k["numeric_ttm_checks"].items() if o["checks"].get(q) is not v]
            cases[name]=k
        out[code]={"before":{"ep_yen":cur["ttm_ep_candidate"],"ep_yoy":before_growth,"ep_ev":old_ratio},
                   "prior_corrected_march_only":prior,"scenarios":cases,
                   "interim_debt_complete_verified":False,"official_pass":None}
    return dict(version="EP_TTM_MARCH_DEBT_SHADOW_V1",asof=EXPECTED_ASOF,official_pass_count=None,rows=out,
           limitations=["The published TTM operating income, cash, equity, and market cap are held fixed.",
                        "March issuer totals replace the annual inputs only. The September +100m case is a sensitivity scenario, not an estimate or upper bound.",
                        "No TTM debt certification or change to production grades."])

def main():
    p=argparse.ArgumentParser()
    for name in ("history","ttm","financial","formal","evidence","rules","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    load=lambda path:json.loads(path.read_text(encoding="utf-8"))
    result=audit(*[load(getattr(a,name)) for name in ("history","ttm","financial","formal","evidence","rules")])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for c,r in result["rows"].items():
        print("TTM replay",c,json.dumps({**r["before"],"cases":r["scenarios"]},allow_nan=False))

if __name__=="__main__":
    main()
