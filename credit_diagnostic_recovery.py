"""Bounded retry of diagnostics only; no formal credit grade or data writes."""
import json
import subprocess
from datetime import datetime, time
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
WORKFLOWS = {
    "credit-macro-probe.yml": time(6, 31),
    "bottom-hunter-daily.yml": time(5, 30),
}
END = time(7, 30)


def decision(history, now, earliest):
    """Do not start old, duplicate, or unbounded recovery jobs."""
    local = now.astimezone(JST)
    if local.weekday() >= 5 or not earliest <= local.time() < END:
        return "OUTSIDE_WINDOW"
    midnight = datetime.combine(local.date(), time(), JST)
    cutoff = datetime.combine(local.date(), earliest, JST)
    # Active runs (even from an earlier day) are not cancelled or duplicated.
    if any(row["status"] != "completed" for row in history):
        return "ACTIVE"
    dated = [(row, datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00")))
             for row in history]
    if any(row["conclusion"] == "success" and created >= cutoff
           for row, created in dated):
        return "RUN_AVAILABLE"
    # At most one recovery dispatch each day; the normal schedules remain active.
    if any(row["event"] == "workflow_dispatch" and created >= midnight
           for row, created in dated):
        return "RETRY_LIMIT"
    return "DISPATCH"


def run(now):
    import exchange_calendars as xc
    local = now.astimezone(JST)
    if local.weekday() >= 5 or not time(5, 30) <= local.time() < END:
        print("Credit diagnostic recovery OUTSIDE_WINDOW", flush=True)
        return
    if not xc.get_calendar("XTKS").is_session(local.date().isoformat()):
        print("Credit diagnostic recovery JAPAN_CLOSED", flush=True)
        return
    for workflow, earliest in WORKFLOWS.items():
        if local.time() < earliest:
            continue
        try:
            rows = json.loads(subprocess.check_output(
                ["gh", "run", "list", "--workflow", workflow, "--branch", "main",
                 "--limit", "30", "--json", "status,conclusion,createdAt,event"],
                text=True, timeout=40))
            action = decision(rows, now, earliest)
            if action == "DISPATCH":
                subprocess.run(["gh", "workflow", "run", workflow, "--ref", "main"],
                               check=True, timeout=40)
                action = "DISPATCHED"
            print("Credit diagnostic recovery", workflow, action, flush=True)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            print("Credit diagnostic recovery", workflow, "ERROR", type(exc).__name__, flush=True)
            # Failure does not block the independent market-data pipeline.
            continue


if __name__ == "__main__":
    run(datetime.now(JST))
