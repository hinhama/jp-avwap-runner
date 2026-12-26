"""Same-session multi-method evidence, not a trading signal or proprietary certification."""
import argparse
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

from screening_readiness_manifest import build, expected_session, JST
from analyst_hunter_diagnostics import assess
from analyst_operational import operational as analyst_operational, VERSION as ANALYST_VERSION

METHODS = ("EP", "Fujiko4", "Pattern-0", "2W", "Kabu-oji", "HighDividend", "AnalystHunter")
VERSION = "MULTI_SCREEN_V1"

def read(root, path):
    return json.loads((root / path).read_text(encoding="utf-8"))

def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def keyed(rows):
    if not isinstance(rows, list):
        raise ValueError("expected row list")
    out = {}
    for row in rows:
        code = row.get("code")
        if not isinstance(code, str) or len(code) != 4 or code in out:
            raise ValueError("invalid or duplicate code")
        out[code] = row
    return out

def collect(root, asof):
    root = Path(root)
    readiness = build(root, asof)
    sources = readiness["sources"]
    statuses = {}
    tech, ep, dividend, analyst = {}, {}, {}, {}
    universe = None
    def valid(name):
        return sources[name]["valid"] is True
    def status(name, state, **kwargs):
        statuses[name] = dict(state=state, **kwargs)
    if valid("technical"):
        try:
            idx = read(root, "technical_diagnostics/index.json")
            parts = idx["parts"]
            if not isinstance(parts, list) or len(parts) != len(set(parts)):
                raise ValueError("invalid technical parts")
            rows = [r for p in parts for r in read(root, "technical_diagnostics/" + p)]
            tech = keyed(rows)
            if len(tech) != idx["watch_count"] or len(tech) > idx["usable"] or any(r.get("status") != "ok" for r in rows):
                raise ValueError("technical watch coverage mismatch")
            universe = idx["universe"]
            status("technical", "READY", asof=asof, rows=len(tech), scope="PUBLISHED_WATCH_ROWS", universe=universe,
                   note="Non-watch technical rows are not stored; missing prices and overlays remain unknown.")
        except (OSError, ValueError, KeyError, TypeError) as e:
            tech = {}
            status("technical", "UNAVAILABLE", reason=str(e))
    else:
        status("technical", "STALE_OR_INCOMPLETE", asof=sources["technical"]["asof"])
    if valid("financial"):
        try:
            idx = read(root, "ep_formal/daily_index.json")
            if not (idx["asof"] == asof == idx["expected_asof"] and idx["fresh"] is True
                    and idx["operational_rule_version"] == "EP_HUNTER_V2_ANNUAL"
                    and idx["coverage"] == "FULL_UNIVERSE_ATTEMPT"
                    and idx["universe"] == sources["financial"]["universe"] == idx["attempted"]):
                raise ValueError("EP stale or incomplete")
            ep = keyed(read(root, "ep_formal/operational_candidates.json"))
            if len(ep) != idx["operational_confirmed_pass_count"] or any(
                r.get("operational_pass") is not True or r.get("operational_grade") not in ("S", "A") for r in ep.values()):
                raise ValueError("EP candidate count or grade mismatch")
            status("EP", "READY", asof=asof, rows=len(ep))
        except (OSError, ValueError, KeyError, TypeError) as e:
            ep = {}
            status("EP", "UNAVAILABLE", reason=str(e))
    else:
        status("EP", "STALE_OR_INCOMPLETE")
    if valid("dividend") and tech:
        try:
            idx = read(root, "dividend_diagnostics/index.json")
            # Published dividend parts contain watch rows only, 50 per part.
            n = idx["watch_count"]
            dividend = keyed([r for i in range((n+49)//50)
                              for r in read(root, f"dividend_diagnostics/part-{i:03d}.json")])
            if len(dividend) != n or any(r.get("watch") is not True or r.get("status") != "ok" for r in dividend.values()):
                raise ValueError("dividend watch coverage mismatch")
            status("dividend", "READY", asof=asof, rows=n)
        except (OSError, ValueError, KeyError, TypeError) as e:
            dividend = {}
            status("dividend", "UNAVAILABLE", reason=str(e))
    else:
        status("dividend", "STALE_OR_INCOMPLETE", asof=sources["dividend"]["asof"])
    if valid("analyst"):
        try:
            history = read(root, "analyst/history.json")
            analyst = {c: days[asof] for c, days in history.items() if asof in days}
            status("analyst", "PARTIAL_HISTORY", asof=asof, rows=len(analyst),
                   note="Stored same-session aligned target observations only; absence is unknown.")
        except (OSError, ValueError, KeyError, TypeError) as e:
            analyst = {}
            status("analyst", "UNAVAILABLE", reason=str(e))
    else:
        status("analyst", "STALE_OR_INCOMPLETE", asof=sources["analyst"]["asof"])
    divop={}
    if statuses.get("dividend",{}).get("state")=="READY":
        try:
            dx=read(root,"dividend_operational/latest.json")
            receipt=read(root,"dividend_diagnostics/published_run.json")
            if not (dx.get("asof")==asof and dx.get("rule_version")=="HIGH_DIVIDEND_PROXY_V1"
                    and dx.get("quality")=="FULL_UNIVERSE_CANDIDATE_PROXY" and dx.get("universe")==universe==dx.get("attempted")
                    and dx.get("official_pass_count") is None and sum(dx["counts"].values())==universe
                    and dx.get("regime")==readiness["research_regime"]
                    and receipt.get("summary")==read(root,"dividend_diagnostics/index.json")
                    and receipt.get("collector")==receipt.get("publish")=="success"
                    and bool(receipt.get("run_id")) and dx.get("dividend_source_run_id")==str(receipt["run_id"])):
                raise ValueError("dividend operational snapshot mismatch")
            divop=keyed(dx["candidates"])
            if len(divop)!=dx["operational_pass_count"] or len(divop)!=dx["counts"].get("PASS",0) or any(
                    r.get("status")!="PASS" or r.get("grade") not in ("START_PROXY","STRONG_PROXY") for r in divop.values()):
                raise ValueError("dividend operational count mismatch")
            status("dividend_operational","READY",asof=asof,rows=len(divop))
        except (OSError,ValueError,KeyError,TypeError) as e:
            divop={}
            status("dividend_operational","UNAVAILABLE",reason=str(e))
    else:
        status("dividend_operational","STALE_OR_INCOMPLETE")
    # No formal promotion from diagnostic flags. A strict EP cohort pass is
    # evidence for that method only, and never double-counted with operational EP.
    strict = readiness["methods"]["EP"].get("formal_cohort", {})
    formal_ep = set(strict.get("passed_codes", []))
    if statuses["technical"]["state"] != "READY":
        formal_ep = set()
    analyst_results={code:analyst_operational(a,tech.get(code),asof,readiness['research_regime']) for code,a in analyst.items()}
    analyst_passes=[dict(code=code,**x) for code,x in sorted(analyst_results.items()) if x['status']=='PASS']
    rows = []
    for code in sorted(set(tech) | set(ep) | set(analyst) | set(dividend) | set(divop)):
        t = tech.get(code, {})
        if t.get("status") != "ok":
            t = {}
        evidence = {}
        def add(method, tier, label, **fields):
            evidence[method] = dict(tier=tier, label=label, **fields)
        if code in ep:
            e = ep[code]
            add("EP", "OPERATIONAL", e["operational_grade"],
                ep_ev=e.get("annual_ep_ev"), roic=e.get("annual_roic"))
        if code in formal_ep:
            old = evidence.get("EP", {})
            add("EP", "FORMAL", "V1_COHORT_PASS", operational_grade=old.get("label"),
                ep_ev=old.get("ep_ev"), roic=old.get("roic"))
        f = t.get("fujiko_inputs") or {}
        op = t.get("fujiko_operational") or {}
        if op.get("rule_version") == "FUJIKO_4_APPROX_V1" and op.get("status") == "PASS" and op.get("grade") in ("ACE", "A"):
            add("Fujiko4", "OPERATIONAL", op["grade"], sepa_count=op.get("sepa_count"), timing=op.get("timing"), rsr_proxy=op.get("rsr_proxy"))
        elif f.get("research_watch") is True:
            add("Fujiko4", "RESEARCH", f.get("research_phase") or "WATCH",
                rsr_proxy=f.get("rsr_proxy"), freshness=f.get("freshness"))
        # Count only actionable-direction research stages, not completed shapes
        # alone, short patterns, or several patterns on the same stock.
        ps = []
        for p in t.get("patterns", []):
            a = p.get("assessment") or {}
            lev = a.get("levels") or {}
            stage = a.get("research_stage")
            if p.get("side") == "long" and stage in ("P3_RESEARCH", "P4_RESEARCH", "P5_RESEARCH") and lev.get("rr_at_least_2") is True:
                ps.append(dict(pattern=p.get("pattern"), stage=stage, rr=lev.get("rr_proxy")))
        pop = t.get("pattern_operational") or {}
        if pop.get("rule_version") == "PATTERN_0_APPROX_V1" and pop.get("status") == "PASS" and pop.get("stage") in ("P4", "P5"):
            add("Pattern-0", "OPERATIONAL", pop["stage"], score=pop.get("score"), grade=pop.get("grade"), timing=pop.get("timing"), levels=pop.get("levels"))
        elif ps:
            ps.sort(key=lambda p: (p["stage"], p["rr"] if finite(p["rr"]) else 0), reverse=True)
            add("Pattern-0", "RESEARCH", ps[0]["stage"], patterns=ps)
        twop=t.get("two_week_operational") or {}
        if readiness["methods"]["2W"]["data_status"] == "FULL_RESEARCH_INPUT" and twop.get("rule_version")=="TWO_WEEK_DAILY_PROXY_V1" and twop.get("status")=="PASS":
            add("2W","OPERATIONAL",twop.get("grade"),score=twop.get("score"),timing=twop.get("timing"),levels=twop.get("levels"))
        elif readiness["methods"]["2W"]["data_status"] == "FULL_RESEARCH_INPUT" and (t.get("two_week_research") or {}).get("research_watch") is True:
            add("2W", "RESEARCH", "WATCH")
        # Kabu-oji research_overlap already embeds Fujiko; show it but exclude
        # from independent method count to avoid mechanical double counting.
        kop=t.get("kabuoji_operational") or {}
        if readiness["methods"]["Kabu-oji"]["data_status"] == "FULL_RESEARCH_INPUT" and kop.get("rule_version")=="KABUOJI_PROXY_V1" and kop.get("status")=="PASS":
            # Shares annual EP and trend inputs with EP/Fujiko; not an independent vote.
            add("Kabu-oji","OPERATIONAL",kop.get("grade"),score=kop.get("score"),score_max=60,timing=kop.get("timing"),counted=False)
        elif readiness["methods"]["Kabu-oji"]["data_status"] == "FULL_RESEARCH_INPUT" and (t.get("kabuoji_research") or {}).get("research_overlap") is True:
            add("Kabu-oji", "RESEARCH", "DEPENDENT_OVERLAP", counted=False)
        if code in divop:
            d=divop[code]
            add("HighDividend","OPERATIONAL",d["grade"],forecast_total_yield=d.get("forecast_total_yield"),
                entry_start=d.get("entry_start"),entry_strong=d.get("entry_strong"),timing=d.get("timing"),
                nopat_payout_proxy=d.get("nopat_payout_proxy"),fcf_coverage_proxy=d.get("fcf_coverage_proxy"))
        elif code in dividend:
            d = dividend[code]
            add("HighDividend", "RESEARCH", "TRAILING_YIELD_WATCH", trailing_yield=d.get("trailing_yield"))
        if code in analyst:
            a = analyst[code]
            aop=analyst_results[code]
            if aop["status"]=="PASS":
                add("AnalystHunter","OPERATIONAL",aop["grade"],score=aop["score"],score_max=60,timing=aop["timing"],
                    analysts=a.get("analyst_count"),consensus=a.get("consensus_5_bullish"),upside=aop["upside"],eps_revision_1m=aop["eps_revision_1m"])
            elif a.get("quote_aligned") is True and assess(a)["basic_gate"]:
                add("AnalystHunter", "RESEARCH", "BASIC_GATE",
                    analysts=a.get("analyst_count"), consensus=a.get("consensus_5_bullish"),
                    upside=assess(a)["upside"], eps_revision_1m=a.get("eps_revision_1m"))
        count = Counter(v["tier"] for v in evidence.values() if v.get("counted", True))
        total = sum(count.values())
        if total < 2:
            continue
        av = (t.get("avwap") or {}).get("grade_diagnostics") or {}
        rows.append(dict(code=code, name=t.get("name") or divop.get(code,{}).get("name") or dividend.get(code,{}).get("name"), close=t.get("close") if t else divop.get(code,{}).get("close",dividend.get(code,{}).get("close")),
                         evidence=evidence, formal_count=count["FORMAL"],
                         operational_count=count["OPERATIONAL"], research_count=count["RESEARCH"],
                         overlap_count=total, avwap_research_grade=av.get("research_grade"),
                         relative_strength20=(t.get("relative_strength") or {}).get("20"),
                         turnover20=t.get("turnover20"), buy_permission=False))
    # Evidence hierarchy before count; no return forecast or optimization claim.
    rows.sort(key=lambda r: (-r["formal_count"], -r["operational_count"], -r["overlap_count"],
                             -(r["relative_strength20"] if finite(r["relative_strength20"]) else -1e9), r["code"]))
    regime = readiness["research_regime"] if statuses["technical"]["state"] == "READY" else None
    return dict(version=VERSION, asof=asof, quality="MIXED_EVIDENCE_NOT_BUY_SIGNAL",
                sources=statuses, universe=universe, regime=regime,
                timing="DEFER" if regime not in ("A", "B") else "REVIEW_ONLY",
                official_multi_pass_count=None, confirmed_formal_overlap_count=sum(r["formal_count"]>=2 for r in rows),
                analyst_operational=dict(rule_version=ANALYST_VERSION,scope="SAME_SESSION_STORED_TARGET_OBSERVATIONS",
                    observed=len(analyst_results),counts=dict(Counter(x["status"] for x in analyst_results.values())),
                    grades=dict(Counter(x["grade"] for x in analyst_passes)),
                    timing=dict(Counter(x["timing"] for x in analyst_passes)),candidates=analyst_passes),
                overlap_count=len(rows), method_counts=dict(Counter(m for r in rows for m in r["evidence"])),
                top10=rows[:10], rows=rows, buy_permission=False,
                notes=["Research hits are not formal passes. Missing/stale evidence is not a fail.",
                       "AVWAP is an overlay, not counted. Kabu-oji dependent overlap is not counted.",
                       "Rank is descriptive evidence priority, not a validated trading strategy."])

def publication_ready(result):
    """Partial evidence remains diagnostic; it must not replace the daily aggregate."""
    sources = result.get("sources") or {}
    expected = {"technical":"READY", "EP":"READY", "dividend":"READY",
                "dividend_operational":"READY", "analyst":"PARTIAL_HISTORY"}
    asof = result.get("asof")
    return (isinstance(asof,str)
            and result.get("regime") in ("A","B","C")
            and all(sources.get(k,{}).get("state")==state
                    and sources[k].get("asof")==asof for k,state in expected.items()))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="data")
    p.add_argument("--asof")
    p.add_argument("--output", required=True)
    a = p.parse_args()
    result = collect(a.root, a.asof or expected_session(datetime.now(JST)))
    path = Path(a.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("rows","top10")}, ensure_ascii=False))
    if not publication_ready(result):
        raise SystemExit("required same-session evidence unavailable; do not publish daily aggregate")

if __name__ == "__main__":
    main()
