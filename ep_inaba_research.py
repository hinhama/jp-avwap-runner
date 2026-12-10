"""Source-based research envelopes for 9934, without inferring complete debt."""
from argparse import ArgumentParser
from pathlib import Path
import json

from ep_ttm_debt_shadow import end_weight

ASOF="2026-12-07"
M=1_000_000
SOURCES={
    "interim":"https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/S100ZFJ5.pdf",
    "forecast":"https://www2.jpx.co.jp/disc/99340/140120261029560152.pdf",
    "interim_period":"2026-09-30","forecast_period":"2027-03-31","forecast_disclosed":"2026-10-30",
}
BALANCE_M={"shareholders_equity":189089,"accumulated_oci":21851,"cash_equivalents":81063,
           "short_loans":244,"other_current_liabilities":8171,"other_noncurrent_liabilities":12244,
           "total_liabilities":105168}
OP_M=37000


def cases(annual_ep, ttm, rules):
    b=BALANCE_M
    forecast_nopat=OP_M*M*(1-rules["tax_rate"])
    cap_ex_debt=(b["shareholders_equity"]+b["accumulated_oci"]-b["cash_equivalents"])*M
    gate=annual_ep*(1+rules["forecast"]["ep_growth_vs_annual_min"])
    baseline=ttm["cases"]["march_only"]
    base_debt=ttm["archived"]["current_interim_debt_yen"]
    base_ev=baseline["ep_yen"]/baseline["ep_ev"]
    base_prior=baseline["ep_yen"]/(1+baseline["ep_yoy"])
    w=end_weight(SOURCES["interim_period"])
    limits={
        "published_short_loans_only":b["short_loans"]*M,
        # Treat every yen in both 'other' lines as interest-bearing. For
        # printed million-yen truncation reserve one million per line.
        "all_other_liabilities_buckets":(b["short_loans"]+b["other_current_liabilities"]+
                                        b["other_noncurrent_liabilities"]+3)*M,
        # Deliberately extreme envelope: treat all recognized liabilities as debt.
        "all_recognized_liabilities":(b["total_liabilities"]+1)*M}
    rows={}
    for name,debt in limits.items():
        d=debt-base_debt
        if base_ev+d <= 0:
            raise ValueError("invalid enterprise value")
        ep=forecast_nopat-rules["wacc"]*(cap_ex_debt+debt)
        ttm_ep=baseline["ep_yen"]-rules["wacc"]*w*d
        ttm_growth=ttm_ep/base_prior-1
        ttm_ratio=ttm_ep/(base_ev+d)
        stress=baseline["stress_ep_yen"]-rules["stress_wacc"]*w*d
        tr=rules["ttm"]
        rows[name]=dict(assumed_interim_debt_yen=debt,forecast_ep_yen=ep,
                        forecast_ep_yoy=ep/annual_ep-1,forecast_numeric_pass=ep>0 and ep>=gate,
                        ttm_ep_yen=ttm_ep,ttm_ep_yoy=ttm_growth,ttm_ep_ev=ttm_ratio,
                        ttm_numeric_pass=(ttm_growth>=tr["growth_min"] and ttm_ratio>=tr["ep_ev_min"] and stress>0))
    return {"forecast_ep_growth_debt_ceiling_yen":(forecast_nopat-gate)/rules["wacc"]-cap_ex_debt,
            "annual_ep_yen":annual_ep,"cases":rows}


def build(annual,ttm,rules):
    if (annual["asof"],ttm["asof"],rules["version"])!=(ASOF,ASOF,"EP_HUNTER_V1"):
        raise ValueError("invalid frozen basis")
    row=annual["rows"]["9934"]
    if not row["five_year_aligned"] or row["periods"][-1]["evidence"]["source_doc_id"]!="S100YFJE":
        raise ValueError("invalid annual source")
    if ttm["rows"]["9934"]["interim_disclosed"]["floor_yen"]!=BALANCE_M["short_loans"]*M:
        raise ValueError("interim disclosed loan differs")
    result=cases(row["periods"][-1]["after"]["ep_yen"],ttm["rows"]["9934"],rules)
    return result|dict(sources=SOURCES,asof=ASOF,balance_sheet_million_yen=BALANCE_M,
                       forecast_operating_profit_million_yen=OP_M,official_pass=None,
                       complete_interim_debt_verified=False,forecast_revision_chain_certified=False,
                       limitations=["Debt grouping scenario is not a verified total. No implied allocation of 'other'.",
                                    "TTM sensitivity changes only Sep 2026 debt; older Sep snapshots stay archived.",
                                    "Forecast uses the 2026-10-30 issuer revision and holds Sep 2026 capital constant."])


def main():
    p=ArgumentParser()
    for k in ("annual","ttm","rules","output"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    out=build(*(json.loads(getattr(a,k).read_text()) for k in ("annual","ttm","rules")))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print("Inaba bounds",json.dumps(out,allow_nan=False))

if __name__=="__main__":
    main()
