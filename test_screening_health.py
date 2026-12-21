import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from datetime import datetime

from screening_health import CORE, audit, audit_at, expected_session

EXPECTED, DECISION = "2026-12-08", "2026-12-09"


class ScreeningHealthTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name, (path, field, marker) in CORE.items():
            obj = {"asof": EXPECTED, field: marker}
            if name == "Readiness":
                obj["sources"] = {k: {"asof": EXPECTED, "valid": True}
                                  for k in ("technical", "dividend", "financial", "analyst")}
            elif name == "Credit risk":
                obj["decision_session"] = DECISION
                obj["credit"] = {"grade": "C", "decision_session": DECISION}
                obj["account_private"] = "must never appear in output"
            self.write(path, obj)
        for path in ("forward_portfolio/latest.json", "pattern_rr/latest.json"):
            self.write(path, {"price_cutoff": EXPECTED})
        dividend = dict(asof=EXPECTED, quality="DIAGNOSTIC_ONLY", coverage="FULL_ATTEMPT",
                        universe=10, attempted=10, usable=8, unavailable=2,
                        provider_outage=False, official_pass_count=None)
        self.write("dividend_diagnostics/index.json", dividend)
        self.write("dividend_diagnostics/published_run.json",
                   dict(run_id="123", collector="success", publish="success", summary=dividend))
        self.write("ep_formal/latest.json", {"asof": EXPECTED, "evaluated": 100,
                                             "official_pass_count": 0})

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def report(self):
        return audit(self.root, EXPECTED, DECISION)

    def test_stale_fiscal_period_warns_despite_current_price(self):
        from hashlib import sha256
        from financial_revision_health import REGISTRY
        buf = f"code,status,price_date,financial_date\n4751,ok,{EXPECTED},2025-09-30\n"
        self.write(REGISTRY, {"version": "FINANCIAL_REVISION_REGISTRY_V1", "rows": [
            {"code": "4751", "kind": "ANNUAL_FILING_PERIOD", "period": "2026-09-30",
             "published": "2026-11-11"}]})
        self.write("shared_financial/index.json", {"asof": EXPECTED, "quality": "ANNUAL_PROXY_ONLY",
                   "parts": [{"path": "part-47.csv", "sha256": sha256(buf.encode()).hexdigest()}]})
        (self.root / "shared_financial/part-47.csv").write_text(buf)
        self.assertIn({"name": "Annual filing period 4751", "state": "ANNUAL_INPUT_PERIOD_BEHIND",
                       "severity": "warning", "observed": "2025-09-30"}, self.report()["checks"])

    def test_current_including_valid_zero(self):
        report = self.report()
        self.assertEqual(report["state"], "OK")
        self.assertNotIn("must never appear", json.dumps(report))

    def dividend_state(self):
        return next(c for c in self.report()["checks"] if c["name"] == "Dividend handoff")

    def clear_notification_dividend(self):
        path = "screening_readiness/latest.json"
        obj = json.loads((self.root / path).read_text())
        obj["sources"]["dividend"]["valid"] = False
        self.write(path, obj)

    def test_full_dividend_with_old_notification_is_handoff_delay(self):
        self.clear_notification_dividend()
        self.assertEqual(self.dividend_state()["state"], "PUBLISHED_NOTIFICATION_PENDING")

    def test_dividend_pilot_does_not_stand_in_for_full_publication(self):
        self.clear_notification_dividend()
        receipt = self.root / "dividend_diagnostics/published_run.json"
        receipt.rename(receipt.with_name("latest_run.json"))
        self.assertEqual(self.dividend_state()["state"], "FULL_PUBLICATION_NOT_READY")

    def test_notification_without_matching_full_receipt_is_error(self):
        self.write("dividend_diagnostics/published_run.json",
                   dict(run_id="123", collector="success", publish="success", summary={}))
        self.assertEqual(self.dividend_state()["state"], "NOTIFICATION_WITHOUT_VERIFIED_PUBLICATION")
        self.assertEqual(self.report()["state"], "ERROR")

    def test_missing_and_bad_json_are_independent_errors(self):
        (self.root / "final_candidates/latest.json").unlink()
        (self.root / "execution_review/latest.json").write_text("{", encoding="utf-8")
        report = self.report()
        self.assertEqual(report["state"], "ERROR")
        self.assertTrue({"MISSING", "INVALID_JSON"} <= {c["state"] for c in report["checks"]})

    def test_stale_and_future_are_not_current(self):
        self.write("multi_screen/latest.json", {"version": "MULTI_SCREEN_V1", "asof": "2026-12-07"})
        self.write("pattern_rr/latest.json", {"price_cutoff": "2026-12-10"})
        report = self.report()
        self.assertIn(("STALE", "error"), {(c["state"], c["severity"]) for c in report["checks"]})
        self.assertIn(("FUTURE", "warning"), {(c["state"], c["severity"]) for c in report["checks"]})

    def test_unconfirmed_credit_and_partial_ep_warn(self):
        self.write("credit_risk/latest.json", {"version": "CREDIT_RISK_V1", "asof": EXPECTED,
                                               "decision_session": DECISION, "credit": None})
        self.write("ep_formal/latest.json", {"asof": EXPECTED, "evaluated": 0,
                                             "official_pass_count": None})
        report = self.report()
        self.assertEqual(report["state"], "WARNING")
        self.assertTrue({"NOT_CONFIRMED", "NOT_FULLY_EVALUABLE"} <=
                        {c["state"] for c in report["checks"]})

    def test_wrong_decision_session_is_an_error(self):
        self.write("credit_risk/latest.json", {"version": "CREDIT_RISK_V1", "asof": EXPECTED,
                                               "decision_session": "2026-12-10"})
        self.assertEqual(self.report()["state"], "ERROR")

    def test_weekend_forward_cutoff_distinct_from_price_session(self):
        for path in ("forward_portfolio/latest.json", "pattern_rr/latest.json"):
            self.write(path, {"price_cutoff": "2026-12-06"})
        report = audit(self.root, EXPECTED, DECISION, "2026-12-06")
        self.assertEqual(report["state"], "OK")
        self.assertEqual(report["expected_forward_cutoff"], "2026-12-06")

    def test_monday_morning_uses_friday_prices(self):
        self.assertEqual(expected_session(datetime.fromisoformat("2026-12-07T10:25:00+09:00")),
                         "2026-12-04")

    def test_delayed_monday_schedule_uses_same_price_and_decision_sessions(self):
        early = datetime.fromisoformat("2026-12-21T01:25:00+00:00")
        late = datetime.fromisoformat("2026-12-21T07:25:33+00:00")
        for stamp in (early, late):
            report = audit_at(self.root, stamp, stamp)
            self.assertEqual(report["expected_session"], "2026-12-18")
            self.assertEqual(report["decision_session"], "2026-12-21")
            self.assertEqual(report["expected_forward_cutoff"], "2026-12-20")
        self.assertEqual(report["scheduler_delay_minutes"], 360)
        self.assertEqual(audit_at(self.root, late)["expected_session"], "2026-12-21")

    def test_delayed_schedule_still_fails_for_actually_stale_data(self):
        late = datetime.fromisoformat("2026-12-09T16:25:00+09:00")
        self.assertEqual(audit_at(self.root, late, late)["state"], "OK")
        self.write("multi_screen/latest.json", {"version": "MULTI_SCREEN_V1", "asof": "2026-12-07"})
        report = audit_at(self.root, late, late)
        self.assertEqual(report["state"], "ERROR")
        self.assertTrue(any(c["state"] == "STALE" and c["severity"] == "error" for c in report["checks"]))


if __name__ == "__main__":
    unittest.main()
