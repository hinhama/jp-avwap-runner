import unittest
from ep_priority_ttm import target_rows
class PriorityTTMTests(unittest.TestCase):
    def test_intersection(self):
        r=dict(code='1301',history_complete_candidate=True,increasing_positive_ep=True,operating_cf_all_positive=True)
        src=dict(quality='EP_PRIORITY_EVIDENCE_ONLY',errors={},rows=[r,dict(r,code='1302',operating_cf_all_positive=False),dict(r,code='1303',increasing_positive_ep=None)])
        self.assertEqual([r['code'] for r in target_rows(src)],['1301'])
    def test_partial_source(self):
        with self.assertRaises(ValueError):target_rows(dict(quality='EP_PRIORITY_EVIDENCE_ONLY',errors={'a':'error'},rows=[]))
