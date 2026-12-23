"""Select safe failed-job reruns without accepting stale or pilot artifacts."""
from datetime import datetime, time
from zoneinfo import ZoneInfo

MARKER = "# selective-recovery-v1:"
FULL_RUN_TITLE = "JPX AVWAP full-market daily"
JST = ZoneInfo("Asia/Tokyo")


def retry_candidate(history, day):
    if any(r.get("status") != "completed" for r in history):
        return None
    cutoff = datetime.combine(datetime.fromisoformat(day).date(), time(16), JST)
    # Only the latest full run from this session; do not revive an old run
    # after a newer full run has completed.
    for r in sorted(history, key=lambda item: item.get("createdAt", ""), reverse=True):
        if r.get("displayTitle") != FULL_RUN_TITLE:
            continue
        # Scheduled runs always select limit=0. A dispatch's input limit
        # is not returned in the run-list response; never guess its scope.
        # A code-maintenance push may have skipped prepare entirely.
        if r.get("event") != "schedule":
            continue
        try:
            if datetime.fromisoformat(r["createdAt"]) < cutoff:
                return None
        except (KeyError, TypeError, ValueError):
            return None
        return r.get("databaseId") if r.get("conclusion") == "failure" else None
    return None


def reusable_failed_run(detail, jobs, workflow_text):
    """Require the original workflow to have the compatible overwrite rule."""
    if (detail.get("status") != "completed" or detail.get("conclusion") != "failure"
            or detail.get("run_attempt") != 1 or detail.get("head_branch") != "main"
            or detail.get("event") != "schedule"
            or detail.get("display_title") != FULL_RUN_TITLE or MARKER not in workflow_text):
        return False
    statuses = {j.get("name"): j.get("conclusion") for j in jobs}
    shards = [statuses.get(f"calculate ({i:02})") for i in range(8)]
    if statuses.get("prepare") != "success" or not all(s in ("success", "failure") for s in shards):
        return False
    # A failed merge/publish can also be retried without recomputing any shard.
    return "success" in shards and ("failure" in shards or
            statuses.get("merge") == "failure" or statuses.get("publish") == "failure")
