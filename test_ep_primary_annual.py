import unittest
from ep_primary_annual import assess_period
def fact(tag,v):
    return dict(element='jppfs_cor:'+tag,context='CurrentYearInstant',unit='JPY',value=v)
class PrimaryTests(unittest.TestCase):
    def test_cash_and_aliases(self):
        r=assess_period([fact('CashAndCashEquivalents',20),fact('CashAndDeposits',30),fact('CurrentPortionOfBonds',10),fact('CurrentPortionOfBondsPayable',10),fact('LongTermLoansPayable',50)],{'equity':100},'CurrentYear')
        self.assertEqual(r['cash_equivalents'],20)
        self.assertEqual(r['cash_and_deposits'],30)
        self.assertEqual(r['debt_candidate'],60)
        self.assertEqual(r['capital_candidate'],140)
        self.assertFalse(r['debt_complete_verified'])
    def test_conflicting_aliases(self):
        r=assess_period([fact('CurrentPortionOfBonds',10),fact('CurrentPortionOfBondsPayable',20)],{'equity':100},'CurrentYear')
        self.assertIsNone(r['debt_candidate'])
    def test_missing_or_convertible(self):
        r=assess_period([fact('CashAndDeposits',20)],{'equity':100},'CurrentYear')
        self.assertIsNone(r['cash_equivalents'])
        self.assertIsNone(r['debt_candidate'])
        r=assess_period([fact('BondsPayable',20),fact('ConvertibleBondTypeBondsWithSubscriptionRightsToShares',10)],{'equity':100},'CurrentYear')
        self.assertIsNone(r['debt_candidate'])
