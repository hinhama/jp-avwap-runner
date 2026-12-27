import unittest
from datetime import datetime
from edinet_month_plan import plan,JST,months_before
class PlanTests(unittest.TestCase):
    now=datetime(2026,12,26,23,tzinfo=JST)
    archive=dict(quality="CANDIDATE_ONLY",source_coverage="ROLLING_FULL_MONTHS",official_pass_count=None,indexed=2194,filing_months=["2026-06"])
    def run_entry(self,month,status="completed",conclusion="failure",createdAt="2026-12-25T00:00:00Z"):
        return dict(displayTitle="EDINET full month "+month,status=status,conclusion=conclusion,createdAt=createdAt,event="workflow_dispatch",databaseId=1234)
    def test_choose_high_yield_missing_month(self):
        self.assertEqual(plan(self.archive,[],[],self.now)["month"],"2026-09")
        self.assertNotIn("2026-06",plan(self.archive,[],[],self.now)["missing"])
        self.assertNotIn("2026-12",plan(self.archive,[],[],self.now)["missing"])
    def test_active_and_one_per_day(self):
        self.assertEqual(plan(self.archive,[self.run_entry("2026-09","in_progress",None)],[],self.now)["state"],"ACTIVE")
        self.assertEqual(plan(self.archive,[],[{"status":"queued"}],self.now)["state"],"ACTIVE")
        self.assertEqual(plan(self.archive,[self.run_entry("2026-09",createdAt="2026-12-26T00:00:00Z")],[],self.now)["state"],"DAILY_LIMIT")
    def test_success_missing_archive_and_retry_limit(self):
        entries=[self.run_entry("2026-09",conclusion="success"),self.run_entry("2026-03"),self.run_entry("2026-03")]
        x=plan(self.archive,entries,[],self.now)
        self.assertEqual((x["state"],x["month"],x["source_run"]),("REBUILD_ARCHIVE","2026-09","1234"))
        repair=dict(displayTitle="EDINET archive recovery 2026-09 1234",event="workflow_dispatch",status="completed",conclusion="success")
        x=plan(self.archive,entries,[repair],self.now)
        self.assertEqual(x["month"],"2025-12")
        self.assertEqual([r["reason"] for r in x["blocked"]],["archive_rebuild_unconfirmed","retry_limit"])
    def test_rebuild_is_not_another_acquisition(self):
        entries=[self.run_entry("2026-09",conclusion="success",createdAt="2026-12-26T00:00:00Z")]
        self.assertEqual(plan(self.archive,entries,[],self.now)["state"],"REBUILD_ARCHIVE")
        repair=dict(displayTitle="EDINET archive recovery 2026-09 1234",event="workflow_dispatch",status="completed",conclusion="failure")
        self.assertEqual(plan(self.archive,entries,[repair],self.now)["state"],"REBUILD_ARCHIVE")
        self.assertEqual(plan(self.archive,entries,[repair,repair],self.now)["state"],"DAILY_LIMIT")
    def test_complete_and_invalid(self):
        a=dict(self.archive,filing_months=months_before(self.now.date()))
        self.assertEqual(plan(a,[],[],self.now)["state"],"COMPLETE")
        with self.assertRaises(ValueError):plan({},[],[],self.now)
if __name__=="__main__":unittest.main()
