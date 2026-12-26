"""Conservative dividend candidate proxy, not verification of ordinary dividends."""
import argparse,json,math
from collections import Counter
from datetime import datetime,date
from pathlib import Path
from dividend_forecast_gate import number

VERSION="HIGH_DIVIDEND_PROXY_V1"

def operational(row,fin,asof,regime):
    out=dict(rule_version=VERSION,status="NOT_EVALUABLE",grade=None,timing="NOT_ELIGIBLE",
             official_pass=None,buy_permission=False,original_missing=[
                "verified_latest_ordinary_dps","verified_ordinary_yield_history",
                "verified_earnings_payout_ratio","verified_cashflow","verified_current_policy",
                "debt_growth_and_structural_earnings_review","share_basis_verification"])
    if row.get("status")!="ok": return dict(out,reason="price_history_missing")
    if not fin or fin.get("price_date")!=asof: return dict(out,reason="same_session_financial_missing")
    sector=fin.get("sector")
    if not isinstance(sector,str): return dict(out,reason="sector_missing")
    if any(k in sector for k in ("銀行","証券","保険","その他金融","金融","不動産","Financial","Real Estate")):
        return dict(out,status="EXCLUDED",reason="special_sector")
    if fin.get("status")!="ok": return dict(out,reason="annual_financial_incomplete")
    c=row.get("evidence_candidates") or {}
    if not isinstance(c,dict): return dict(out,reason="malformed_dividend_source")
    a=c.get("annual_candidate") or {}
    if not isinstance(a,dict): return dict(out,reason="malformed_annual_candidate")
    cf=a.get("cashflow") or {}
    if not isinstance(cf,dict): return dict(out,reason="malformed_cashflow_candidate")
    if c.get("quality")!="CANDIDATE_ONLY" or c.get("forecast_conflict") is not False or c.get("invalid_records")!=0:
        return dict(out,reason="missing_or_conflicting_source")
    if "special" in (c.get("policy_kinds") or []) or c.get("component_candidates"):
        return dict(out,status="WATCH",reason="special_dividend_review")
    if "policy_change" in (c.get("policy_kinds") or []):
        return dict(out,status="WATCH",reason="policy_change_review")
    # Distinguish absent evidence from malformed dates without accepting an older forecast.
    date_inputs=(("latest_observed_tdnet",c.get("latest_observed_tdnet"),date.fromisoformat),
                 ("fiscal_end_candidate",c.get("fiscal_end_candidate"),date.fromisoformat),
                 ("annual_period_end",a.get("period_end"),date.fromisoformat),
                 ("annual_submitted_jst",a.get("submitted_jst"),lambda x:datetime.fromisoformat(x).date()))
    missing=[name for name,value,_ in date_inputs if value is None or value==""]
    if missing:
        reason=("tdnet_disclosure_missing" if "latest_observed_tdnet" in missing else
                "latest_current_forecast_missing" if "fiscal_end_candidate" in missing else
                "annual_filing_candidate_missing")
        return dict(out,reason=reason,missing_date_fields=missing)
    parsed=[]
    for name,value,parser in date_inputs:
        try:
            parsed.append(parser(value))
        except (TypeError,ValueError):
            return dict(out,reason="malformed_evidence_date",invalid_date_field=name)
    disclosed,fiscal,annual,submitted=parsed
    try:
        day=date.fromisoformat(asof)
        if not (0<=(day-disclosed).days<=180 and day<=fiscal and 0<=(day-annual).days<=550
                and annual<=submitted<=day and annual.isoformat()==fin.get("financial_date")):
            return dict(out,reason="dated_evidence_mismatch")
        if cf.get("quality")!="ANNUAL_FACT_CANDIDATE":
            return dict(out,reason="cashflow_candidate_missing")
        facts=cf.get("fact_status") or {}
        if any(facts.get(k)!="unique" for k in ("cf","cash_dividends_paid")):
            return dict(out,reason="cashflow_fact_ambiguity")
        if not (facts.get("noncurrent_purchase")=="unique" and facts.get("ppe_purchase")==facts.get("intangible_purchase")=="missing"
                or facts.get("noncurrent_purchase")=="missing" and facts.get("ppe_purchase")==facts.get("intangible_purchase")=="unique"):
            return dict(out,reason="capex_fact_ambiguity")
        close,dps,prior,trail=(number(v) for v in (row.get("close"),c.get("forecast_total_dps_candidate"),
                    c.get("prior_total_dps_candidate"),row.get("distribution_365d")))
        ocf,fcf,paid=(number(cf.get(k)) for k in ("operating_cf","fcf_research","dividends_paid_research"))
        op,nopat,eq,assets,debt,cash,turnover,finclose=(number(fin.get(k)) for k in (
                "operating_income","nopat","equity","assets","interest_debt","cash","turnover20","close"))
        if any(x is None for x in (close,dps,prior,trail,ocf,fcf,paid,op,nopat,eq,assets,debt,cash,turnover,finclose)):
            return dict(out,reason="missing_numeric_input")
        if min(close,finclose,assets,paid)<=0 or min(debt,cash,turnover)<0 or abs(finclose/close-1)>.005:
            return dict(out,reason="invalid_or_unaligned_price")
        if dps<=0 or prior<=0 or trail<=0 or dps<prior:
            return dict(out,status="FAIL",reason="no_dividend_or_forecast_cut")
        if dps/prior>1.30 or not .75<=trail/prior<=1.25 or not .75<=trail/dps<=1.25:
            return dict(out,status="WATCH",reason="distribution_or_share_basis_anomaly")
        if close<300 or turnover<100_000_000 or op<=0 or nopat<=0 or eq<=0 or eq/assets<.35 or debt/eq>1:
            return dict(out,status="FAIL",reason="annual_safety_or_liquidity")
        projected_paid=paid*dps/prior
        # NOPAT is not net income, so this is a proxy, never the official payout ratio.
        payout_proxy=projected_paid/nopat
        if ocf<=0 or fcf<=0 or min(ocf,fcf)<projected_paid or payout_proxy>.60:
            return dict(out,status="FAIL",reason="cashflow_or_nopat_payout_proxy")
        avgs=row.get("historical_mean_yields") or {}
        if not all(k in avgs for k in ("1","2","3")):
            return dict(out,reason="three_year_yield_history_missing")
        vals=[number(v) for v in avgs.values()]
        high=number(row.get("historical_yield_p90"))
        if any(v is None or v<0 for v in vals) or high is None or max(vals)<=0 or high<=max(vals):
            return dict(out,reason="distinct_yield_band_missing")
        avg=max(vals); y=dps/close
        out.update(forecast_total_dps=dps,prior_total_dps=prior,forecast_total_yield=y,
                   historical_distribution_mean_max=avg,historical_distribution_p90=high,
                   projected_cash_dividend_proxy=projected_paid,nopat_payout_proxy=payout_proxy,
                   fcf_coverage_proxy=fcf/projected_paid,ocf_coverage_proxy=ocf/projected_paid,
                   annual_period=annual.isoformat(),tdnet_date=disclosed.isoformat(),
                   entry_start=dps/avg,entry_strong=dps/high,source_quality="EXTRACTED_TOTAL_DPS_AND_ANNUAL_CF_CANDIDATES")
        if y<.035 or y<avg: return dict(out,status="FAIL",reason="yield_gate")
        out["grade"]="STRONG_PROXY" if y>=high else "START_PROXY"
        out["status"]="PASS"
        out["stages"]=[dict(price=dps/avg+(dps/high-dps/avg)*f,allocation=w)
                       for f,w in zip((0,.25,.5,.75,1),(.10,.15,.20,.25,.30))]
        overlay=row.get("market_overlay") or {}
        if regime not in ("A","B"): out["timing"]="DEFER_MARKET"
        elif overlay.get("regime")!=regime or overlay.get("avwap_grade") not in ("A","A+") or overlay.get("e_verified") is not True:
            out["timing"]="WATCH_AVWAP"
        else: out["timing"]="REVIEW_PRIMARY_EVIDENCE"
        return out
    except (KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError) as exc:
        return dict(out,reason="invalid_input:"+str(exc)[:100])

def build(root,full,asof,technical_full,diagnostics=None):
    from financial_shared_reader import load
    from screening_readiness_manifest import build as readiness
    root=Path(root); full=Path(full)
    idx=json.loads((full/"index.json").read_text())
    published=json.loads((root/"dividend_diagnostics/index.json").read_text())
    rows=json.loads((full/"all.json").read_text())
    receipt=json.loads((root/"dividend_diagnostics/published_run.json").read_text())
    if (idx!=published or idx.get("asof")!=asof or idx.get("coverage")!="FULL_ATTEMPT"
        or idx.get("provider_outage") is not False or idx.get("official_pass_count") is not None
        or idx.get("attempted")!=idx.get("universe") or len(rows)!=idx.get("universe")
        or len({r["code"] for r in rows})!=len(rows)
        or sum(r.get("status")=="ok" for r in rows)!=idx.get("usable")):
        raise ValueError("stale, partial or mismatched dividend snapshot")
    if (receipt.get("collector")!="success" or receipt.get("publish")!="success"
        or not receipt.get("run_id") or receipt.get("summary")!=published):
        raise ValueError("dividend publication receipt mismatch")
    fin=load(root/"shared_financial",asof)
    if set(fin)!={r["code"] for r in rows}: raise ValueError("financial universe mismatch")
    ready=readiness(root,asof)
    if not all(ready["sources"][k]["valid"] for k in ("dividend","technical","financial")):
        raise ValueError("required source not ready")
    regime=ready["research_regime"]
    from dividend_market_overlay import load_published, assess
    tech_run,market,technical=load_published(root/"technical_diagnostics",technical_full,asof,set(fin))
    # Recompute from the exact published full technical evidence, not the early collector overlay.
    if regime not in ("A","B","C") or market.get("hysteresis",{}).get("research_grade")!=regime:
        raise ValueError("technical regime disagrees with readiness")
    rows=[dict(r,market_overlay=assess(technical[r["code"]],market,asof)) for r in rows]
    overlay=Counter(r["market_overlay"]["timing_research"] for r in rows)
    if sum(overlay.values())!=idx["universe"] or overlay.get("HOLD_MISSING_REGIME",0) or any(
        r["market_overlay"]["regime"]!=regime for r in rows):
        raise ValueError("same-session dividend timing overlay unavailable")
    results=[dict(code=r["code"],name=r.get("name"),close=r.get("close"),
                  **operational(r,fin.get(r["code"]),asof,regime)) for r in rows]
    if diagnostics is not None:
        diagnostics.update(asof=asof,universe=len(rows),technical_run_id=tech_run,dividend_source_run_id=str(receipt["run_id"]),
                           rows=[{k:r[k] for k in ("code","status","reason","missing_date_fields","invalid_date_field") if k in r} for r in results])
    passes=sorted([r for r in results if r["status"]=="PASS"],
                  key=lambda r:(r["grade"]!="STRONG_PROXY",-r["forecast_total_yield"],r["code"]))
    return dict(rule_version=VERSION,asof=asof,quality="FULL_UNIVERSE_CANDIDATE_PROXY",
                universe=len(rows),attempted=len(rows),dividend_source_run_id=str(receipt["run_id"]),counts=dict(Counter(r["status"] for r in results)),
                reasons=dict(Counter(r.get("reason","pass") for r in results)),
                grades=dict(Counter(r["grade"] for r in passes)),timing=dict(Counter(r["timing"] for r in passes)),
                regime=regime,technical_run_id=tech_run,market_overlay_source="MATCHING_FULL_TECHNICAL_PUBLICATION",operational_pass_count=len(passes),official_pass_count=None,buy_permission=False,
                candidates=passes)

if __name__=="__main__":
    from screening_readiness_manifest import expected_session,JST
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--full",required=True)
    p.add_argument("--technical-full",required=True);p.add_argument("--output",required=True);p.add_argument("--diagnostics-output");p.add_argument("--asof");a=p.parse_args()
    diagnostics={} if a.diagnostics_output else None
    x=build(a.root,a.full,a.asof or expected_session(datetime.now(JST)),a.technical_full,diagnostics)
    if diagnostics is not None:
        dest=Path(a.diagnostics_output);dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(diagnostics,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    path=Path(a.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in x.items() if k!="candidates"},ensure_ascii=False))
