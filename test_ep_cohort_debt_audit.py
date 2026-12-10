import unittest
from ep_cohort_debt_audit import AuditIssue, compare, covers, extract_schedule
CONSOLIDATED="""【連結附属明細表】
【借入金等明細表】
                     当期首残高     当期末残高
                      （百万円）    （百万円）
短期借入金  690  700
その他有利子負債
預り保証金 32 28
合 計      722  728   —
（注）
"""
class ScanTests(unittest.TestCase):
    def test_reads_only_consolidated_totals(self):
        data=CONSOLIDATED+CONSOLIDATED.replace("連結附属","附属").replace("728","829")
        r=extract_schedule(data)
        self.assertEqual(r["closing_schedule_yen"],728_000_000)
        self.assertIn("預り保証金",r["interest_item_labels"])

    def test_ambiguous_schedule_never_certifies(self):
        with self.assertRaisesRegex(AuditIssue,"NO_UNIQUE_CONSOLIDATED"):
            extract_schedule(CONSOLIDATED+CONSOLIDATED)

    def test_explicit_precision(self):
        self.assertEqual(extract_schedule(CONSOLIDATED.replace("百万円","千円"))["closing_schedule_yen"],728_000)

    def test_absent_total_not_summed(self):
        with self.assertRaisesRegex(AuditIssue,"NO_UNIQUE_SCHEDULE_TOTAL"):
            extract_schedule(CONSOLIDATED.replace("合 計","その他"))

    def test_date_and_identity_are_checked(self):
        s="会社(E01234)\n【有価証券報告書】\n自 2025年4月1日 至 2026年3月31日"
        covers(s,"E01234","2026-03-31")
        for id,day in [("E00000","2026-03-31"),("E01234","2025-03-31")]:
            with self.assertRaises(AuditIssue):covers(s,id,day)

    def test_known_gap_and_rounding_separated(self):
        self.assertEqual(compare(700_000_000,728_000_000,1_000_000),("SCHEDULE_ABOVE_ARCHIVED",28_000_000))
        self.assertEqual(compare(11_516_941_000,11_516_942_000,1000)[0],"WITHIN_PUBLISHED_PRECISION_TOLERANCE")
        self.assertEqual(compare(None,0,1000),("ARCHIVED_DEBT_UNAVAILABLE",None))
