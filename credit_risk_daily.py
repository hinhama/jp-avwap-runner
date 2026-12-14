"""Combine independent Nikkei and credit gates; no live account data or orders."""
import argparse,json,math
from collections import Counter
from datetime import datetime,time,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import exchange_calendars as xc
from screening_readiness_manifest import expected_session,JST

VERSION="CREDIT_RISK_V1"
CAP={"A":60_000_000,"B":40_000_000,"C":20_000_000}
TARGET={"A":[45_000_000,55_000_000],"B":[30_000_000,40_000_000],"C":[10_000_000,20_000_000]}
MULT={"A":1.0,"B":.5,"C":0.0}
ORDER={"A":0,"B":1,"C":2}
REQUIRED={"brent","us10y","sp500","boj_usdjpy"}
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def num(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def decision_session(now):
    cal=xc.get_calendar("XTKS")
    local=now.astimezone(JST);d=local.date()
    if local.hour>=16:d+=timedelta(days=1)
    return str(cal.date_to_session(d.isoformat(),direction="next").date())

# Production entries require independently reviewed ICE and US Treasury session
# calendars, a licensed final ICE source, and the exact delivery month. Never
# populate this policy from the receipt under validation. No feed approved yet.
REVIEWED_SESSIONS = {}
SOURCES = {
    "brent": ("ICE_FUTURES_EUROPE", "FINAL_SETTLEMENT"),
    "us10y": ("US_TREASURY", "PAR_YIELD_10Y"),
    "sp500": ("SP_DJI", "SP500_OFFICIAL_CLOSE"),
    "boj_usdjpy": ("BANK_OF_JAPAN", "USDJPY_TOKYO_1700_MID"),
}
US = ZoneInfo("America/New_York")

def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("timestamp_requires_offset")
    return stamp

def previous_session(calendar, day):
    return xc.get_calendar(calendar).date_to_session(day.isoformat(), direction="previous")

def credit_receipt(x,now):
    """Validate trusted-producer receipt metadata; never infer missing data."""
    day = decision_session(now)
    try:
        cutoff = datetime.combine(datetime.fromisoformat(day).date(), time(7, 50), JST)
        if x["decision_session"] != day or x["rule_version"] != "CREDIT_GATE_V2_REPORTED":
            raise ValueError("session_or_rule_mismatch")
        stamp = timestamp(x["observed_at"])
        if stamp.astimezone(JST).date().isoformat() != day or stamp > min(now, cutoff):
            raise ValueError("decision_after_cutoff_or_wrong_date")
        if x["grade"] not in CAP or type(x["forced_c"]) is not bool:
            raise ValueError("invalid_grade")
        if x["forced_c"] and x["grade"] != "C":
            raise ValueError("forced_C_conflict")
        if x.get("hysteresis_confirmed") is not True:
            raise ValueError("hysteresis_unconfirmed")
        fields = x["components"]
        if set(fields) != REQUIRED or not num(x["total_score"]):
            raise ValueError("missing_macro_components")
        reviewed = REVIEWED_SESSIONS.get(day)
        if reviewed is None:
            raise ValueError("treasury_and_ice_session_policy_unconfirmed")
        jp_end = previous_session("XTKS", cutoff.date() - timedelta(days=1))
        jp_cal = xc.get_calendar("XTKS")
        comparison = jp_cal.sessions[jp_cal.sessions.get_loc(jp_end) - 5]
        ny = cutoff.astimezone(US)
        us_end = previous_session("XNYS", ny.date() - timedelta(days=int(ny.hour < 17)))
        dates = {"sp500": str(us_end.date()), "boj_usdjpy": str(jp_end.date()),
                 "brent": reviewed["ice_session"], "us10y": reviewed["treasury_session"]}
        for k, v in fields.items():
            if not num(v.get("score")):
                raise ValueError("missing_macro_evidence:" + k)
            if (v.get("source"), v.get("basis")) != SOURCES[k]:
                raise ValueError("wrong_macro_source_or_basis:" + k)
            if v.get("observation_date") != dates[k]:
                raise ValueError("wrong_macro_session:" + k)
            evidence_at = timestamp(v["evidence_available_at"])
            if evidence_at > stamp or evidence_at.astimezone(JST).date() < datetime.fromisoformat(dates[k]).date():
                raise ValueError("late_or_invalid_macro_evidence:" + k)
        if fields["brent"].get("delivery_month") != reviewed["ice_delivery_month"]:
            raise ValueError("wrong_brent_delivery_month")
        if (fields["boj_usdjpy"].get("comparison_date") != str(comparison.date())
                or fields["boj_usdjpy"].get("comparison_basis") != SOURCES["boj_usdjpy"][1]):
            raise ValueError("wrong_boj_comparison")
        if not math.isclose(sum(v["score"] for v in fields.values()), x["total_score"], rel_tol=0, abs_tol=1e-8):
            raise ValueError("macro_score_mismatch")
        return dict(status="REPORTED_CURRENT", grade=x["grade"], decision_session=day,
                    observed_at=x["observed_at"], decision_cutoff=cutoff.isoformat(),
                    total_score=x["total_score"], forced_c=x["forced_c"])
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as e:
        return dict(status="UNKNOWN", grade=None, reason=str(e)[:150], decision_session=day)

def combine(nikkei,credit):
    g=credit.get("grade") if credit.get("status")=="REPORTED_CURRENT" else None
    if nikkei not in CAP: return dict(grade=None,new_long_multiplier=0,policy_cap=None,target_range=None,reason="nikkei_unknown")
    if g not in CAP:
        return dict(grade=None,new_long_multiplier=0,policy_cap=None,target_range=None,
                    reason="credit_unknown",conservative_nikkei_cap=CAP[nikkei])
    effective=max((nikkei,g),key=ORDER.get)
    return dict(grade=effective,new_long_multiplier=MULT[effective],policy_cap=CAP[effective],
                target_range=TARGET[effective],reason="stricter_gate")

def size_position(levels,gate,account):
    """Local-only hypothetical sizing. Explicit current values required; no account persistence."""
    out=dict(status="HOLD",shares=None,notional=None,planned_loss=None,buy_permission=False)
    if gate.get("new_long_multiplier",0)<=0:return dict(out,reason="market_gate")
    if not isinstance(account,dict):return dict(out,reason="account_not_provided")
    keys=("net_equity","existing_credit_notional","pending_credit_notional","broker_available_credit",
          "broker_reserve_required","existing_open_risk","risk_budget_pct")
    if any(not num(account.get(k)) for k in keys):return dict(out,reason="account_input_missing")
    equity,existing,pending,available,reserve,used,riskpct=(account[k] for k in keys)
    if equity<=0 or min(existing,pending,available,reserve,used)<0 or not 0<riskpct<=.01:
        return dict(out,reason="invalid_account_input")
    if account.get("margin_safety_confirmed") is not True:return dict(out,reason="margin_safety_unconfirmed")
    if not levels or not all(num(levels.get(k)) for k in ("limit","stop","target1")):
        return dict(out,reason="invalid_levels")
    e,s,t=(levels[k] for k in ("limit","stop","target1"))
    if not 0<s<e<t or (t-e)/(e-s)<1.999999:return dict(out,reason="invalid_rr")
    # Both broker and policy headroom, with explicit unspent reserve; not a guarantee against margin calls.
    headroom=max(0,min(gate["policy_cap"]-existing-pending,available-reserve))
    risk=max(0,equity*riskpct-used)*gate["new_long_multiplier"]
    # Include 0.2% round-trip and a 1% entry-notional adverse gap reserve (not a bound on loss).
    risk_per_share=e-s+.012*e
    units=math.floor(min(headroom/e,risk/risk_per_share)/100)*100
    if units<100:return dict(out,reason="insufficient_one_lot",policy_headroom=headroom)
    return dict(out,status="REVIEW_ONLY",reason="hypothetical_not_broker_order",shares=units,
                notional=units*e,planned_loss=units*risk_per_share,policy_headroom=headroom,
                loss_budget=risk)

def collect(root,now):
    root=Path(root);x=read(root/"execution_review/latest.json");m=read(root/"final_candidates/latest.json")
    asof=expected_session(now)
    if x["asof"]!=asof or m["asof"]!=asof or x["regime"]!=m["regime"] or x["attempted"]!=m["watch_count"]:
        raise ValueError("stale or mismatched execution source")
    if {r["code"] for r in x["rows"]}!={r["code"] for r in m["rows"]}:raise ValueError("candidate mismatch")
    p=root/"credit_gate/latest.json"
    try:c=credit_receipt(read(p),now)
    except (OSError,ValueError):c=dict(status="UNKNOWN",grade=None,reason="receipt_unavailable",decision_session=decision_session(now))
    g=combine(x["regime"],c)
    rows=[]
    for r in x["rows"]:
        z=size_position(r.get("raw_levels"),g,None)
        if g["new_long_multiplier"]<=0:timing="DEFER_MARKET_OR_CREDIT_UNKNOWN"
        elif r["timing"]!="REVIEW_PRIMARY_IR_AND_BROKER_QUOTE":timing="DEFER_EXECUTION_REVIEW"
        else:timing="REVIEW_ACCOUNT_AND_PRIMARY_EVIDENCE"
        rows.append(dict(code=r["code"],name=r.get("name"),timing=timing,sizing=z,buy_permission=False))
    return dict(version=VERSION,asof=asof,decision_session=decision_session(now),nikkei_grade=x["regime"],
                credit=c,combined=g,credit_facility_limit=80_000_000,account_data_status="NOT_PROVIDED",
                new_credit_capacity=None,new_order_notional=0,attempted=len(rows),
                timing_counts=dict(Counter(r["timing"] for r in rows)),rows=rows,buy_permission=False,
                limitations=["Credit grade is a validated reported receipt, not an independent macro calculation.",
                             "The 80M facility is not equity. Actual broker margin, reserves and positions unknown.",
                             "Hypothetical sizing uses user-provided risk budget (max 1% equity), 100-share lot and gap buffer.",
                             "No actual orders, margin-call guarantee or portfolio allocation authorization."])
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="data");p.add_argument("--output",required=True);a=p.parse_args()
    x=collect(a.root,datetime.now(JST));p=Path(a.output);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in x.items() if k!="rows"},ensure_ascii=False))
