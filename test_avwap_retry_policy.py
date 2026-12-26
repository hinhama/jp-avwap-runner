import unittest
from avwap_retry_policy import FULL_RUN_TITLE, MARKER, retry_candidate, reusable_failed_run


class RetryPolicyTests(unittest.TestCase):
    day = "2026-12-23"
    run_row = dict(databaseId=23, status="completed", conclusion="failure",
               event="schedule", createdAt="2026-12-23T10:00:00Z", displayTitle=FULL_RUN_TITLE)
    detail = dict(status="completed", conclusion="failure", run_attempt=1, event="schedule",
                  head_branch="main", display_title=FULL_RUN_TITLE)
    jobs = [dict(name="prepare", conclusion="success")] + [
        dict(name=f"calculate ({i:02})", conclusion="failure" if i < 4 else "success")
        for i in range(8)]

    def test_same_day_full_failure_selected(self):
        self.assertEqual(retry_candidate([self.run_row], self.day), 23)
        self.assertTrue(reusable_failed_run(self.detail, self.jobs, MARKER))

    def test_old_retry_pilot_active_and_newer_success_rejected(self):
        self.assertIsNone(retry_candidate([self.run_row | dict(createdAt="2026-12-22T20:00:00Z")], self.day))
        self.assertIsNone(retry_candidate([self.run_row | dict(displayTitle="pilot scope=200")], self.day))
        self.assertIsNone(retry_candidate([self.run_row | dict(event="workflow_dispatch")], self.day))
        self.assertEqual(retry_candidate([self.run_row, self.run_row | dict(event="push",conclusion="skipped",createdAt="2026-12-23T11:00:00Z")], self.day),23)
        self.assertIsNone(retry_candidate([self.run_row, self.run_row | dict(status="in_progress")], self.day))
        self.assertIsNone(retry_candidate([self.run_row, self.run_row | dict(conclusion="success", createdAt="2026-12-23T11:00:00Z")], self.day))

    def test_incompatible_or_already_retried_rejected(self):
        self.assertFalse(reusable_failed_run(self.detail, self.jobs, "old workflow"))
        self.assertFalse(reusable_failed_run(self.detail | dict(run_attempt=2), self.jobs, MARKER))
        self.assertFalse(reusable_failed_run(self.detail, self.jobs[:-1], MARKER))

    def test_all_failed_calculations_get_fresh_run(self):
        jobs=[j | dict(conclusion="failure") if j["name"].startswith("calculate") else j for j in self.jobs]
        self.assertFalse(reusable_failed_run(self.detail, jobs, MARKER))

    def test_publication_only_failure_reuses_all_shards(self):
        jobs=[j | dict(conclusion="success") for j in self.jobs]+[dict(name="publish",conclusion="failure")]
        self.assertTrue(reusable_failed_run(self.detail, jobs, MARKER))
