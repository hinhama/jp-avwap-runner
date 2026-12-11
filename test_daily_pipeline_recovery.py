import unittest
from unittest.mock import patch
from daily_pipeline_recovery import launch_decision,tick
class RecoveryTests(unittest.TestCase):
    day="2026-12-11"
    def test_fresh_no_dispatch(self):
        self.assertEqual(launch_decision([],True,self.day),"READY")
    def test_missing_dispatch(self):
        self.assertEqual(launch_decision([],False,self.day),"DISPATCH")
    def test_active_no_duplicate(self):
        self.assertEqual(launch_decision([dict(status="queued")],False,self.day),"ACTIVE")
    def test_bounded_retry(self):
        r=dict(status="completed",event="workflow_dispatch",createdAt="2026-12-11T16:00:00Z")
        self.assertEqual(launch_decision([r,r],False,self.day),"RETRY_LIMIT")
        self.assertEqual(launch_decision([r|{"event":"push"},r],False,self.day),"DISPATCH")
    def test_pending_split_does_not_rerun_market(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="SPLIT_PENDING"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_not_called()
    def test_missing_upstream_only_market(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="MISSING"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_called_once_with("market_avwap.yml",False,self.day,("-f","limit=0"))
    def test_unknown_public_not_false_missing(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="UNKNOWN"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_not_called()
if __name__=="__main__":unittest.main()
