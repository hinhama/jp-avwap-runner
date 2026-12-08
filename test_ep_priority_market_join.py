import unittest
from ep_priority_market_join import technical_row,join
class MarketJoinTests(unittest.TestCase):
    def test_missing_slope(self):
        r=technical_row(dict(status='ok',avwap=dict(values={k:dict(gap=.01,quality='ENDPOINT_MATCH_RESEARCH',slope5=.01) for k in ('y','e')})))
        self.assertIsNone(r['above_count']);self.assertIsNone(r['rising_count']);self.assertIsNone(r['official_grade'])
    def test_three_anchors(self):
        r=technical_row(dict(status='ok',avwap=dict(values={k:dict(gap=.01,quality='ENDPOINT_MATCH_RESEARCH',slope5=.01) for k in ('y','e','s')})))
        self.assertEqual(r['above_count'],3);self.assertEqual(r['rising_count'],3)
    def test_stale(self):
        with self.assertRaises(ValueError):join(dict(quality='EP_FINANCIAL_COMPLETION_RESEARCH_ONLY',asof='2026-12-07'),dict(quality='DIAGNOSTIC_ONLY',asof='2026-12-04'),[],'unused')
