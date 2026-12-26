"""Read-only producer dependency gate; waiting is not a screening result."""
import argparse
import json
import os
from datetime import date, datetime
from pathlib import Path

from dividend_retry_guard import has_publication
from screening_readiness_manifest import build, expected_session, JST


def inspect(root, path, session, nested=None, field="asof"):
    """Missing or older snapshots are pending; malformed/future ones are faults."""
    try:
        obj = json.loads((root / path).read_text())
    except FileNotFoundError:
        return None
    if not isinstance(obj, dict):
        raise ValueError(path + ": expected object")
    if nested is not None:
        obj = obj.get(nested)
        if obj is None:
            return None
        if not isinstance(obj, dict):
            raise ValueError(path + ": invalid " + nested)
    stamp = obj.get(field)
    if not isinstance(stamp, str) or date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError(path + ": missing or invalid session")
    if stamp > session:
        raise ValueError(path + ": future session")
    return obj if stamp == session else None


def check(root, stage, session, avwap=None):
    root = Path(root)
    pending = []
    def current(path, nested=None, field="asof"):
        item = inspect(root, path, session, nested, field)
        if item is None:
            pending.append(str(path))
        return item

    if stage in ("final", "execution", "audit", "credit"):
        m = current("multi_screen/latest.json")
        current("technical_diagnostics/index.json")
        if stage != "final":
            f = current("final_candidates/latest.json")
        if stage == "credit":
            x = current("execution_review/latest.json")
        if pending:
            return pending
        if stage != "final":
            if (f.get("regime") != m.get("regime") or f.get("input_count") !=
                sum(r["operational_count"] >= 2 for r in m["rows"])):
                return ["final candidate refresh after aggregate update"]
        if stage == "credit":
            if (x.get("regime") != f.get("regime") or x.get("attempted") != f.get("watch_count") or
                {r["code"] for r in x["rows"]} != {r["code"] for r in f["rows"]}):
                return ["execution review refresh after candidate update"]
        return []

    fin = current("shared_financial/index.json")
    if stage == "technical":
        if avwap is None:
            raise ValueError("technical stage requires pinned AVWAP index")
        current(Path(avwap).absolute(), field="price_date")
        td = json.loads((root / "tdnet/index.json").read_text()) if (root / "tdnet/index.json").exists() else {}
        counts = td.get("price_date_counts", {})
        if any(k > session for k in counts):
            raise ValueError("TDnet future price date")
        if session not in counts:
            pending.append("tdnet/index.json")
        elif counts[session] < 3000 or counts[session] < .95 * sum(counts.values()) or not td.get("run_id"):
            raise ValueError("TDnet same-session coverage incomplete")
        if pending:
            return pending
        if not (fin.get("quality") == "ANNUAL_PROXY_ONLY" and
                sum(fin.get("statuses", {}).values()) == fin.get("universe") and
                fin.get("universe", 0) >= 3000):
            raise ValueError("financial same-session coverage incomplete")
        return []

    current("technical_diagnostics/index.json")
    current("dividend_diagnostics/index.json")
    current("dividend_diagnostics/published_run.json", nested="summary")
    if stage == "multi":
        current("ep_formal/daily_index.json")
        proxy = current("dividend_operational/latest.json")
        current("analyst/latest_run.json", nested="summary")
    if pending:
        return pending
    if not has_publication(root / "dividend_diagnostics", session):
        raise ValueError("same-session dividend receipt does not validate")
    readiness = build(root, session)
    names = ("technical", "financial", "dividend", "analyst") if stage == "multi" else ("technical", "financial", "dividend")
    if not all(readiness["sources"][k]["valid"] for k in names):
        raise ValueError("same-session prerequisite invalid: " + ", ".join(k for k in names if not readiness["sources"][k]["valid"]))
    if stage == "multi":
        from dividend_market_overlay import proxy_publication_pending
        if proxy_publication_pending(root, proxy, session, fin["universe"], readiness["research_regime"]):
            return ["dividend operational refresh after source publication"]
    return []


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("technical", "dividend", "multi", "final", "execution", "audit", "credit"))
    p.add_argument("--root", default="data")
    p.add_argument("--avwap")
    p.add_argument("--asof")
    a = p.parse_args()
    session = a.asof or expected_session(datetime.now(JST))
    pending = check(a.root, a.stage, session, a.avwap)
    ready = not pending
    message = f"{a.stage}: {session} " + ("READY" if ready else "WAITING_FOR_UPSTREAM: " + ", ".join(pending))
    print(message)
    for env, line in (("GITHUB_OUTPUT", f"ready={str(ready).lower()}"), ("GITHUB_STEP_SUMMARY", message)):
        if os.getenv(env):
            with open(os.environ[env], "a", encoding="utf-8") as f:
                print(line, file=f)


if __name__ == "__main__":
    main()
