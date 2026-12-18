"""Fail-closed verification of reviewed credit-gate input and publication receipts.

No fetching, automatic source classification, orders, or GitHub writes.
The reviewer must independently establish source content and availability.
calendar_windows() uses the existing source-specific calendars.
"""
from datetime import date, datetime, time, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
from credit_gate_v1 import assess, step, State

VERSION = "CREDIT_GATE_V1_REPORTED"
JP = ZoneInfo("Asia/Tokyo")
KEYS = ("brent", "us10y", "sp500", "boj_usdjpy")
LIMITS = dict(brent=2, us10y=3, sp500=3, boj_usdjpy=2)
DEFINITIONS = dict(brent="ICE_BRENT_SAME_CONTRACT_SETTLEMENT",
                   us10y="TREASURY_PAR_10Y",
                   sp500="SP500_PRICE_RETURN_CLOSE",
                   boj_usdjpy="BOJ_USDJPY_17JST")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def day(s):
    require(isinstance(s,str) and date.fromisoformat(s).isoformat()==s, "invalid_date")
    return date.fromisoformat(s)

def stamp(s):
    require(isinstance(s,str) and s.endswith("+09:00"), "actual_jst_timestamp_required")
    x=datetime.fromisoformat(s)
    require(x.utcoffset()==timedelta(hours=9), "actual_jst_timestamp_required")
    return x

def valid_url(s):
    if not isinstance(s,str):
        return False
    u=urlparse(s)
    return u.scheme=="https" and bool(u.hostname) and not u.username

def domain(s, host):
    h=urlparse(s).hostname or ""
    return h==host or h.endswith("."+host)

def sources(xs, label):
    require(isinstance(xs,list) and bool(xs) and all(valid_url(x) for x in xs),
            label+"_source_urls_required")
    return xs

def exact_keys(obj, keys, label):
    require(isinstance(obj,dict) and set(obj)==set(keys), label+"_schema")

def review_policy(review, session, observed, cutoff):
    require(isinstance(review,dict), "policy_review_missing")
    require(review.get("decision_session")==session, "policy_session_mismatch")
    checked=stamp(review.get("reviewed_at"))
    require(checked.date()==day(session) and checked<=observed, "policy_review_time")
    require(review.get("policy") in ("normal","hawkish","unexpected"), "policy_unconfirmed")
    require(type(review.get("carry_unwind")) is bool, "carry_unconfirmed")
    require(review.get("reviewed_latest_official_news") is True and
            review.get("reviewed_market_reaction") is True, "policy_review_incomplete")
    official=sources(review.get("official_sources"),"policy_official")
    require(any(domain(u,"boj.or.jp") for u in official), "boj_official_required")
    require(any(domain(u,"mof.go.jp") for u in official), "mof_official_required")
    require(all(domain(u,"boj.or.jp") or domain(u,"mof.go.jp") for u in official),
            "nonofficial_policy_source")
    market=sources(review.get("market_sources"),"policy_market")
    for field in ("policy_rationale","carry_rationale","availability_rationale"):
        require(isinstance(review.get(field),str) and bool(review[field].strip()), field+"_required")
    # Explicit as-of evidence, not an assumption that later news existed earlier.
    require(stamp(review.get("available_by"))<=min(observed,cutoff), "policy_after_cutoff")
    return review["policy"],review["carry_unwind"],official+market

def calendar_windows(session):
    from credit_macro_probe import sessions, treasury_sessions, brent_sessions
    d=day(session)
    require(sessions("XTKS",d,1)==[session], "japan_market_closed")
    cutoff=datetime.combine(d,time(7,50),JP)
    us=cutoff.astimezone(ZoneInfo("America/New_York"))
    uk=cutoff.astimezone(ZoneInfo("Europe/London"))
    us_day=us.date()-timedelta(days=int((us.hour,us.minute)<(16,30)))
    oil_day=uk.date()-timedelta(days=int((uk.hour,uk.minute)<(20,30)))
    jp=sessions("XTKS",d-timedelta(days=1),21)
    bond=treasury_sessions(us_day)
    oil=brent_sessions(oil_day)
    windows=dict(brent=[oil[0],oil[-1]],us10y=[bond[0],bond[-1]],
                 sp500=sessions("XNYS",us_day,200),boj_usdjpy=[jp[0],jp[-6],jp[-1]])
    return cutoff,windows,jp[-4:]

def validated_market(market, windows, session, observed, cutoff):
    exact_keys(market,KEYS,"market")
    exact_keys(windows,KEYS,"calendar")
    vals={}
    components={}
    for k in KEYS:
        item=market[k]
        require(isinstance(item,dict) and item.get("confirmed") is True,
                k+"_not_reviewed")
        require(item.get("definition")==DEFINITIONS[k], k+"_wrong_instrument")
        if k=="brent":
            require(isinstance(item.get("contract"),str) and len(item["contract"])==7 and
                    day(item["contract"]+"-01"), "brent_contract_required")
        urls=sources(item.get("sources"),k)
        checked=stamp(item.get("reviewed_at"))
        require(checked.date()==day(session) and checked<=observed, k+"_review_time")
        require(stamp(item.get("available_by"))<=min(observed,cutoff),k+"_after_cutoff")
        require(isinstance(item.get("availability_rationale"),str) and
                bool(item["availability_rationale"].strip()),k+"_availability_basis_required")
        rows=item.get("rows")
        require(isinstance(rows,list) and all(isinstance(x,dict) and set(x)=={"date","value"} for x in rows),
                k+"_rows_missing")
        dates=[x["date"] for x in rows]
        require(dates==windows[k] and len(set(dates))==len(dates),k+"_calendar_mismatch")
        require(len(dates)==dict(brent=2,us10y=2,sp500=200,boj_usdjpy=3)[k],k+"_window_size")
        require(all(day(x)<day(session) for x in dates),k+"_not_previous_session")
        vals[k]=[x["value"] for x in rows]
        components[k]=dict(source=" | ".join(urls),observation_date=dates[-1])
    return vals,components

def raw_grade(r):
    return "C" if r["forced_c"] or r["total_score"]>=6 else "B" if r["total_score"]>=3 else "A"

def validate_receipt(r):
    exact_keys(r,("rule_version","decision_session","observed_at","grade","forced_c",
                  "hysteresis_confirmed","total_score","components"),"receipt")
    require(r["rule_version"]==VERSION,"receipt_version")
    require(stamp(r["observed_at"]).date()==day(r["decision_session"]),"receipt_date")
    require(r["grade"] in ("A","B","C"),"receipt_grade")
    require(type(r["forced_c"]) is bool and r["hysteresis_confirmed"] is True,"receipt_unconfirmed")
    exact_keys(r["components"],KEYS,"receipt_components")
    total=0
    for k in KEYS:
        c=r["components"][k]
        exact_keys(c,("score","source","observation_date"),k+"_receipt")
        require(type(c["score"]) is int and 0<=c["score"]<=LIMITS[k],k+"_score")
        require(isinstance(c["source"],str) and bool(c["source"].strip()),k+"_receipt_source")
        require(day(c["observation_date"])<day(r["decision_session"]),k+"_receipt_observation_date")
        total+=c["score"]
    require(type(r["total_score"]) is int and total==r["total_score"],"receipt_sum")
    require(r["grade"]>=raw_grade(r),"receipt_grade_better_than_raw")
    return r

def prior_state(history, prior_sessions):
    """Reconstruct only the streak from immutable confirmed receipts.
    prior_sessions = preceding four JP exchange sessions, oldest first.
    Missing required receipt => no continuity, never assume a new promotion.
    """
    require(isinstance(history,dict), "history_required")
    require(len(prior_sessions)==4 and len(set(prior_sessions))==4 and
            prior_sessions==sorted(prior_sessions), "prior_calendar_required")
    def get(i):
        session=prior_sessions[i]
        r=history.get(session)
        if r is None: return None
        validate_receipt(r)
        require(r["decision_session"]==session,"history_session_mismatch")
        return r
    p=get(-1)
    if p is None: return State()
    g,raw=p["grade"],raw_grade(p)
    if g=="A" or raw==g: return State(g,0)
    if g=="C":
        q=get(-2)
        return State("C",1) if q and q["grade"]=="C" and raw_grade(q)=="C" else State()
    # B with raw A: promotion day from C counts zero; subsequent A days
    # count up to two. A fourth B/A row cannot be consistent with the rule.
    streak=0
    for i in (-2,-3,-4):
        q=get(i)
        if q is None: return State()
        if q["grade"]=="C": return State("B",streak) if raw_grade(q)!="C" else State()
        if q["grade"]!="B": return State()
        streak+=1
        if streak>2: return State()
        if raw_grade(q)=="B": return State("B",streak)
    return State()

def build_verified(session, observed_at, cutoff, windows, prior_sessions, market, review, history):
    """Pure helper: calendar arguments must be independently established.
    Use prepare() in production to derive calendar windows, not caller guesses.
    """
    observed=stamp(observed_at)
    require(observed.date()==day(session),"decision_observation_mismatch")
    require(cutoff.date()==day(session) and cutoff.utcoffset()==timedelta(hours=9),"cutoff_session")
    require(prior_sessions[-1]==windows["boj_usdjpy"][-1] and
            all(day(d)<day(session) for d in prior_sessions),"prior_calendar_mismatch")
    vals,components=validated_market(market,windows,session,observed,cutoff)
    policy,carry,urls=review_policy(review,session,observed,cutoff)
    components["boj_usdjpy"]["source"]+=" | "+" | ".join(urls)
    a=assess(brent=vals["brent"][-1],brent_5ago=vals["brent"][0],
             us10y=vals["us10y"][-1],us10y_5ago=vals["us10y"][0],
             sp_closes=vals["sp500"],fx=vals["boj_usdjpy"][-1],
             fx_5ago=vals["boj_usdjpy"][1],fx_20ago=vals["boj_usdjpy"][0],
             policy=policy,carry_unwind=carry)
    require(a["input_eligible"] is True,"incomplete_or_policy_safety_hold")
    prev=State() if a["raw_grade"]=="C" else prior_state(history,prior_sessions)
    new=step(prev,a,prev.grade is not None)
    require(new.grade is not None,"hysteresis_unconfirmed")
    for k in KEYS: components[k]["score"]=a["points"][k]
    receipt=dict(rule_version=VERSION,decision_session=session,observed_at=observed_at,
                 grade=new.grade,forced_c=a["forced_c"],hysteresis_confirmed=True,
                 total_score=a["total"],components=components)
    return dict(receipt=validate_receipt(receipt),assessment=a,streak=new.streak)

def prepare(session, observed_at, market, review, history):
    cutoff,windows,prior_sessions=calendar_windows(session)
    return build_verified(session,observed_at,cutoff,windows,prior_sessions,market,review,history)

def publication_plan(receipt, latest, existing_history):
    """Read both actual GitHub files first (None means verified 404, not error).
    No writes here. The caller must save/verify latest, then create/verify history.
    Never overwrite existing history or newer latest; recheck SHA on update.
    """
    validate_receipt(receipt)
    if latest is not None:
        validate_receipt(latest)
        require(latest["decision_session"]<=receipt["decision_session"],"newer_latest_exists")
        if latest["decision_session"]==receipt["decision_session"]:
            require(latest==receipt,"different_same_day_latest")
    if existing_history is not None:
        validate_receipt(existing_history)
        require(existing_history==receipt,"immutable_history_conflict")
        require(latest==receipt,"history_exists_without_matching_latest")
    return dict(write_latest=latest!=receipt,create_history=existing_history is None,
                history_path="data/credit_gate/history/"+receipt["decision_session"]+".json")

if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description="Validate reviewed inputs; never write production JSON")
    parser.add_argument("--input",required=True,help="Local reviewed input JSON (not production state)")
    args=parser.parse_args()
    try:
        p=json.loads(Path(args.input).read_text(encoding="utf-8"))
        exact_keys(p,("session","observed_at","market","review","history"),"review_pack")
        result=prepare(**p)
        print(json.dumps(dict(status="VERIFIED",**result),ensure_ascii=False,allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(status="HOLD",reason=type(exc).__name__+":"+str(exc)),ensure_ascii=False))
        raise SystemExit(2)
