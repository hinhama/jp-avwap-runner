import unittest
from ep_cohort_debt_audit import AuditIssue, compare, covers, extract_schedule, extract_bond_schedule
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


class SeparateBondTests(unittest.TestCase):
    BONDS="""【連結附属明細表】
【社債明細表】
当期首残高 当期末残高
(百万円) (百万円)
合計       ―       ―        20,000       20,000     ―    ―
(注)
"""
    def test_separate_exact_total(self):
        r=extract_bond_schedule(self.BONDS,{"interest_item_labels":[]})
        self.assertEqual(r["closing_separate_bonds_yen"],20_000_000_000)
        self.assertEqual(r["bond_scope"],"SEPARATE_BONDS_ADDED")

    def test_no_separate_bonds_requires_explicit_notice(self):
        s="【連結附属明細表】\n【社債明細表】\n該当事項はありません。\n"
        self.assertEqual(extract_bond_schedule(s,{"interest_item_labels":[]})["closing_separate_bonds_yen"],0)
        self.assertNotIn("closing_separate_bonds_yen",extract_bond_schedule("",{"interest_item_labels":[]}))

    def test_double_count_rejected(self):
        r=extract_bond_schedule(self.BONDS,{"interest_item_labels":["社債"]})
        self.assertEqual(r["bond_scope"],"POTENTIAL_DOUBLE_COUNT")
        self.assertNotIn("closing_separate_bonds_yen",r)

    def test_conflicting_total_rejected(self):
        s=self.BONDS.replace("(注)","合計  300  100\n(注)")
        self.assertEqual(extract_bond_schedule(s,{"interest_item_labels":[]})["bond_scope"],"BOND_TOTAL_UNCONFIRMED")

    def test_individual_schedule_is_ignored(self):
        s=self.BONDS.replace("連結附属明細表","附属明細表")
        self.assertNotIn("closing_separate_bonds_yen",extract_bond_schedule(s,{"interest_item_labels":[]}))

    def test_matured_bonds_use_dated_balance_columns(self):
        table="""【連結附属明細表】
【社債明細表】
                                    当期首残高             当期末残高      利率
                                    (百万円)             (百万円)
              合計             −               1,000          −      −     −        −
(注)
"""
        verified=extract_bond_schedule(table,{"interest_item_labels":[]})
        self.assertEqual(verified["opening_separate_bonds_yen"],1_000_000_000)
        self.assertEqual(verified["closing_separate_bonds_yen"],0)
        bad=table.replace("1,000          −","                1,000")
        self.assertNotIn("closing_separate_bonds_yen",extract_bond_schedule(bad,{"interest_item_labels":[]}))
