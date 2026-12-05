import unittest
from dividend_review_shortlist import assess
class ReviewTests(unittest.TestCase):
    def row(self):
        return dict(code='1301',status='ok',close=1000,historical_mean_yields={'1':.04},evidence_candidates=dict(forecast_total_dps_candidate=50,prior_total_dps_candidate=40,annual_candidate=dict(cashflow=dict(operating_cf=100,fcf_research=80,dividends_paid_research=60))))
    def test_priority(self):
        r=assess(self.row())
        self.assertEqual(r['status'],'PRIORITY_EVIDENCE_REVIEW')
        self.assertEqual(r['yield_ratio'],1.25)
        self.assertIsNone(r['official_pass'])
    def test_cut(self):
        x=self.row();x['evidence_candidates']['prior_total_dps_candidate']=60
        self.assertEqual(assess(x)['status'],'LOWER_REVIEW_PRIORITY')
    def test_missing_cf(self):
        x=self.row();del x['evidence_candidates']['annual_candidate']
        self.assertEqual(assess(x)['status'],'MISSING_CANDIDATE_INPUT')
    def test_conflict(self):
        x=self.row();x['evidence_candidates']['forecast_conflict']=True
        self.assertEqual(assess(x)['status'],'CONFLICT_REVIEW')
