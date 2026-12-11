"""Skip the late retry only when the expected session has a matching full publication."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from screening_readiness_manifest import expected_session


def has_publication(root, session):
    try:
        index = json.loads((root / "index.json").read_text())
        receipt = json.loads((root / "published_run.json").read_text())
    except (OSError, ValueError):
        return False
    if not isinstance(index, dict) or not isinstance(receipt, dict):
        return False
    n = index.get("universe")
    usable = index.get("usable")
    unavailable = index.get("unavailable")
    return (
        index.get("asof") == session
        and index.get("quality") == "DIAGNOSTIC_ONLY"
        and index.get("coverage") == "FULL_ATTEMPT"
        and type(n) is int
        and type(usable) is int
        and type(unavailable) is int
        and 0 < usable <= n
        and unavailable == n - usable
        and index.get("attempted") == n
        and index.get("provider_outage") is False
        and "official_pass_count" in index
        and index["official_pass_count"] is None
        and str(receipt.get("run_id", "")).isdigit()
        and receipt.get("collector") == receipt.get("publish") == "success"
        and receipt.get("summary") == index
    )


if __name__ == "__main__":
    session = expected_session(datetime.now(timezone.utc))
    published = has_publication(Path("data/dividend_diagnostics"), session)
    print(f"Dividend late retry: session={session}; already_published={published}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"already_published={str(published).lower()}", file=output)
