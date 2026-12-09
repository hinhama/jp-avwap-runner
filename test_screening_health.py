import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from datetime import datetime

from screening_health import CORE, audit, expected_session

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
        self.write("ep_formal/latest.json", {"asof": EXPECTED, "evaluated": 100,
                                             "official_pass_count": 0})

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def report(self):
        return audit(self.root, EXPECTED, DECISION)

    def test_current_including_valid_zero(self):
        report = self.report()
        self.assertEqual(report["state"], "OK")
        self.assertNotIn("must never appear", json.dumps(report))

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


if __name__ == "__main__":
    unittest.main()
