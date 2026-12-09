import unittest
from ep_debt_schedule_audit import interim, schedule

ANNUAL = """【借入金等明細表】
当期首残高 当期末残高 (百万円)
短期借入金 690 700
1年以内に返済予定の長期借入金 50 −
その他有利子負債
 預り保証金 32 28
合計 772 728
(注)
"""
INTERIM = """(単位:千円)
2026年3月31日   2026年9月30日
流動負債
短期借入金 ※1 7,599,247 ※1 7,807,361
1年内返済予定の長期借入金 662,498 687,510
リース債務 36,299 30,274
流動負債合計 1 2
固定負債
長期借入金 3,154,562 3,639,261
リース債務 64,335 62,232
負債合計 1 2
"""

class DebtScheduleTest(unittest.TestCase):
    def test_deposits_close_schedule_difference(self):
        a=schedule([ANNUAL])
        self.assertEqual(a["reported_schedule_total_yen"],[772_000_000,728_000_000])
        self.assertEqual(a["difference_schedule_minus_tracked_categories_yen"],[32_000_000,28_000_000])
        self.assertEqual(a["difference_schedule_minus_items_yen"],[0,0])

    def test_reports_source_precision_not_balanced_synthetic_total(self):
        a=schedule([ANNUAL.replace("(百万円)","(千円)").replace("772 728","773 729")])
        self.assertEqual(a["difference_schedule_minus_items_yen"],[1000,1000])

    def test_annual_page_must_be_unique(self):
        with self.assertRaises(ValueError):
            schedule([ANNUAL,ANNUAL])

    def test_schedule_requires_explicit_total(self):
        with self.assertRaises(ValueError):
            schedule([ANNUAL.replace("合計 772 728","")])

    def test_interim_has_components_not_total_proof(self):
        r=interim([INTERIM],2026)
        self.assertEqual(r["visible_components_sum_yen"],[11_516_941_000,12_226_638_000])
        self.assertFalse(r["full_debt_total_verified"])
        self.assertNotIn("interest_bearing_deposits",r["components_yen"])

    def test_interim_must_match_both_dates(self):
        with self.assertRaises(ValueError):
            interim([INTERIM],2025)
