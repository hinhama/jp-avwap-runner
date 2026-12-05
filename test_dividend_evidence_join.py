import unittest
from dividend_evidence_join import assess
class JoinTests(unittest.TestCase):
    def td(self,value=50,day='2026-11-01'):
        return dict(code='1301',disclosure_date=day,pdf_sha256='a'*64,verified=False,quality='CANDIDATE_ONLY',total_dps_candidates=[dict(fiscal_year=2027,fiscal_month=3,forecast_total_dps=value,prior_total_dps=40)],policy_candidates=[dict(kind='special')])
    def annual(self):
        return dict(doc_id='S1',sha256='b'*64,period_end='2026-03-31',submitted_jst='2026-06-20T15:00:00',verified=False,quality='ANNUAL_CANDIDATE_ONLY',cashflow={'operating_cf':100},policy_candidates=[dict(kind='doe')])
    def test_join(self):
        r=assess('1301',{'tdnet':{'1301':[self.td()]},'edinet':{'1301':[self.annual()]}},'2026-12-04',1000)
        self.assertEqual(r['forecast_total_yield_candidate'],.05)
        self.assertEqual(r['policy_kinds'],['doe','special'])
        self.assertEqual(r['annual_candidate']['doc_id'],'S1')
        self.assertIsNone(r['official_pass'])
    def test_conflict_future(self):
        r=assess('1301',{'tdnet':{'1301':[self.td(),self.td(60),self.td(90,'2026-12-05')]}},'2026-12-04')
        self.assertTrue(r['forecast_conflict'])
        self.assertEqual(r['tdnet_documents'],2)
        self.assertNotIn('forecast_total_dps_candidate',r)
    def test_latest_missing(self):
        r=self.td(day='2026-12-01');r['total_dps_candidates']=[]
        x=assess('1301',{'tdnet':{'1301':[self.td(),r]}},'2026-12-04')
        self.assertNotIn('forecast_total_dps_candidate',x)
