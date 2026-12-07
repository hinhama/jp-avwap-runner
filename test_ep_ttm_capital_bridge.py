import unittest
from ep_ttm_capital_bridge import calculate

def sources():
    a=dict(code='1301',doc_id='a',period='2026-03-31',same_archive_hash=True,new_sha256='a'*64,current=dict(equity=100,cash_equivalents=20,debt_candidate=20,capital_candidate=100))
    b=dict(code='1301',annual_doc='a',interim_doc='h',annual_sha256='a'*64,interim_sha256='b'*64,annual_period='2026-03-31',ttm_end='2026-09-30',ttm_operating_income_candidate=100)
    h=dict(report=dict(secCode='13010',docID='h',periodStart='2026-04-01',periodEnd='2026-09-30'),sha256='b'*64,facts=[])
    for prefix,day in [('Prior1Interim','2025-09-30'),('Prior1Year','2026-03-31'),('CurrentInterim','2026-09-30')]:
        for tag,v in [('ShareholdersEquity',90),('ValuationAndTranslationAdjustments',10),('CashAndCashEquivalents',20),('ShortTermLoansPayable',20)]:
            h['facts'].append(dict(element='jppfs_cor:'+tag,context=prefix+'Instant',instant=day,period_verified=True,unit='JPY',value=str(v)))
    return b,a,h
class CapitalTests(unittest.TestCase):
    def test_math(self):
        r=calculate(*sources());self.assertEqual(r['average_capital_candidate'],100)
        self.assertAlmostEqual(r['ttm_ep_candidate'],64)
        self.assertAlmostEqual(r['ttm_ep_wacc8_candidate'],62)
        self.assertIsNone(r['official_ep'])
    def test_hash(self):
        b,a,h=sources();h['sha256']='c'*64
        with self.assertRaisesRegex(ValueError,'hash_mismatch'):calculate(b,a,h)
    def test_continuity(self):
        b,a,h=sources();a['current']['debt_candidate']=40
        with self.assertRaisesRegex(ValueError,'continuity'):calculate(b,a,h)
    def test_missing_prior(self):
        b,a,h=sources();h['facts']=[f for f in h['facts'] if f['context']!='Prior1InterimInstant']
        with self.assertRaisesRegex(ValueError,'missing_or_nonpositive'):calculate(b,a,h)
