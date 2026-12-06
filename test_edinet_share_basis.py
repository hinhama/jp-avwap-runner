import unittest
from edinet_share_basis import assess,events
class BasisTests(unittest.TestCase):
    def test_mixed(self):
        r=dict(period_end='2026-03-31',reported_dps_history=[dict(fiscal_year_offset=0,annual_dps=78,interim_dps=50)],share_basis_candidates=[dict(text='2026年1月1日付で普通株式1株につき3株の割合で株式分割を行っており、中間配当は株式分割前の金額を記載し、期末配当は株式分割後の金額を記載。')])
        x=assess(r,'2026-12-04')
        self.assertEqual(x['adjusted_annual_candidate'],44.67)
        self.assertFalse(x['share_basis_verified'])
        self.assertIsNone(assess(r,'2025-12-31')['adjusted_annual_candidate'])
        r['share_basis_candidates'][0]['text']='2026年1月1日付で普通株式1株につき3株の割合で株式分割。'
        self.assertIsNone(assess(r,'2026-12-04')['adjusted_annual_candidate'])
    def test_conflict(self):
        notes=[dict(text='2026年1月1日付で普通株式1株につき'+str(n)+'株の割合で株式分割') for n in (2,3)]
        self.assertTrue(events(notes,'2026-12-04')[0]['conflict'])
