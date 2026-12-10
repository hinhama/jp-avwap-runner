import unittest
from ep_kimura_restatement import evaluate, integers, parse_pages

BAL="""(単位:百万円)
2025年3月31日   2026年3月31日
純資産合計 41,157 46,043
非支配株主持分 1,959 2,021
短期借入金 1,162 626
1年内返済予定の長期借入金 - ※2 2,000
リース債務 659 593
長期借入金 ※2 2,000 -
リース債務 795 711
"""
PL="(単位:百万円)\n営業利益 4,520 4,946\n"
CF="(単位:百万円)\n現金及び現金同等物の期末残高 ※ 11,605 ※ 11,328\n"
DEBT="""【借入金等明細表】
当期首残高 当期末残高 (百万円)
その他有利子負債
1年以内に返済予定の割賦未払金 1,781 1,745
割賦未払金(1年以内に返済予定のものを除
                         3,667 4,477 2.45
く。)
合計 10,065 10,154
(注)
"""
RULES={"tax_rate":.3,"wacc":.06,"stress_wacc":.08}


class RestatedKimura(unittest.TestCase):
    def test_audited_debt_includes_installment_payables(self):
        (a,b),op=parse_pages(2026,[BAL,PL,CF,DEBT])
        self.assertEqual(op,4946)
        self.assertEqual(b["debt_schedule_total_million"],10154)
        self.assertEqual(b["visible_borrowing_and_lease_million"],3930)
        self.assertEqual(b["installment_payable_million"],6222)
        self.assertEqual((a["cash_equivalents_million"],b["cash_equivalents_million"]),(11605,11328))

    def test_wrong_year_rejected(self):
        with self.assertRaises(ValueError):parse_pages(2025,[BAL,PL,CF,DEBT])

    def test_inconsistent_schedule_rejected(self):
        with self.assertRaises(ValueError):parse_pages(2026,[BAL,PL,CF,DEBT.replace("10,154","9,154")])

    def test_duplicate_statement_rejected(self):
        with self.assertRaises(ValueError):integers(PL+PL,"営業利益")

    def test_negative_early_ep_cannot_be_promoted(self):
        e={"parent_equity_million":30,"debt_schedule_total_million":10,"cash_equivalents_million":5}
        r=evaluate([{"balances":[e,e],"operating_profit_million":v} for v in (2,4,5,6,7)],RULES)
        self.assertFalse(r["positive_increasing_ep_five"])
        self.assertIsNone(r["official_pass"])

    def test_cross_report_discontinuity_not_imputed(self):
        e={"parent_equity_million":30,"debt_schedule_total_million":10,"cash_equivalents_million":5}
        f=e|{"debt_schedule_total_million":11}
        with self.assertRaisesRegex(ValueError,"restated values differ"):
            evaluate([{"balances":[e,e],"operating_profit_million":6},
                      {"balances":[f,f],"operating_profit_million":8}],RULES)
