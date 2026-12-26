"""Recover a missed daily chain without changing signal or freshness rules."""
import base64,csv,io,json,subprocess,os,hashlib
from datetime import datetime,time
from pathlib import Path
from urllib.request import urlopen
from screening_readiness_manifest import expected_session,JST
from avwap_retry_policy import retry_candidate,reusable_failed_run

def cmd(*args):
    return subprocess.check_output(args,text=True,stderr=None).strip()
def read(path):
    try:return json.loads(cmd("git","show","origin/main:data/"+path))
    except (subprocess.CalledProcessError,ValueError):return {}
def sync():
    subprocess.run(["git","fetch","origin","main","--quiet"],check=True)
def public_state(day):
    """Distinguish a missing calculation from a pending split publication."""
    base="https://raw.githubusercontent.com/hinhama/jp-avwap-data/"
    try:
        rev=cmd("git","ls-remote","https://github.com/hinhama/jp-avwap-data.git","refs/heads/main").split()[0]
        with urlopen(base+rev+"/data/avwap_market_latest.csv",timeout=30) as f:
            body=f.read()
            rows=list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
        codes=[r.get("code") for r in rows]
        if len(rows)<3000 or len(set(codes))!=len(rows) or any(not c or len(c)!=4 for c in codes):
            return "MISSING"
        if any(r.get("price_date","")>day for r in rows):return "MISSING"
        if sum(r.get("status")=="ok" and r.get("price_date")==day for r in rows)<.95*len(rows):
            return "MISSING"
        with urlopen(base+rev+"/data/avwap_index.json",timeout=25) as f:x=json.load(f)
        if x.get("price_date")==day and x.get("total_rows")==len(rows) and sum(v["count"] for v in x["chunks"].values())==len(rows):
            # New atomic publications have a digest; legacy ones remain readable.
            try:
                with urlopen(base+rev+"/data/avwap_publication.json",timeout=20) as f:receipt=json.load(f)
            except Exception:receipt={}
            if receipt.get("price_date")==day and receipt.get("source_sha256")!=hashlib.sha256(body).hexdigest():return "SPLIT_PENDING"
            return "READY"
        return "SPLIT_PENDING"
    except Exception as e:
        print("Public evidence check unavailable:",type(e).__name__,flush=True)
        return "UNKNOWN"
def full(x,day):
    return (x.get("asof")==day and x.get("quality")=="DIAGNOSTIC_ONLY"
            and x.get("coverage")=="FULL_ATTEMPT" and x.get("universe",0)>=3000
            and x.get("attempted")==x.get("universe") and x.get("usable",0)>0
            and x.get("usable",0)+x.get("unavailable",-1)==x.get("universe")
            and x.get("provider_outage") is False
            and x.get("official_pass_count","missing") is None)
def screening_input_ok(day):
    index = read("screening_input/index.json")
    counts = index.get("counts") or {}
    total = counts.get("total", 0)
    current = counts.get("current", 0)
    return (
        index.get("asof") == day
        and index.get("quality") == "INPUT_ONLY"
        and index.get("official_pass_count", "missing") is None
        and total >= 3000
        and 0 < current <= total
        and current + counts.get("unusable", -1) == total
        and index.get("candidate_count") == counts.get("above_y_s")
        and isinstance(index.get("candidate_count"), int)
        and 0 <= index["candidate_count"] <= current
    )
def td_ok(day):
    x=read("tdnet/index.json");counts=x.get("price_date_counts",{})
    return counts.get(day,0)>=3000 and counts.get(day,0)>=.95*sum(counts.values()) and bool(x.get("run_id"))
def financial_ok(f,day):
    return (f.get("asof")==day and f.get("quality")=="ANNUAL_PROXY_ONLY"
            and f.get("universe",0)>=3000 and sum(f.get("statuses",{}).values())==f["universe"]
            and f.get("official_pass_count","missing") is None)
def ep_ok(day):
    x=read("ep/ep_index.json");f=read("shared_financial/index.json")
    return x.get("asof")==day and financial_ok(f,day) and bool(x.get("run_id"))
def ep_daily_ok(day):
    x=read("ep_formal/daily_index.json")
    return x.get("asof")==day and x.get("fresh") is True and x.get("operational_rule_version")=="EP_HUNTER_V2_ANNUAL" and x.get("coverage")=="FULL_UNIVERSE_ATTEMPT" and x.get("attempted")==x.get("universe") and x.get("universe",0)>=3000
def market_grade(x,day):
    m=x.get("market",{}).get("hysteresis",{})
    return m.get("research_grade") if m.get("asof")==day and m.get("research_grade") in ("A","B","C") else None
def tech_ok(day):
    x=read("technical_diagnostics/index.json")
    f=read("shared_financial/index.json");td=read("tdnet/index.json")
    return (full(x,day) and financial_ok(f,day)
            and x.get("financial_rows")==x["universe"]==f["universe"]
            and x.get("financial_error") is None
            and bool(td.get("run_id")) and x.get("tdnet_run_id")==td["run_id"]
            and market_grade(x,day) is not None)
def div_ok(day):
    x=read("dividend_diagnostics/index.json");p=read("dividend_diagnostics/published_run.json")
    overlay=x.get("market_overlay_counts") or {}
    # A full history scan may finish before the same-session technical scan.
    # Its prices remain valid, but all-missing/stale timing evidence must be refreshed
    # after technical publication before operational dividend evaluation.
    return (full(x,day) and p.get("summary")==x and p.get("collector")==p.get("publish")=="success"
            and bool(p.get("run_id"))
            and x.get("market_overlay_error") is None
            and sum(overlay.values())==x["universe"] and overlay.get("HOLD_MISSING_REGIME",0)==0
            and market_grade(read("technical_diagnostics/index.json"),day) is not None)
def analyst_ok(day):
    x=read("analyst/latest_run.json");s=x.get("summary") or {}
    return x.get("collector")=="success" and s.get("asof")==day and s.get("coverage")=="ELIGIBLE_ATTEMPT" and s.get("eligible")==s.get("attempted") and s.get("consensus_usable",0)>0
def div_proxy_ok(day):
    x=read("dividend_operational/latest.json");counts=x.get("counts") or {}
    receipt=read("dividend_diagnostics/published_run.json")
    grade=market_grade(read("technical_diagnostics/index.json"),day)
    return (x.get("asof")==day and x.get("rule_version")=="HIGH_DIVIDEND_PROXY_V1"
            and x.get("quality")=="FULL_UNIVERSE_CANDIDATE_PROXY"
            and x.get("attempted")==x.get("universe") and x.get("universe",0)>=3000
            and grade is not None and x.get("regime")==grade
            and bool(receipt.get("run_id")) and x.get("dividend_source_run_id")==str(receipt["run_id"])
            and sum(counts.values())==x["universe"]
            and x.get("operational_pass_count")==counts.get("PASS",0)==len(x.get("candidates",[]))
            and x.get("official_pass_count","missing") is None
            and x.get("buy_permission") is False)
def readiness_ok(day):
    x=read("screening_readiness/latest.json");sources=x.get("sources") or {}
    return (x.get("asof")==day and x.get("research_regime") in ("A","B","C")
            and set(sources)=={"technical","dividend","financial","analyst"}
            and all(v.get("valid") is True and v.get("asof")==day for v in sources.values()))
def multi_ok(day):
    x=read("multi_screen/latest.json");s=x.get("sources",{})
    return x.get("asof")==day and all(s.get(k,{}).get("state")=="READY" and s[k].get("asof")==day for k in ("technical","EP","dividend","dividend_operational")) and s.get("analyst",{}).get("state")=="PARTIAL_HISTORY" and s["analyst"].get("asof")==day and x.get("regime") in ("A","B","C")
def final_ok(day):
    x=read("final_candidates/latest.json");m=read("multi_screen/latest.json")
    return x.get("asof")==day and m.get("asof")==day and x.get("regime")==m.get("regime") and x.get("input_count")==sum(r.get("operational_count",0)>=2 for r in m.get("rows",[])) and x.get("watch_count")==len(x.get("rows",[]))
def candidate_match(path,day,count_key):
    x=read(path);f=read("final_candidates/latest.json")
    return x.get("asof")==day and x.get("regime",x.get("nikkei_grade"))==f.get("regime") and x.get(count_key)==f.get("watch_count") and sorted(r.get("code") for r in x.get("rows",[]))==sorted(r.get("code") for r in f.get("rows",[]))
def forward_ok(day):
    x=read("forward/performance.json");s=read("forward/snapshots/"+day+".json")
    return s.get("asof")==day and x.get("capture_status",{}).get("source_session")==day and x.get("capture_status",{}).get("status")=="CAPTURED_OR_EXISTING"
def portfolio_ok(day):
    x=read("forward_portfolio/latest.json");f=read("forward/performance.json")
    return forward_ok(day) and x.get("cohorts")==f.get("cohorts") and x.get("price_cutoff")==f.get("price_cutoff") and x.get("version")=="OPERATIONAL_PORTFOLIO_V1"
def runs(workflow):
    return json.loads(cmd("gh","run","list","--workflow",workflow,"--branch","main","--limit","30","--json","databaseId,status,conclusion,createdAt,event,displayTitle"))
def dispatch(workflow,inputs):
    subprocess.run(["gh","workflow","run",workflow,"--ref","main",*inputs],check=True)
    print("Dispatched",workflow,flush=True)
def launch_decision(history,ready,day):
    if ready:return "READY"
    if any(v["status"]!="completed" for v in history):return "ACTIVE"
    # Count only recovery dispatches, not scheduled runs or developer pilots.
    cutoff=datetime.combine(datetime.fromisoformat(day).date(),time(16),JST)
    attempts=sum(v.get("event")=="workflow_dispatch" and datetime.fromisoformat(v["createdAt"])>=cutoff for v in history)
    return "RETRY_LIMIT" if attempts>=2 else "DISPATCH"
def check_stage(workflow,ready,day,inputs=()):
    if ready:
        print(workflow,"READY",flush=True)
        return True
    action=launch_decision(runs(workflow),False,day)
    if action=="DISPATCH":
        dispatch(workflow,inputs);action="DISPATCHED"
    print(workflow,action,flush=True)
    return action=="READY"
def inspect_avwap_retry(run_id):
    repo=os.environ["GITHUB_REPOSITORY"]
    root=f"repos/{repo}"
    detail=json.loads(cmd("gh","api",f"{root}/actions/runs/{run_id}"))
    jobs=json.loads(cmd("gh","api",f"{root}/actions/runs/{run_id}/jobs?per_page=100"))["jobs"]
    source=json.loads(cmd("gh","api",f"{root}/contents/.github/workflows/market_avwap.yml?ref={detail['head_sha']}"))
    workflow=base64.b64decode(source["content"]).decode("utf-8")
    return reusable_failed_run(detail,jobs,workflow)
def check_market_stage(day):
    workflow="market_avwap.yml"
    history=runs(workflow)
    action=launch_decision(history,False,day)
    if action!="DISPATCH":
        print(workflow,action,flush=True);return False
    candidate=retry_candidate(history,day)
    if candidate is not None:
        try: compatible=inspect_avwap_retry(candidate)
        except (subprocess.CalledProcessError,KeyError,ValueError,OSError):
            compatible=False
        if compatible:
            # GitHub reruns unsuccessful jobs and their dependents on fresh
            # runners. Successful shards from the same run remain available.
            # The original merge/publication date and 95% gates still apply.
            subprocess.run(["gh","run","rerun",str(candidate),"--failed"],check=True)
            print(workflow,"FAILED_JOBS_RERUN",candidate,flush=True)
            return False
    # Older workflows, pilot runs and non-reusable failures need a new run.
    dispatch(workflow,("-f","limit=0"))
    print(workflow,"DISPATCHED",flush=True)
    return False
def tick(day):
    """One bounded reconciliation pass; no long wait or reliance on event-chain depth."""
    sync()
    public=public_state(day)
    print("Public AVWAP",public,day,flush=True)
    if public!="READY":
        if public=="MISSING":check_market_stage(day)
        return False
    # Independent producers may run concurrently. Dependent stages only see published current inputs.
    input_ready=check_stage("screening-input.yml",screening_input_ok(day),day)
    td=check_stage("tdnet-verify-full.yml",td_ok(day),day)
    ep=check_stage("ep-v10-daily.yml",ep_ok(day),day)
    analyst=check_stage("analyst-diagnostics.yml",analyst_ok(day),day,("-f","limit=0"))
    ep_daily=ep and check_stage("ep-hunter-daily.yml",ep_daily_ok(day),day)
    tech=td and ep and check_stage("technical-diagnostics.yml",tech_ok(day),day,("-f","limit=0"))
    div=tech and check_stage("dividend-history.yml",div_ok(day),day,("-f","limit=0"))
    div_proxy=div and check_stage("dividend-operational.yml",div_proxy_ok(day),day)
    if not all((td,ep,analyst,ep_daily,tech,div)):return False
    # Readiness and dividend operational evaluation can refresh in parallel.
    # Do not spend aggregate retries while either prerequisite is stale.
    ready=check_stage("screening-readiness.yml",readiness_ok(day),day)
    if not div_proxy:return False
    # A validated aggregate may already have been published by its own
    # workflow_run trigger. Refresh notification readiness independently;
    # never hold back the audit/execution/portfolio chain in that case.
    multi_ready=multi_ok(day)
    if not ready and not multi_ready:return False
    if not check_stage("multi-screen-daily.yml",multi_ready,day):return False
    final=check_stage("final-candidate-daily.yml",final_ok(day),day)
    forward=check_stage("operational-forward.yml",forward_ok(day),day)
    portfolio=forward and check_stage("operational-portfolio.yml",portfolio_ok(day),day)
    if not final:return False
    audit=check_stage("candidate-avwap-audit.yml",candidate_match("candidate_avwap_audit/latest.json",day,"attempted"),day)
    execution=check_stage("execution-review.yml",candidate_match("execution_review/latest.json",day,"attempted"),day)
    credit=execution and check_stage("credit-risk-daily.yml",candidate_match("credit_risk/latest.json",day,"attempted"),day)
    return all((input_ready,ready,audit,execution,credit,portfolio))
def main():
    day=expected_session(datetime.now(JST))
    complete=tick(day)
    print("Daily recovery chain", "VERIFIED" if complete else "PENDING_OR_BLOCKED",day,flush=True)
    # Incomplete is not success evidence for screening; this process only orchestrates.
    with open(os.environ.get("GITHUB_STEP_SUMMARY","recovery_summary.md"),"a") as f:
        f.write("## Daily recovery: "+("VERIFIED" if complete else "PENDING_OR_BLOCKED")+" — "+day+"\\n")
if __name__=="__main__":main()
