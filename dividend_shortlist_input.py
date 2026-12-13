"""Resolve the shortlist input from the published exact-session receipt."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dividend_retry_guard import expected_session, has_publication


def select(root, session, trigger_run=None):
    if not has_publication(root,session):
        return None, "NO_VALID_FULL_PUBLICATION"
    receipt=json.loads((root/"published_run.json").read_text())
    run_id=str(receipt["run_id"])
    if trigger_run and str(trigger_run)!=run_id:
        return None, "TRIGGER_DID_NOT_PUBLISH_CURRENT_FULL_SNAPSHOT"
    return run_id, "READY"


if __name__=="__main__":
    session=expected_session(datetime.now(timezone.utc))
    run_id, status=select(Path("data/dividend_diagnostics"),session,os.getenv("TRIGGER_RUN"))
    print(f"Dividend shortlist input: {status}; session={session}; run_id={run_id or '-'}")
    with open(os.environ["GITHUB_OUTPUT"],"a") as out:
        print(f"run_id={run_id or ''}",file=out)
