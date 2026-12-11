"""Recover a missed daily chain without changing signal or freshness rules."""
import json,subprocess,time,os
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
from screening_readiness_manifest import expected_session,JST

def cmd(*args):
    return subprocess.check_output(args,text=True,stderr=None).strip()
def read(path):
    try:return json.loads(cmd("git","show","origin/main:data/"+path))
    except (subprocess.CalledProcessError,ValueError):return {}
def sync():
    subprocess.run(["git","fetch","origin","main","--quiet"],check=True)
def public_ready(day):
    base="https://raw.githubusercontent.com/hinhama/jp-avwap-data/"
    try:
        rev=cmd("git","ls-remote","https://github.com/hinhama/jp-avwap-data.git","refs/heads/main").split()[0]
        with urlopen(base+rev+"/data/avwap_index.json",timeout=25) as f:x=json.load(f)
        return x.get("price_date")==day and x.get("total_rows",0)>=3000 and sum(v["count"] for v in x["chunks"].values())==x["total_rows"]
    except Exception:return False
def full(x,day):
    return x.get("asof")==day and x.get("coverage")=="FULL_ATTEMPT" and x.get("universe",0)>=3000 and x.get("attempted")==x.get("universe") and x.get("usable",0)>0 and not x.get("provider_outage",True)
def td_ok(day):
    x=read("tdnet/index.json");counts=x.get("price_date_counts",{})
    return counts.get(day,0)>=3000 and counts.get(day,0)>=.95*sum(counts.values()) and bool(x.get("run_id"))
def ep_ok(day):
    x=read("ep/ep_index.json");f=read("shared_financial/index.json")
    return x.get("asof")==day and f.get("asof")==day and f.get("universe",0)>=3000
def ep_daily_ok(day):
    x=read("ep_formal/daily_index.json")
    return x.get("asof")==day and x.get("fresh") is True and x.get("operational_rule_version")=="EP_HUNTER_V2_ANNUAL" and x.get("attempted")==x.get("universe") and x.get("universe",0)>=3000
def tech_ok(day):
    x=read("technical_diagnostics/index.json")
    return full(x,day) and x.get("tdnet_run_id")==read("tdnet/index.json").get("run_id")
def div_ok(day):
    x=read("dividend_diagnostics/index.json");p=read("dividend_diagnostics/published_run.json")
    return full(x,day) and p.get("summary")==x and p.get("collector")==p.get("publish")=="success"
def analyst_ok(day):
    x=read("analyst/latest_run.json");s=x.get("summary") or {}
    return x.get("collector")=="success" and s.get("asof")==day and s.get("coverage")=="ELIGIBLE_ATTEMPT" and s.get("eligible")==s.get("attempted") and s.get("consensus_usable",0)>0
def div_proxy_ok(day):
    x=read("dividend_operational/latest.json")
    return x.get("asof")==day and x.get("attempted")==x.get("universe") and x.get("universe",0)>=3000
def multi_ok(day):
    x=read("multi_screen/latest.json");s=x.get("sources",{})
    return x.get("asof")==day and all(s.get(k,{}).get("state")=="READY" for k in ("technical","EP","dividend","dividend_operational")) and s.get("analyst",{}).get("state")=="PARTIAL_HISTORY" and x.get("regime") in ("A","B","C")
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
    return json.loads(cmd("gh","run","list","--workflow",workflow,"--branch","main","--limit","12","--json","databaseId,status,conclusion,createdAt"))
def active(workflow):
    return [v for v in runs(workflow) if v["status"]!="completed"]
def dispatch(workflow,inputs):
    subprocess.run(["gh","workflow","run",workflow,"--ref","main",*inputs],check=True)
    print("Dispatched",workflow,flush=True)
def ensure(workflow,check,day,inputs=(),minutes=100):
    end=time.monotonic()+minutes*60
    launched=False
    print("Checking",workflow,day,flush=True)
    while time.monotonic()<end:
        if expected_session(datetime.now(JST))!=day:raise RuntimeError("recovery session advanced; refuse stale publication")
        sync()
        running=active(workflow)
        if check(day) and not running:
            print("Verified current",workflow,flush=True);return
        if not running and not launched:
            dispatch(workflow,inputs);launched=True
        time.sleep(25)
    raise RuntimeError("current publication not verified: "+workflow)

def main():
    day=expected_session(datetime.now(JST))
    if os.environ.get("UPSTREAM_RUN"):
        jobs=json.loads(cmd("gh","run","view",os.environ["UPSTREAM_RUN"],"--json","jobs"))["jobs"]
        if not any(j["name"]=="publish" and j["conclusion"]=="success" for j in jobs):
            print("No full AVWAP publication in triggering run; nothing to recover");return
    for i in range(40):
        if public_ready(day):break
        time.sleep(15)
    else:raise RuntimeError("public split index not current")
    # All dispatches are for main and reuse the established full-scan workflows.
    # Fresh evidence or an already running job prevents redundant dispatch.
    ensure("tdnet-verify-full.yml",td_ok,day,minutes=150)
    ensure("ep-v10-daily.yml",ep_ok,day,minutes=150)
    ensure("ep-hunter-daily.yml",ep_daily_ok,day,minutes=30)
    ensure("technical-diagnostics.yml",tech_ok,day,("-f","limit=0"),minutes=90)
    ensure("dividend-history.yml",div_ok,day,("-f","limit=0"),minutes=90)
    ensure("dividend-operational.yml",div_proxy_ok,day,minutes=30)
    ensure("analyst-diagnostics.yml",analyst_ok,day,("-f","limit=0"),minutes=180)
    ensure("multi-screen-daily.yml",multi_ok,day,minutes=25)
    ensure("final-candidate-daily.yml",final_ok,day,minutes=25)
    ensure("candidate-avwap-audit.yml",lambda d:candidate_match("candidate_avwap_audit/latest.json",d,"attempted"),day,minutes=25)
    ensure("execution-review.yml",lambda d:candidate_match("execution_review/latest.json",d,"attempted"),day,minutes=35)
    ensure("credit-risk-daily.yml",lambda d:candidate_match("credit_risk/latest.json",d,"attempted"),day,minutes=25)
    ensure("operational-forward.yml",forward_ok,day,minutes=70)
    ensure("operational-portfolio.yml",portfolio_ok,day,minutes=70)
    print("Daily recovery chain verified",day,flush=True)
if __name__=="__main__":main()
