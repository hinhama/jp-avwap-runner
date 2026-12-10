"""Research-only TTM replay with reconciled March debt and disclosed interim floors."""
from argparse import ArgumentParser
from pathlib import Path
import json

from ep_annual_debt_replay import number, near
from ep_ttm_debt_shadow import recalc, unique

ASOF = "2026-12-07"
FLOORS = {
    "6674": {"source":"https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100ZCXH.pdf#page=11",
             "amounts_million_yen":{"short_term_loans":21789,"commercial_paper":29500,"current_bonds":10000,
             "noncurrent_bonds":20000,"noncurrent_loans":48500,"noncurrent_leases":11316}},
    "9934": {"source":"https://www2.jpx.co.jp/disc/99340/140120261029559040.pdf",
             "amounts_million_yen":{"short_term_loans":244}},
}


def scenario(cur, before_ev, prior_ep, march_ep, latest_adjustment, rules):
    from ep_ttm_debt_shadow import end_weight
    avg = march_ep["average_capital_yen"] + end_weight(cur["ttm_end"])*latest_adjustment
    ev = before_ev + latest_adjustment
    if min(avg,ev,prior_ep)<=0:
        raise ValueError("non-positive capital, EV, or prior EP")
    nopat = (1-rules["tax_rate"])*number(cur["ttm_operating_income_candidate"])
    ep = nopat-rules["wacc"]*avg
    stress = nopat-rules["stress_wacc"]*avg
    growth, ratio = ep/prior_ep-1,ep/ev
    t = rules["ttm"]
    return dict(ep_yen=ep,ep_ev=ratio,ep_yoy=growth,stress_ep_yen=stress,
                current_debt_delta_yen=latest_adjustment,
                checks=dict(ttm_ep_growth=growth>=t["growth_min"],ttm_ep_ev=ratio>=t["ep_ev_min"],ttm_wacc8=stress>0))


def build(h,ttm,financial,formal,annual,rules):
    if any(x["asof"]!=ASOF for x in (h,ttm,financial,formal,annual)) or rules["version"]!="EP_HUNTER_V1":
        raise ValueError("archive basis differs")
    rows={}
    for code,floor in FLOORS.items():
        his, t, f, o = [unique(x, code) for x in (h,ttm,financial,formal)]
        prev,cur=f["prior_ttm"],t["ttm_capital_bridge"]
        if (prev["ttm_end"],cur["ttm_end"])!=("2025-09-30","2026-09-30"):
            raise ValueError("unexpected interim windows")
        if annual["version"]!="EP_SCOPE_DEBT_REPLAY_V1" or not annual["rows"][code]["five_year_aligned"]:
            raise ValueError("annual debt basis not verified")
        a0,a1=his["history"][-2:]
        proof={}
        for p in annual["rows"][code]["periods"]:
            e=p["evidence"]
            proof[e["fiscal_period"]]=dict(doc_id=e["source_doc_id"],periods=[e["fiscal_period"]],
                    reported_schedule_total_yen=[p["after"]["opening_debt_yen"],p["after"]["closing_debt_yen"]])
        old_debt=number(cur["capital_snapshots"]["CurrentInterim"]["debt_candidate"])
        ev=number(his["market_cap"])+old_debt-number(cur["capital_snapshots"]["CurrentInterim"]["cash_equivalents"])
        if ev<=0: raise ValueError("archived EV invalid")
        old_ep=number(cur["ttm_ep_candidate"])
        old_yoy=old_ep/number(prev["ttm_ep_candidate"])-1
        near(old_yoy,o["ttm_ep_yoy"],"archived growth")
        near(old_ep/ev,o["ttm_ep_ev"],"archived EP/EV")
        prior=recalc(prev,a0,proof["2025-03-31"],rules)["ep_yen"]
        march=recalc(cur,a1,proof["2026-03-31"],rules)
        disclosed=sum(floor["amounts_million_yen"].values())*1_000_000
        add=max(0,disclosed-old_debt)
        cases={name:scenario(cur,ev,prior,march,d,rules) for name,d in
               (("march_only",0),("at_least_disclosed",add))}
        # Maximum additional latest debt allowed by each test, holding
        # archived Sept 2024/25 inputs fixed. Not an accounting estimate.
        from ep_ttm_debt_shadow import end_weight
        w=end_weight(cur["ttm_end"])
        t_rule=rules["ttm"]
        cap_delta={
            "ttm_ep_growth": (march["ep_yen"]-prior*(1+t_rule["growth_min"]))/(rules["wacc"]*w),
            "ttm_ep_ev": (march["ep_yen"]-ev*t_rule["ep_ev_min"])/(rules["wacc"]*w+t_rule["ep_ev_min"]),
            "ttm_wacc8": march["wacc8_ep_yen"]/(rules["stress_wacc"]*w)}
        rows[code]={"archived":dict(ep_yen=old_ep,ep_yoy=old_yoy,ep_ev=old_ep/ev,current_interim_debt_yen=old_debt,
                     checks={k:o["checks"].get(k) for k in cap_delta},blockers=o.get("missing_reasons",o.get("reasons")),
                     other_checks={k:v for k,v in o["checks"].items() if not v}),
                    "interim_disclosed":floor|{"floor_yen":disclosed},"cases":cases,"additional_debt_limits_yen":cap_delta,
                    "annual_march_adjustments_yen":[proof["2025-03-31"]["reported_schedule_total_yen"][1]-a0["current"]["debt_candidate"],
                                                   march["march_debt_adjustment_yen"]],
                    "interim_debt_complete_verified":False,"official_pass":None}
    return dict(asof=ASOF,version="EP_SCOPE_TTM_REPLAY_V1",rows=rows,
                limitations="September 2024/25 remain archived, September 2026 floor covers named disclosed liabilities only. No formal grade.")

def main():
    p=ArgumentParser()
    for k in ("history","ttm","financial","formal","annual","rules","output"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    result=build(*(json.loads(getattr(a,k).read_text(encoding="utf-8")) for k in
                   ("history","ttm","financial","formal","annual","rules")))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    for code,row in result["rows"].items():
        print("TTM scope",code,json.dumps(row,allow_nan=False))

if __name__=="__main__":
    main()
