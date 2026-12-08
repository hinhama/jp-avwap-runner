import unittest,json
from pathlib import Path
from ep_hunter_formal import grade,build
RULES=json.loads(Path('ep_hunter_rules_v1.json').read_text())
def inputs():
    h=dict(code='1301',history=[dict(ep_candidate=x) for x in (10,12,14,16,20)],increasing_positive_ep=True,operating_cf_all_positive=True,ep_ev=.06,spread=.10,ep_stress=15,capital_continuity=[True]*4)
    t=dict(ttm_ep_ev_candidate=.06,ttm_capital_bridge=dict(ttm_ep_wacc8_candidate=20))
    v=dict(annual_roic=.16,annual_per=10,annual_pbr=1.1,cashflow=dict(fcf_research=10,cashflow_verified=True))
    f=dict(ttm_ep_yoy_candidate=.25,forecast_ep_constant_capital_candidate=25,forecast_ep_vs_annual_candidate=.25,annual_debt_complete_verified=True,ttm_debt_complete_verified=True,forecast_evidence=dict(latest_revision_verified=True))
    m=dict(research_market_regime='C')
    return h,t,v,f,m
class FormalTests(unittest.TestCase):
    def test_s_and_independent_timing(self):
        r=grade(*inputs(),RULES)
        self.assertEqual(r['official_grade'],'S')
        self.assertEqual(r['timing'],'DEFER')
        self.assertFalse(r['official_buy_permission'])
        self.assertEqual(r['value_dividend_status'],'NOT_EVALUABLE')
    def test_a(self):
        h,t,v,f,m=inputs();f['ttm_ep_yoy_candidate']=.15
        self.assertEqual(grade(h,t,v,f,m,RULES)['official_grade'],'A')
    def test_missing(self):
        h,t,v,f,m=inputs();f['annual_debt_complete_verified']=False
        r=grade(h,t,v,f,m,RULES)
        self.assertIsNone(r['official_pass']);self.assertEqual(r['formal_status'],'NOT_EVALUABLE')
    def test_fail(self):
        h,t,v,f,m=inputs();f['ttm_ep_yoy_candidate']=.01
        self.assertEqual(grade(h,t,v,f,m,RULES)['formal_status'],'FAIL')
    def test_partial_negative(self):
        h,t,v,f,m=inputs();f.update(ttm_ep_yoy_candidate=.01,ttm_debt_complete_verified=False)
        r=grade(h,t,v,f,m,RULES)
        self.assertEqual(r['numerical_screening'],'FAIL');self.assertIsNone(r['official_pass'])
    def test_no_whole_market_count(self):
        rows=inputs();qualities=['EP_PRIORITY_EVIDENCE_ONLY','EP_PRIORITY_TTM_EVIDENCE_ONLY','EP_VALUATION_EVIDENCE_ONLY','EP_FINANCIAL_COMPLETION_RESEARCH_ONLY','EP_MARKET_EVIDENCE_ONLY']
        src=[dict(asof='2026-12-07',quality=q,rows=[dict(r,code='1301')]) for q,r in zip(qualities,rows)]
        r=build(*src,RULES)
        self.assertEqual(r['cohort_pass_count'],1);self.assertIsNone(r['official_pass_count'])
        with self.assertRaisesRegex(ValueError,'stale'):build(*src,RULES,expected_asof='2026-12-08')
