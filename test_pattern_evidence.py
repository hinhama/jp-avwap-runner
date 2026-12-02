import unittest
from pattern_evidence import avwap_evidence, extra_points, stage_proxy

class EvidenceTests(unittest.TestCase):
    def row(self):
        return dict(status='ok',price_date='2026-12-01',stale_sessions='0',
                    close_adjusted='100',y_avwap='95',s_avwap='90',e_avwap='101',
                    e_source='tdnet_api_candidate_unverified')
    def test_aligned(self):
        a=avwap_evidence(self.row(),'2026-12-01',100)
        self.assertEqual(a['quality'],'POSITION_ONLY')
        self.assertTrue(a['values']['y']['above'])
        self.assertFalse(a['values']['e']['verified'])
        self.assertIsNone(a['grade'])
    def test_stale(self):
        self.assertEqual(avwap_evidence(self.row(),'2026-12-02',100)['quality'],'UNAVAILABLE')
    def test_price_mismatch(self):
        self.assertEqual(avwap_evidence(self.row(),'2026-12-01',50)['quality'],'UNALIGNED')
    def test_partial(self):
        f=dict(ma={'25':95,'75':90},close=100,ma25_rising=True,relative_volume=.7,
               avwap=avwap_evidence(self.row(),'2026-12-01',100))
        p=extra_points({'side':'long'},f)
        self.assertEqual(p['ma'],10)
        self.assertEqual(p['volume_supply_partial'],15)
        self.assertNotIn('volume_supply',p)
    def test_stage(self):
        self.assertEqual(stage_proxy({'gap':.01},{'rr_at_least_2':True}),'P4_RESEARCH')
        self.assertEqual(stage_proxy({'gap':.01},{'rr_at_least_2':False}),'P3_RESEARCH')
        self.assertIsNone(stage_proxy({'gap':.01},None))

if __name__=='__main__': unittest.main()
