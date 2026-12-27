"""Plan one missing completed EDINET filing month without re-fetching archived months."""
import argparse
import json
import re
from datetime import date,datetime,timedelta,timezone
from pathlib import Path

JST=timezone(timedelta(hours=9))
TITLE=re.compile(r"^EDINET full month (\d{4}-\d{2})$")
MONTH=re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])$")
ARCHIVE_TITLE=re.compile(r"^EDINET archive recovery (\d{4}-\d{2}) (\d+)$")
ACTIVE={"queued","in_progress","waiting","pending","requested"}

def months_before(day):
    end=day.replace(day=1)
    result=[]
    for _ in range(12):
        end=(end-timedelta(days=1)).replace(day=1)
        result.append(end.strftime("%Y-%m"))
    return result

def plan(archive,runs,archive_runs,now):
    if (archive.get("quality")!="CANDIDATE_ONLY" or archive.get("source_coverage")!="ROLLING_FULL_MONTHS"
        or archive.get("official_pass_count","missing") is not None or type(archive.get("indexed")) is not int
        or archive["indexed"]<=0 or not isinstance(archive.get("filing_months"),list)
        or not archive["filing_months"] or not all(isinstance(x,str) and MONTH.fullmatch(x) for x in archive["filing_months"])):
        raise ValueError("missing or invalid validated rolling archive")
    day=now.astimezone(JST).date()
    needed=months_before(day)
    # Common Japanese filing peaks first, latest month first within each priority.
    priority={3:0,9:0,12:0,5:1,8:1,11:1,2:1}
    ranked=sorted(needed,key=lambda m:priority.get(int(m[-2:]),2))
    missing=[m for m in ranked if m not in archive["filing_months"]]
    result={"missing":missing,"month":None,"state":"COMPLETE" if not missing else "WAIT","blocked":[]}
    if not missing: return result
    if any(r.get("status") in ACTIVE for r in runs+archive_runs):
        result["state"]="ACTIVE"
        return result
    attempts={}
    daily_limit=False
    for r in runs:
        match=TITLE.fullmatch(r.get("displayTitle") or "")
        if not match or r.get("event")!="workflow_dispatch":continue
        stamp=datetime.fromisoformat(r["createdAt"].replace("Z","+00:00")).astimezone(JST)
        attempts.setdefault(match.group(1),[]).append(r)
        # Keep the number of new source acquisitions at one per JST calendar day.
        if stamp.date()>=day:
            daily_limit=True
    # A successful source can be orphaned when a workflow_run chain stops.
    # Rebuild from that immutable artifact, never collect it again.
    for month in missing:
        successful=[r for r in attempts.get(month,[]) if r.get("conclusion")=="success"]
        if not successful:continue
        source=max(successful,key=lambda r:r["createdAt"])
        run=str(source.get("databaseId",""))
        if not run.isdecimal() or int(run)<=0:
            result["blocked"].append({"month":month,"reason":"missing_successful_source_run_id"})
            continue
        repairs=[r for r in archive_runs if r.get("event")=="workflow_dispatch"
                 and (m:=ARCHIVE_TITLE.fullmatch(r.get("displayTitle") or "")) and m.groups()==(month,run)]
        if any(r.get("conclusion")=="success" for r in repairs) or len(repairs)>=2:
            result["blocked"].append({"month":month,"reason":"archive_rebuild_unconfirmed"})
            continue
        result.update(month=month,state="REBUILD_ARCHIVE",source_run=run)
        return result
    if daily_limit:
        result["state"]="DAILY_LIMIT"
        return result
    for month in missing:
        if month==needed[0] and day.day<5:continue
        rs=attempts.get(month,[])
        if any(r.get("conclusion")=="success" for r in rs):continue
        if len(rs)>=2:
            result["blocked"].append({"month":month,"reason":"retry_limit"})
            continue
        result.update(month=month,state="ACQUIRE")
        return result
    result["state"]="WAIT_OR_BLOCKED"
    return result

def main():
    p=argparse.ArgumentParser()
    for key in ("archive","runs","archive-runs","output"):p.add_argument("--"+key,required=True)
    a=p.parse_args()
    result=plan(*(json.loads(Path(x).read_text()) for x in (a.archive,a.runs,a.archive_runs)),datetime.now(JST))
    Path(a.output).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
if __name__=="__main__":main()
