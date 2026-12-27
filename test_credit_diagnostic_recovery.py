import unittest
import re
from pathlib import Path
from datetime import datetime, time, timedelta, timezone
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

    def test_recovery_cron_covers_each_japanese_weekday(self):
        # The schedule is UTC; especially check Sunday UTC -> Monday JST.
        workflow=(Path(__file__).resolve().parent/".github/workflows/daily-pipeline-recovery.yml").read_text()
        crons=re.findall(r"cron: '([^']+)'",workflow)
        def field_matches(field,n):
            for segment in field.split(","):
                if segment=="*": return True
                if "-" in segment:
                    a,b=map(int,segment.split("-"))
                    if a<=n<=b: return True
                elif int(segment)==n: return True
            return False
        for offset in range(5):
            day=datetime(2026,12,28,tzinfo=JST)+timedelta(days=offset)
            scheduled=[]
            for minutes in range(5*60+30,7*60+30):
                local=day+timedelta(minutes=minutes)
                utc=local.astimezone(timezone.utc)
                for cron in crons:
                    minute,hour,dom,month,dow=cron.split()
                    if (field_matches(minute,utc.minute) and field_matches(hour,utc.hour)
                            and field_matches(dom,utc.day) and field_matches(month,utc.month)
                            and field_matches(dow,(utc.weekday()+1)%7)):
                        scheduled.append(local.time())
            self.assertTrue(any(time(5,30)<=t<time(6,31) for t in scheduled),str(day))
            self.assertTrue(any(time(6,31)<=t<time(7,30) for t in scheduled),str(day))

    def test_before_after_and_weekend(self):
        for dt in [NOW.replace(hour=6, minute=15), NOW.replace(hour=7, minute=30), NOW.replace(day=26)]:
            self.assertEqual(decision([], dt, EARLY), "OUTSIDE_WINDOW")

if __name__ == "__main__":
    unittest.main()
