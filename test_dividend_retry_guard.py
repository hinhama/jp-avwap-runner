import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from dividend_retry_guard import has_publication, expected_session


class LateRetryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = dict(asof="2026-12-11", quality="DIAGNOSTIC_ONLY", coverage="FULL_ATTEMPT",
                          universe=3689, attempted=3689, usable=3573, unavailable=116,
                          provider_outage=False, official_pass_count=None)

    def publish(self, **receipt_updates):
        receipt = dict(run_id="1234", collector="success", publish="success", summary=self.index)
        receipt.update(receipt_updates)
        (self.root / "index.json").write_text(json.dumps(self.index))
        (self.root / "published_run.json").write_text(json.dumps(receipt))

    def test_same_session_full_publication_skips_retry(self):
        self.publish()
        self.assertTrue(has_publication(self.root, "2026-12-11"))

    def test_saturday_morning_retries_friday_and_not_thursday(self):
        self.publish()
        session = expected_session(datetime(2026, 12, 11, 23, 37, tzinfo=timezone.utc))
        self.assertEqual(session, "2026-12-11")
        self.index["asof"] = "2026-12-10"
        self.publish()
        self.assertFalse(has_publication(self.root, session))

    def test_partial_empty_outage_or_inconsistent_counts_do_not_skip(self):
        original = self.index.copy()
        for updates in (dict(attempted=40), dict(usable=0, unavailable=3689),
                        dict(provider_outage=True), dict(unavailable=117)):
            with self.subTest(updates=updates):
                self.index = original | updates
                self.publish()
                self.assertFalse(has_publication(self.root, "2026-12-11"))

    def test_missing_mismatched_or_failed_receipt_does_not_skip(self):
        self.assertFalse(has_publication(self.root, "2026-12-11"))
        for updates in (dict(summary={}), dict(publish="failure"), dict(run_id="")):
            with self.subTest(updates=updates):
                self.publish(**updates)
                self.assertFalse(has_publication(self.root, "2026-12-11"))
        (self.root / "published_run.json").write_text("[")
        self.assertFalse(has_publication(self.root, "2026-12-11"))

    def test_successful_pilot_receipt_never_substitutes_for_full_publication(self):
        self.publish()
        (self.root / "published_run.json").rename(self.root / "latest_run.json")
        self.assertFalse(has_publication(self.root, "2026-12-11"))
