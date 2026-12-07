import unittest
from ep_prior_interim_capital import attach
def sources():
    r=dict(secCode='13010',edinetCode='E00001')
    c=dict(report=dict(r,docID='c',periodStart='2026-04-01',periodEnd='2026-09-30',submitDateTime='2026-11-10T09:00:00'),sha256='a'*64,facts=[])
    p=dict(report=dict(r,docID='p',periodStart='2025-04-01',periodEnd='2025-09-30',submitDateTime='2025-11-10T09:00:00'),sha256='b'*64,xbrl_sha256='c'*64,facts=[])
    for tag,v in [('ShareholdersEquity',90),('ValuationAndTranslationAdjustments',10),('CashAndCashEquivalents',20),('ShortTermLoansPayable',20)]:
        p['facts'].append(dict(element='jppfs_cor:'+tag,context='CurrentInterimInstant',instant='2025-09-30',period_verified=True,unit='JPY',value=str(v)))
    return c,p
class PriorTests(unittest.TestCase):
    def test_attachment(self):
        r=attach(*sources());self.assertEqual(r['prior_balance_candidate']['capital_candidate'],100)
        self.assertEqual(r['prior_interim_doc'],'p')
        self.assertFalse(r['prior_balance_candidate']['debt_complete_verified'])
    def test_conflict(self):
        c,p=sources();c['facts']=[dict(p['facts'][-1],context='Prior1InterimInstant',value='30')]
        self.assertIsNone(attach(c,p)['prior_balance_candidate']['debt_candidate'])
    def test_wrong_year(self):
        c,p=sources();p['report']['periodEnd']='2025-09-29'
        with self.assertRaisesRegex(ValueError,'prior_period_mismatch'):attach(c,p)
