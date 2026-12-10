"""Counterfactual annual EP using issuer debt totals; never a formal grade."""
from argparse import ArgumentParser
import json
import math
from pathlib import Path

EXPECTED_CODES = {"3153","4220"}
EXPECTED_ASOF = "2026-12-07"


def number(x):
    if not isinstance(x,(int,float)) or isinstance(x,bool) or not math.isfinite(x):
        raise ValueError("missing or invalid numeric input")
    return x


def near(actual, expected, label):
    if not math.isclose(number(actual),number(expected),rel_tol=1e-10,abs_tol=0.01):
        raise ValueError("archived baseline mismatch: " + label)


def cases(archived, schedule, rates):
    prior,current=archived["prior"],archived["current"]
    old=tuple(number(x["debt_candidate"]) for x in (prior,current))
    new=tuple(number(v) for v in schedule["reported_schedule_total_yen"])
    if len(new)!=2 or min(*old,*new)<0:
        raise ValueError("debt total missing or negative")
    base_caps=tuple(number(x["capital_candidate"]) for x in (prior,current))
    avg=sum(base_caps)/2
    near(avg,archived["average_capital_candidate"],"average capital")
    nopat=number(archived["operating_income"])*(1-rates["tax_rate"])
    wacc,stress=rates["wacc"],rates["stress_wacc"]
    near(nopat-wacc*avg,archived["ep_candidate"],"annual EP")
    near(nopat-stress*avg,archived["ep_wacc8_candidate"],"stress EP")
    updated_caps=tuple(cap - old_debt + revised_debt for cap,old_debt,revised_debt in zip(base_caps,old,new))
    if min(*base_caps,*updated_caps)<=0:
        raise ValueError("non-positive capital endpoint")
    def assess(caps, debt):
        cap=sum(caps)/2
        return {"opening_debt_yen":debt[0],"closing_debt_yen":debt[1],
                "average_capital_yen":cap,"ep_yen":nopat-wacc*cap,
                "stress_ep_yen":nopat-stress*cap,"roic":nopat/cap,"spread":nopat/cap-wacc}
    return assess(base_caps,old),assess(updated_caps,new)


def annual_gates(series, thresholds):
    eps=[x["ep_yen"] for x in series]
    last=series[-1]
    yoy=eps[-1]/eps[-2]-1 if eps[-2]>0 else None
    return yoy,{"five_positive_increasing_annual_ep":len(eps)==5 and min(eps)>0 and all(x<y for x,y in zip(eps,eps[1:])),
        "annual_ep_growth":yoy is not None and yoy>=thresholds["latest_growth_min"],
        "annual_ep_ev":last["ep_ev"]>=thresholds["ep_ev_min"],
        "annual_roic":last["roic"]>=thresholds["roic_min"],
        "annual_spread":last["spread"]>=thresholds["spread_min"],
        "annual_wacc8":last["stress_ep_yen"]>0}


def audit(history, evidence, formal, rules):
    if any(x["asof"]!=EXPECTED_ASOF for x in (history,evidence,formal)):
        raise ValueError("source sessions are not aligned")
    if rules["version"]!="EP_HUNTER_V1" or set(evidence["rows"])!=EXPECTED_CODES:
        raise ValueError("unexpected rule or evidence scope")
    result={}
    for code,proof in evidence["rows"].items():
        lookup=lambda src:[x for x in src["rows"] if x["code"]==code]
        hist,formal_rows=lookup(history),lookup(formal)
        if len(hist)!=1 or len(formal_rows)!=1:
            raise ValueError("missing or duplicated archived cohort row")
        h,f=hist[0],formal_rows[0]
        by_year={r["periods"][1]:r for r in proof["annual"]}
        if len(by_year)!=5 or len(h["history"])!=5 or proof.get("annual_reported_carry_matches")!=[True]*4:
            raise ValueError("incomplete annual source or continuity")
        dates=[r["report"]["periodEnd"] for r in h["history"]]
        if dates!=sorted(by_year):
            raise ValueError("archived years are not aligned")
        old,new,rows=[],[],[]
        for r in h["history"]:
            report=r["report"]
            period=report["periodEnd"]
            s=by_year[period]
            if s["doc_id"]!=report["docID"] or (report.get("secCode") or "")[:4]!=code:
                raise ValueError("annual filing identity mismatch")
            before,after=cases(r,s,rules)
            old.append(before)
            new.append(after)
            rows.append({"period":period,"doc_id":s["doc_id"],"before":before,"after":after})
        baseline_ev=number(h["market_cap"])+old[-1]["closing_debt_yen"]-number(h["history"][-1]["current"]["cash_equivalents"])
        updated_ev=baseline_ev + new[-1]["closing_debt_yen"] - old[-1]["closing_debt_yen"]
        if min(baseline_ev,updated_ev)<=0:
            raise ValueError("non-positive enterprise value")
        old[-1]["ep_ev"]=old[-1]["ep_yen"]/baseline_ev
        new[-1]["ep_ev"]=new[-1]["ep_yen"]/updated_ev
        near(old[-1]["ep_yen"],f["annual_ep"],"reported annual EP")
        near(old[-1]["ep_ev"],f["annual_ep_ev"],"reported annual EP / EV")
        oy,ob=annual_gates(old,rules["annual"])
        ny,nb=annual_gates(new,rules["annual"])
        for k,v in ob.items():
            if f["checks"].get(k) is not v:
                raise ValueError("reported annual gate didn't match: "+k)
        result[code]={"rows":rows,"annual_growth_before":oy,"annual_growth_after":ny,
           "annual_checks_before":ob,"annual_checks_after":nb,
           "changed_annual_checks":[k for k in ob if ob[k]!=nb[k]],
           "grade_s_annual_ep_ev_before":old[-1]["ep_ev"]>=rules["s"]["ep_ev_min"],
           "grade_s_annual_ep_ev_after":new[-1]["ep_ev"]>=rules["s"]["ep_ev_min"],
           "grade_s_annual_roic_before":old[-1]["roic"]>=rules["s"]["roic_min"],
           "grade_s_annual_roic_after":new[-1]["roic"]>=rules["s"]["roic_min"],
           "formal_status_unchanged":f["formal_status"],"official_pass":None}
    return dict(version="EP_ANNUAL_DEBT_REPLAY_V1",asof=EXPECTED_ASOF,rows=result,
           quality="ANNUAL_RESEARCH_REPLAY_ONLY",official_pass_count=None,
           limitations=["Only annual debt was replaced. TTM, operating income, cash, market cap and other inputs were not updated.",
                        "Recalculation is tied to the dated archived research cohort; it is not an official EP rating."])


def main():
    p=ArgumentParser()
    for name in ("history","evidence","formal","rules","output"):
        p.add_argument(name,type=Path)
    x=p.parse_args()
    load=lambda p:json.loads(p.read_text(encoding="utf-8"))
    result=audit(load(x.history),load(x.evidence),load(x.formal),load(x.rules))
    x.output.parent.mkdir(parents=True,exist_ok=True)
    x.output.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    for code,r in result["rows"].items():
        before,after=(r["rows"][-1][k] for k in ("before","after"))
        print("Annual replay",code,json.dumps({"ep_before":before["ep_yen"],"ep_after":after["ep_yen"],
            "ep_ev_before":before["ep_ev"],"ep_ev_after":after["ep_ev"],
            "ep_growth_before":r["annual_growth_before"],"ep_growth_after":r["annual_growth_after"],
            "s_annual_ep_ev_before":r["grade_s_annual_ep_ev_before"],"s_annual_ep_ev_after":r["grade_s_annual_ep_ev_after"],
            "changed_annual_checks":r["changed_annual_checks"]},allow_nan=False))

if __name__=="__main__":
    main()
