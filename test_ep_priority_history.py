import unittest
from datetime import datetime
from ep_priority_history import prioritize,select_reports
class PriorityTests(unittest.TestCase):
    def test_rank(self):
        r=dict(code='1301',period='2026-03-31',same_archive_hash=True,annual_ep_candidate=20,annual_ep_wacc8_candidate=10,annual_spread_candidate=.06,current=dict(debt_candidate=20,cash_equivalents=10),doc_id='a')
        ref=dict(status='ok',financial_date='2026-03-31',market_cap=200,turnover20=1e9,close=500)
        rows,n=prioritize([r],{'1301':ref})
        self.assertEqual(n,1)
        self.assertAlmostEqual(rows[0]['ep_ev'],20/210)
        self.assertIsNone(rows[0]['official_pass'])
        self.assertEqual(prioritize([r],{'1301':dict(ref,financial_date='2025-03-31')})[1],0)
    def test_correction(self):
        r=dict(docID='a',secCode='13010',docTypeCode='120',periodStart='2025-04-01',periodEnd='2026-03-31',submitDateTime='2026-06-20T12:00:00',withdrawalStatus='0',disclosureStatus='0',csvFlag='1')
        cutoff=datetime(2026,12,7)
        self.assertEqual(len(select_reports([r,r],{'1301'},2026,cutoff)),1)
        self.assertEqual(select_reports([r,dict(r,docID='b',docTypeCode='130')],{'1301'},2026,cutoff),{})
