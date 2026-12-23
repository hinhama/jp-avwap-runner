import unittest
from unittest.mock import patch
from daily_pipeline_recovery import launch_decision,tick,check_market_stage
from avwap_retry_policy import FULL_RUN_TITLE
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
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="MISSING"),patch("daily_pipeline_recovery.check_market_stage") as run:
            self.assertFalse(tick(self.day));run.assert_called_once_with(self.day)
    def test_unknown_public_not_false_missing(self):
        with patch("daily_pipeline_recovery.sync"),patch("daily_pipeline_recovery.public_state",return_value="UNKNOWN"),patch("daily_pipeline_recovery.check_stage") as run:
            self.assertFalse(tick(self.day));run.assert_not_called()
    def test_market_retries_only_failed_jobs_once(self):
        row=dict(status="completed",conclusion="failure",databaseId=123,event="schedule",createdAt="2026-12-11T10:00:00Z",displayTitle=FULL_RUN_TITLE)
        with patch("daily_pipeline_recovery.runs",return_value=[row]),patch("daily_pipeline_recovery.inspect_avwap_retry",return_value=True),patch("daily_pipeline_recovery.subprocess.run") as rerun,patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day))
            rerun.assert_called_once_with(["gh","run","rerun","123","--failed"],check=True)
            dispatch.assert_not_called()
    def test_market_legacy_failure_dispatches_full(self):
        row=dict(status="completed",conclusion="failure",databaseId=123,event="schedule",createdAt="2026-12-11T10:00:00Z",displayTitle=FULL_RUN_TITLE)
        with patch("daily_pipeline_recovery.runs",return_value=[row]),patch("daily_pipeline_recovery.inspect_avwap_retry",return_value=False),patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day))
            dispatch.assert_called_once_with("market_avwap.yml",("-f","limit=0"))
    def test_market_active_does_not_retry_or_dispatch(self):
        with patch("daily_pipeline_recovery.runs",return_value=[dict(status="in_progress")]),patch("daily_pipeline_recovery.inspect_avwap_retry") as inspect,patch("daily_pipeline_recovery.dispatch") as dispatch:
            self.assertFalse(check_market_stage(self.day));inspect.assert_not_called();dispatch.assert_not_called()
if __name__=="__main__":unittest.main()
