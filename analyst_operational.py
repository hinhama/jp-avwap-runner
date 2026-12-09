"""Analyst vendor-data operational proxy. Independent of original formal 100-point rule."""
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
from analyst_hunter_diagnostics import assess,number

VERSION="ANALYST_HUNTER_PROXY_V1"
JST=ZoneInfo("Asia/Tokyo")

def operational(item,tech,asof,regime):
    result=dict(rule_version=VERSION,status="NOT_EVALUABLE",score=None,score_max=60,
                grade=None,timing="NOT_ELIGIBLE",official_pass=None,buy_permission=False,
                original_missing=["verified_estimate_freshness","verified_common_share_basis",
                                  "target_revision_1m_3m","rating_revision","fundamental","technical"])
    if not item or item.get("quote_aligned") is not True or item.get("currency")!="JPY":
        return dict(result,reason="unaligned_or_missing_quote")
    try:
        day=date.fromisoformat(asof)
        observed=datetime.fromisoformat(item["observed_at"])
        if observed.tzinfo is None or not day<=observed.astimezone(JST).date()<=day+timedelta(days=1):
            return dict(result,reason="observation_date_mismatch")
        start=date.fromisoformat(item["split_window_start"])
        end=date.fromisoformat(item["split_window_end"])
        if (item.get("corporate_actions_checked") is not True
            or item.get("split_evidence_quality")!="VENDOR_RESEARCH_ONLY"
            or item.get("split_events")!=[] or end!=day or (end-start).days<90):
            return dict(result,reason="unverified_or_recent_split")
    except (KeyError,ValueError,TypeError):
        return dict(result,reason="missing_observation_or_split_evidence")
    x=assess(item); points={k:x["points"][k] for k in ("consensus","coverage","upside","eps_revision")}
    if any(v is None for v in points.values()):
        return dict(result,reason="missing_consensus_or_eps",points=points)
    score=sum(points.values()); upside=x["upside"]; eps=number(item.get("eps_revision_1m"))
    result.update(score=score,points=points,upside=upside,eps_revision_1m=eps,
                  grade="S_PROXY" if score>=60 else "A_PROXY" if score>=52 else "WATCH")
    if not (x["basic_gate"] and .15<=upside<=.50 and eps>0 and score>=52):
        return dict(result,status="FAIL",reason="consensus_upside_eps_gate")
    # The estimates may be stale even when the observation and quote are current.
    # No fundamental or chart condition is inferred from analyst optimism.
    result["status"]="PASS"
    if regime not in ("A","B"):
        result["timing"]="DEFER_MARKET"
    elif not tech or tech.get("status")!="ok":
        result["timing"]="WATCH_MISSING_TECHNICAL"
    else:
        tc=number(tech.get("close")); ac=number(item.get("close"))
        turnover=number(tech.get("turnover20")); rs=number((tech.get("relative_strength") or {}).get("20"))
        ma=number((tech.get("ma") or {}).get("25"))
        if not tc or not ac or abs(tc/ac-1)>.005 or ma is None or turnover is None or rs is None:
            result["timing"]="WATCH_MISSING_OR_UNALIGNED_TECHNICAL"
        elif tc<300 or turnover<100_000_000 or tc<ma or rs<=0:
            result["timing"]="WATCH_TECHNICAL"
        else:
            result["timing"]="REVIEW_FUNDAMENTALS_AND_ESTIMATES"
    return result
