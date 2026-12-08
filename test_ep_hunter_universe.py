import unittest,json
from pathlib import Path
from ep_hunter_full_history import candidates
from ep_hunter_universe import build
RULES=json.loads(Path('ep_hunter_rules_v1.json').read_text())
class UniverseTests(unittest.TestCase):
    def test_no_value_or_liquidity_limit(self):
        rows=[];refs={}
        for n in range(1000,1060):
            c=str(n);rows.append(dict(code=c,period='2026-03-31',same_archive_hash=True,new_sha256='a'*64,doc_id=c,annual_ep_candidate=20,annual_ep_wacc8_candidate=10,annual_spread_candidate=.06,current=dict(debt_candidate=20,cash_equivalents=10)))
            refs[c]=dict(status='ok',financial_date='2026-03-31',market_cap=200,close=100,turnover20=1)
        self.assertEqual(len(candidates(rows,refs,RULES)),60)
    def test_missing_not_fail(self):
        p=dict(quality='PRIMARY_ANNUAL_RESEARCH_ONLY',errors={},attempted=0,usable=0,rows=[])
        h=dict(quality='EP_PRIORITY_EVIDENCE_ONLY',errors={},asof='2026-12-07',coverage='FULL_ELIGIBLE_PRIMARY_MARCH_COHORT',rows=[])
        f=dict(quality='FORMAL_RULE_PARTIAL_COVERAGE',asof='2026-12-07',rule_version='EP_HUNTER_V1',rows=[])
        r=build({'1301':{'status':'ok'}},'2026-12-07',p,h,f,RULES)
        self.assertEqual(r['attempted'],1);self.assertEqual(r['not_evaluable'],1)
        self.assertIsNone(r['official_pass_count'])
        self.assertEqual(r['rows'][0]['remaining_evidence'],['matched_primary_annual_source_missing'])
