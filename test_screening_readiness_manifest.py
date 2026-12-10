import unittest,json,tempfile
from pathlib import Path
from datetime import datetime
from screening_readiness_manifest import build,expected_session,dividend_handoff_session
class ManifestTests(unittest.TestCase):
    def test_session(self):
        self.assertEqual(expected_session(datetime.fromisoformat('2026-12-07T08:00:00+09:00')),'2026-12-04')
        self.assertEqual(expected_session(datetime.fromisoformat('2026-12-07T19:00:00+09:00')),'2026-12-07')
    def test_full_and_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def save(p,v):
                path=root/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(v))
            day='2026-12-04'
            basic=dict(asof=day,universe=2,quality='DIAGNOSTIC_ONLY',official_pass_count=None)
            full=dict(basic,coverage='FULL_ATTEMPT',attempted=2,usable=1,unavailable=1,provider_outage=False,market={'hysteresis':{'asof':day,'research_grade':'C'}})
            save('technical_diagnostics/index.json',full)
            save('technical_diagnostics/latest_run.json',{'summary':dict(full,coverage='PILOT')})
            save('dividend_diagnostics/index.json',dict(full,asof='2026-12-03'))
            save('shared_financial/index.json',dict(basic,quality='ANNUAL_PROXY_ONLY',statuses={'ok':2}))
            save('analyst/latest_run.json',dict(collector='success',summary=dict(basic,coverage='PILOT',eligible=2,attempted=1)))
            r=build(root,day)
            self.assertEqual(r['research_inputs_ready'],5)
            self.assertEqual(r['formal_methods_ready'],0)
            self.assertIsNone(r['official_pass_count'])
            self.assertEqual(r['research_regime'],'C')
            self.assertFalse(r['sources']['dividend']['valid'])
            self.assertFalse(r['sources']['analyst']['valid'])
    def test_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=build(tmp,'2026-12-04')
            self.assertEqual(r['research_inputs_ready'],0)
            self.assertIsNone(r['official_pass_count'])

    def test_ep_partial_coverage_and_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'ep_formal/latest.json';p.parent.mkdir()
            day='2026-12-07'
            row=dict(code='1301',formal_status='NOT_EVALUABLE',missing=['annual_debt_verified'])
            p.write_text(json.dumps(dict(asof=day,rule_version='EP_HUNTER_V1',quality='FORMAL_RULE_PARTIAL_COVERAGE',coverage='PRIORITY_COHORT_ONLY',official_pass_count=None,selected=1,evaluated=0,cohort_pass_count=0,cohort_not_evaluable=1,rows=[row])))
            r=build(root,day)
            self.assertEqual(r['methods']['EP']['formal_status'],'PARTIAL_COVERAGE')
            self.assertEqual(r['methods']['EP']['formal_cohort']['not_evaluable'],1)
            self.assertIsNone(r['methods']['EP']['official_pass_count'])
            self.assertEqual(build(root,'2026-12-08')['methods']['EP']['formal_status'],'NOT_EVALUABLE')

    def test_dividend_completion_matches_published_receipt_not_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def save(p,v):
                path=root/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(v))
            day='2026-12-09'
            full=dict(asof=day,universe=2,quality='DIAGNOSTIC_ONLY',coverage='FULL_ATTEMPT',
                      attempted=2,usable=1,unavailable=1,provider_outage=False,official_pass_count=None)
            save('dividend_diagnostics/index.json',full)
            receipt=dict(run_id='42',sha='head',collector='success',publish='success',summary=full)
            save('dividend_diagnostics/published_run.json',receipt)
            self.assertEqual(dividend_handoff_session(root,day,'42','head'),day)
            self.assertIsNone(dividend_handoff_session(root,day,'43','head'))
            self.assertIsNone(dividend_handoff_session(root,day,'42','other'))
            self.assertIsNone(dividend_handoff_session(root,'2026-12-10','42','head'))
            save('screening_readiness/latest.json',dict(asof='2026-12-10'))
            self.assertIsNone(dividend_handoff_session(root,day,'42','head'))
            save('screening_readiness/latest.json',dict(asof=day,sources={'dividend':{'valid':False}}))
            self.assertEqual(dividend_handoff_session(root,'2026-12-10',repair=True),day)
            save('screening_readiness/latest.json',dict(asof=day,sources={
                'dividend':{'valid':False},'technical':{'valid':True}}))
            self.assertIsNone(dividend_handoff_session(root,'2026-12-10',repair=True))
            save('dividend_diagnostics/published_run.json',dict(receipt,summary=dict(full,coverage='PILOT')))
            self.assertIsNone(dividend_handoff_session(root,day,'42','head'))
