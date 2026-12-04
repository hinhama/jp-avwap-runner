import unittest
from dividend_policy_gate import assess

class PolicyTests(unittest.TestCase):
    def evidence(self):
        return dict(policy_verified=True,ordinary_dividend_maintained=True,
            no_oneoff_dividend_dependency=True,no_debt_surge=True,earnings_support_dividend=True,
            no_structural_earnings_decline=True,no_borrowing_or_asset_sale_dependency=True,
            no_policy_withdrawal=True,payout_ratio_verified=True,earnings_payout_ratio=.60,
            cashflow_verified=True,annual_cash_dividends=30,operating_cf=40,free_cf=20)
    def test_complete(self):
        r=assess(self.evidence())
        self.assertEqual(r['decision'],'safety_gate_research_pass')
        self.assertIsNone(r['official_pass'])
    def test_missing(self):
        e=self.evidence(); del e['no_debt_surge']
        self.assertEqual(assess(e)['decision'],'insufficient_evidence')
    def test_payout_and_coverage(self):
        e=self.evidence();e.update(earnings_payout_ratio=.61,operating_cf=25,free_cf=20)
        self.assertEqual(set(assess(e)['failed']),{'payout_ratio_at_most_60pct','cashflow_coverage'})
    def test_unverified(self):
        self.assertEqual(assess({})['decision'],'insufficient_evidence')
    def test_incomplete_cf(self):
        e=self.evidence();e.update(operating_cf=25,free_cf=None)
        self.assertIn('cashflow_coverage',assess(e)['missing'])
