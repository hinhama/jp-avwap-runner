"""Read-only health check for the published screening pipeline."""
import argparse
import json
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xc
from screening_readiness_manifest import expected_session
from dividend_retry_guard import has_publication

CORE = {
    "Readiness": ("screening_readiness/latest.json", "quality", "NOTIFICATION_RESEARCH_READINESS_ONLY"),
    "Multi screen": ("multi_screen/latest.json", "version", "MULTI_SCREEN_V1"),
    "Final candidates": ("final_candidates/latest.json", "version", "FINAL_CANDIDATE_V1"),
    "Execution review": ("execution_review/latest.json", "version", "EXECUTION_REVIEW_V1"),
    "Credit risk": ("credit_risk/latest.json", "version", "CREDIT_RISK_V1"),
}


def load(root, path):
    try:
        data = (root / path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, "MISSING"
    except (OSError, UnicodeError):
        return {}, "UNREADABLE"
    try:
        obj = json.loads(data)
    except ValueError:
        return {}, "INVALID_JSON"
    return (obj, None) if isinstance(obj, dict) else ({}, "INVALID_OBJECT")


def map_or_empty(obj):
    return obj if isinstance(obj, dict) else {}


def valid_date(value):
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def audit(root, expected, decision, expected_cutoff=None):
    # Forward reports deliberately use the previous calendar day, not the previous exchange session.
    expected_cutoff = expected_cutoff or expected
    checks = []
    dividend_notified = False

    def add(name, state, severity="ok", observed=None):
        checks.append(dict(name=name, state=state, severity=severity, observed=observed))

    def inspect(name, path, field, severity, marker=None, reference=None):
        reference = reference or expected
        obj, error = load(root, path)
        value = obj.get(field)
        value = value if valid_date(value) else None
        if error:
            add(name, error, severity)
        elif marker and obj.get(marker[0]) != marker[1]:
            add(name, "UNEXPECTED_SCHEMA", severity, value)
        elif not value:
            add(name, "INVALID_SESSION", severity)
        elif value != reference:
            add(name, "STALE" if value < reference else "FUTURE", severity, value)
        else:
            add(name, "CURRENT", observed=value)
            return obj
        return None

    for name, (path, field, version) in CORE.items():
        obj = inspect(name, path, "asof", "error", (field, version))
        if obj is None:
            continue
        if name == "Readiness":
            sources = map_or_empty(obj.get("sources"))
            dividend = map_or_empty(sources.get("dividend"))
            dividend_notified = dividend.get("valid") is True and dividend.get("asof") == expected
            for source in ("technical", "financial", "analyst"):
                item = map_or_empty(sources.get(source))
                if item.get("valid") is not True or item.get("asof") != expected:
                    add("Readiness: " + source, "SOURCE_NOT_READY", "warning")
        if name == "Credit risk":
            receipt = map_or_empty(obj.get("credit"))
            grade = receipt.get("grade")
            if obj.get("decision_session") != decision:
                add("Credit decision", "WRONG_DECISION_SESSION", "error")
            elif (grade not in ("A", "B", "C") or
                  receipt.get("decision_session") != decision):
                add("Credit receipt", "NOT_CONFIRMED", "warning")

    dividend_root = root / "dividend_diagnostics"
    if has_publication(dividend_root, expected):
        if dividend_notified:
            add("Dividend handoff", "CURRENT", observed=expected)
        else:
            add("Dividend handoff", "PUBLISHED_NOTIFICATION_PENDING", "warning", expected)
    else:
        index, _ = load(dividend_root, "index.json")
        observed = index.get("asof") if valid_date(index.get("asof")) else None
        if dividend_notified:
            add("Dividend handoff", "NOTIFICATION_WITHOUT_VERIFIED_PUBLICATION", "error", observed)
        else:
            add("Dividend handoff", "FULL_PUBLICATION_NOT_READY", "warning", observed)

    for name, path in (
        ("Forward portfolio", "forward_portfolio/latest.json"),
        ("Pattern RR", "pattern_rr/latest.json"),
    ):
        inspect(name, path, "price_cutoff", "warning", reference=expected_cutoff)

    from financial_revision_health import checks as issuer_financial_checks
    for label, condition, observed in issuer_financial_checks(root, expected):
        if condition in ("ANNUAL_INPUT_PERIOD_BEHIND", "ANNUAL_INPUT_PERIOD_IN_FUTURE"):
            add(label, condition, "warning", observed)
    ep = inspect("Formal EP", "ep_formal/latest.json", "asof", "warning")
    if ep is not None and (ep.get("official_pass_count") is None or ep.get("evaluated") == 0):
        add("Formal EP coverage", "NOT_FULLY_EVALUABLE", "warning")

    state = ("ERROR" if any(c["severity"] == "error" for c in checks) else
             "WARNING" if any(c["severity"] == "warning" for c in checks) else "OK")
    return dict(version="SCREENING_HEALTH_V1", state=state, expected_session=expected,
                decision_session=decision, expected_forward_cutoff=expected_cutoff, checks=checks)


def render(report):
    lines = ["## Screening pipeline health: " + report["state"], "",
             "Price session: " + report["expected_session"] +
             "; decision session: " + report["decision_session"], "",
             "This check does not change screening or order permissions.", "",
             "| Check | Status | Severity | Observed session |",
             "|---|---|---|---|"]
    lines += ["| {name} | {state} | {severity} | {observed} |".format(
        **(row | {"observed": row["observed"] or "—"})) for row in report["checks"]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--now", type=datetime.fromisoformat)
    args = parser.parse_args()
    now = args.now or datetime.now(ZoneInfo("Asia/Tokyo"))
    if now.tzinfo is None:
        parser.error("--now must include a timezone offset")
    expected = expected_session(now)
    decision = xc.get_calendar("XTKS").next_session(expected).date().isoformat()
    cutoff = (now.astimezone(ZoneInfo('Asia/Tokyo')).date() - timedelta(days=1)).isoformat()
    report = audit(args.root, expected, decision, cutoff)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = render(report)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as file:
            file.write(summary)
    print(summary)
    return int(report["state"] == "ERROR")


if __name__ == "__main__":
    raise SystemExit(main())
