import unittest
from ep_priority_ttm import target_rows,normalize_march_interim
from ep_interim_source import select
class PriorityTTMTests(unittest.TestCase):
    def test_intersection(self):
        r=dict(code='1301',history_complete_candidate=True,increasing_positive_ep=True,operating_cf_all_positive=True)
        src=dict(quality='EP_PRIORITY_EVIDENCE_ONLY',errors={},rows=[r,dict(r,code='1302',operating_cf_all_positive=False),dict(r,code='1303',increasing_positive_ep=None)])
        self.assertEqual([r['code'] for r in target_rows(src)],['1301'])
    def test_partial_source(self):
        with self.assertRaises(ValueError):target_rows(dict(quality='EP_PRIORITY_EVIDENCE_ONLY',errors={'a':'error'},rows=[]))

    def test_fiscal_year_metadata(self):
        r=dict(docID='a',secCode='88500',edinetCode='E03945',periodStart='2025-04-01',periodEnd='2026-03-31',submitDateTime='2025-11-14T13:40:00',docTypeCode='160',withdrawalStatus='0',disclosureStatus='0',csvFlag='1',docInfoEditStatus='1')
        changed=dict(r,periodEnd='2025-09-30',docInfoEditStatus='2')
        rows,blocked=select(normalize_march_interim([r,changed],2025),{'8850'},'2026-12-07T23:59:59')
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['periodEnd'],'2025-09-30')
        self.assertEqual(blocked,0)
    def test_conflicting_status_retained(self):
        r=dict(docID='a',secCode='88500',periodStart='2025-04-01',periodEnd='2026-03-31',submitDateTime='2025-11-14T13:40:00',docTypeCode='160',withdrawalStatus='0',disclosureStatus='0',csvFlag='1')
        rows,blocked=select(normalize_march_interim([r,dict(r,withdrawalStatus='1')],2025),{'8850'},'2026-12-07T23:59:59')
        self.assertEqual(rows,[])
        self.assertEqual(blocked,1)
