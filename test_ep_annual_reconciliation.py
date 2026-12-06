import unittest
from ep_annual_reconciliation import capital,compare,assess
def f(tag,v,ctx='CurrentYearInstant'):
    return dict(element='jppfs_cor:'+tag,context=ctx,unit='JPY',value=str(v))
class ReconciliationTests(unittest.TestCase):
    def test_components(self):
        facts=[f('ShareholdersEquity',100),f('ValuationAndTranslationAdjustments',10),f('CashAndCashEquivalents',20),f('ShortTermLoansPayable',30)]
        r=capital(facts,'CurrentYear')
        self.assertEqual(r['capital_candidate'],120)
        self.assertEqual(r['debt_candidate'],30)
        self.assertFalse(r['verified'])
        facts.append(f('ShortTermLoansPayable',40))
        self.assertIsNone(capital(facts,'CurrentYear')['debt_candidate'])
    def test_no_imputation(self):
        self.assertIsNone(capital([f('ShareholdersEquity',100)],'CurrentYear')['capital_candidate'])
        self.assertIsNone(compare(None,0))
        self.assertTrue(compare(100,100)['within_1pct'])
    def test_period_guard(self):
        row=dict(report=dict(secCode='13010',submitDateTime='2026-06-30T09:00:00',periodEnd='2026-03-31'))
        self.assertIsNone(assess(row,dict(financial_date='2025-03-31'),'2026-12-04'))
        self.assertIsNone(assess(row,dict(financial_date='2026-03-31'),'2026-06-29'))
