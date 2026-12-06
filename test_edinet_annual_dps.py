import unittest
from edinet_annual_dps import assess
def fact(value,ctx='CurrentYearDuration_NonConsolidatedMember',interim=False):
    return dict(element='jpcrp_cor:'+('Interim' if interim else '')+'DividendPaidPerShareSummaryOfBusinessResults',context=ctx,unit='JPYPerShares',value=value)
class DpsTests(unittest.TestCase):
    def test_offsets(self):
        r=assess([fact('100'),fact('80','Prior1YearDuration_NonConsolidatedMember'),fact('－',interim=True)])
        self.assertEqual(r[-1]['annual_dps'],100)
        self.assertEqual(r[-2]['annual_dps'],80)
        self.assertIsNone(r[-1]['interim_dps'])
        self.assertFalse(r[-1]['ordinary_verified'])
        self.assertFalse(r[-1]['share_basis_verified'])
    def test_conflicts(self):
        r=assess([fact('50'),fact('60')])[-1]
        self.assertIsNone(r['annual_dps'])
        self.assertEqual(r['annual_status'],'unresolved')
    def test_zero(self):
        self.assertEqual(assess([fact('0')])[-1]['annual_dps'],0)
