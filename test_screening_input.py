import unittest
from screening_input import build

def row(code='1301', **kw):
    r=dict(code=code,name='fixture',status='ok',price_date='2026-12-01',
           stale_sessions='0',close_adjusted='110',y_avwap='100',
           s_avwap='105',e_avwap='108',e_source='tdnet_api_candidate_unverified')
    r.update(kw)
    return r

class TestInputs(unittest.TestCase):
    def test_quality_and_counts(self):
        a=build([row(),row('130A',e_avwap=''),
                 row('1332',price_date='2026-11-30'),
                 row('1333',close_adjusted='99')],'2026-12-01')
        self.assertEqual(a['counts'],dict(total=4,current=3,unusable=1,
                            above_y_s=2,above_all_provisional=1))
        self.assertIsNone(a['official_pass_count'])
        self.assertTrue(all(r['decision']=='input_only' for r in a['candidates']))
    def test_duplicate(self):
        with self.assertRaises(ValueError): build([row(),row()],'2026-12-01')
    def test_invalid(self):
        with self.assertRaises(ValueError): build([row(close_adjusted='nan')],'2026-12-01')
    def test_no_e(self):
        a=build([row(e_avwap='nan')],'2026-12-01')
        self.assertFalse(a['candidates'][0]['above_all_provisional'])

if __name__=='__main__': unittest.main()
