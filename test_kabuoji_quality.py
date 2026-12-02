import unittest
from kabuoji_quality_diagnostics import assess
class QualityTests(unittest.TestCase):
    def financial(self):
        return dict(status='ok',price_date='2026-12-01',nopat=20,capital=100,
                    interest_debt=10,cash=15,ep=14,ep_previous=12,ep_two_years_ago=10)
    def technical(self):
        return dict(fujiko_inputs=dict(stage2_proxy=True,research_phase='ACE_PROXY',
            freshness='FRESH',overheated=False),avwap=dict(grade_diagnostics=dict(research_grade='A')))
    def test_overlap(self):
        x=assess(self.financial(),self.technical(),'2026-12-01')
        self.assertTrue(x['research_overlap'])
        self.assertFalse(x['official_pass'])
        self.assertIsNone(x['official_score'])
    def test_stale(self):
        self.assertIsNone(assess(self.financial(),self.technical(),'2026-12-02')['financial_research'])
    def test_unknown_freshness(self):
        t=self.technical();t['fujiko_inputs']['freshness']='UNKNOWN'
        self.assertFalse(assess(self.financial(),t,'2026-12-01')['research_overlap'])
if __name__=='__main__': unittest.main()
