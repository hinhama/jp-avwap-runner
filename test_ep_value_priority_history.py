import unittest
from ep_value_priority_history import pbr_candidates,summarize
class ValuePriorityTests(unittest.TestCase):
    def test_pbr(self):
        r=dict(code='1301',period='2026-03-31',same_archive_hash=True,new_sha256='a'*64,annual_ep_candidate=20,annual_ep_wacc8_candidate=10,annual_spread_candidate=.06,current=dict(debt_candidate=20,cash_equivalents=10,equity=180),doc_id='a')
        ref=dict(status='ok',financial_date='2026-03-31',market_cap=200,turnover20=1e9,close=500,shares_source='dated_share_series')
        rows,total,rejected=pbr_candidates([r],{'1301':ref})
        self.assertEqual(total,1);self.assertEqual(len(rows),1)
        self.assertAlmostEqual(rows[0]['annual_pbr'],200/180)
        rows,total,rejected=pbr_candidates([r],{'1301':dict(ref,market_cap=250)})
        self.assertEqual(len(rows),0);self.assertEqual(rejected['pbr_above_1_2'],1)
    def test_exact_periods(self):
        c=dict(code='1301',period='2026-03-31')
        h=[dict(report=dict(periodEnd=f'{y}-03-31'),ep_candidate=y-2020,operating_cf=10,current=dict(capital_candidate=100),prior=dict(capital_candidate=100)) for y in range(2022,2027)]
        r=summarize(c,h);self.assertTrue(r['increasing_positive_ep']);self.assertTrue(r['operating_cf_all_positive'])
        self.assertIsNone(r['official_grade']);self.assertFalse(summarize(c,h[:-1])['history_complete_candidate'])
