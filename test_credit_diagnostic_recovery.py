import unittest
from datetime import datetime, time
from zoneinfo import ZoneInfo
from credit_diagnostic_recovery import decision

JST = ZoneInfo("Asia/Tokyo")
NOW = datetime(2026, 12, 25, 7, 5, tzinfo=JST)
EARLY = time(6, 31)

def result(created, status="completed", conclusion="success", event="schedule"):
    return dict(createdAt=created, status=status, conclusion=conclusion, event=event)

class CreditRecoveryTests(unittest.TestCase):
    def test_missing(self):
        self.assertEqual(decision([], NOW, EARLY), "DISPATCH")

    def test_old_success(self):
        self.assertEqual(decision([result("2026-12-24T02:47:46Z")], NOW, EARLY), "DISPATCH")

    def test_same_day_success_after_cutoff(self):
        self.assertEqual(decision([result("2026-12-24T21:40:00Z")], NOW, EARLY), "RUN_AVAILABLE")

    def test_premature_macro_run(self):
        self.assertEqual(decision([result("2026-12-24T21:15:00Z")], NOW, EARLY), "DISPATCH")

    def test_active(self):
        self.assertEqual(decision([result("2026-12-24T21:40:00Z", "queued", None)], NOW, EARLY), "ACTIVE")

    def test_bounded_dispatch(self):
        self.assertEqual(decision([result("2026-12-24T21:40:00Z", conclusion="failure", event="workflow_dispatch")], NOW, EARLY), "RETRY_LIMIT")

    def test_failed_schedule_recoverable(self):
        self.assertEqual(decision([result("2026-12-24T21:40:00Z", conclusion="failure")], NOW, EARLY), "DISPATCH")

    def test_before_after_and_weekend(self):
        for dt in [NOW.replace(hour=6, minute=15), NOW.replace(hour=7, minute=30), NOW.replace(day=26)]:
            self.assertEqual(decision([], dt, EARLY), "OUTSIDE_WINDOW")

if __name__ == "__main__":
    unittest.main()
