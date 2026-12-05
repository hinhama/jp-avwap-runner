import unittest
from dividend_readiness import assess,summarize
class ReadinessTests(unittest.TestCase):
    def test_missing(self):
        r=assess({})
        self.assertIn('verified_latest_ordinary_dps',r['missing'])
        self.assertIn('same_session_regime',r['missing'])
        self.assertIsNone(r['official_pass'])
    def test_candidate_overlap(self):
        row=dict(code='1301',status='ok',watch=True,evidence_candidates=dict(tdnet_documents=1,annual_documents=1,forecast_total_dps_candidate=50))
        row['readiness']=assess(row)
        queue,s=summarize([row])
        self.assertEqual(s['three_source_overlap'],1)
        self.assertEqual(queue[0]['priority_points'],4)
        self.assertIn('verified_latest_ordinary_dps',queue[0]['missing'])
        self.assertIsNone(s['official_pass_count'])
    def test_conflict(self):
        r=assess(dict(evidence_candidates=dict(forecast_total_dps_candidate=50,forecast_conflict=True)))
        self.assertFalse(r['observed']['total_forecast'])
        self.assertIn('resolve_forecast_conflict',r['missing'])
