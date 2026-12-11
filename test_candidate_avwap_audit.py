import unittest
from candidate_avwap_audit import row_audit,csv_rows
class AuditTests(unittest.TestCase):
    def test_event_not_official(self):
        raw=dict(status="ok",price_date="2026-12-10",stale_sessions="0",close_adjusted="100",
            data_basis="auto_adjusted_daily_typical_price_volume",y_avwap="90",e_avwap="95",s_avwap="98",e_anchor="2026-11-10")
        td=dict(price_date="2026-12-10",e_anchor="2026-11-10",event_grade="E1_EVENT",decision="watch_only")
        c=dict(code="1234",close=100)
        r=row_audit(c,raw,td,None,"2026-12-10")
        self.assertEqual(r["status"],"POSITION_EVENT_ALIGNED")
        self.assertEqual(r["above_count"],3)
        self.assertFalse(r["buy_permission"])
        self.assertIsNone(r["official_grade"])
        self.assertFalse(r["latest_release_verified"])
        self.assertFalse(row_audit(c,raw,td|{"e_anchor":"2026-11-11"},None,"2026-12-10")["event_match"])
        self.assertEqual(row_audit(c,raw|{"price_date":"2026-12-09"},td,None,"2026-12-10")["status"],"HOLD")
        self.assertEqual(row_audit(c,raw|{"close_adjusted":"101"},td,None,"2026-12-10")["status"],"HOLD")
    def test_duplicate_csv_rejected(self):
        with self.assertRaises(ValueError):csv_rows("code,close\n1234,10\n1234,10\n")
if __name__=="__main__":unittest.main()
