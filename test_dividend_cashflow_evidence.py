import unittest
from dividend_cashflow_evidence import assess
from edinet_history_facts import TAGS

def fact(key,value):
    return dict(element=sorted(TAGS[key])[0],context='CurrentYearDuration',unit='JPY',value=str(value))

class CashflowTests(unittest.TestCase):
    def test_complete(self):
        r=assess([fact('cf',100),fact('ppe_purchase',-25),fact('intangible_purchase',-5),fact('cash_dividends_paid',-35)])
        self.assertEqual(r['fcf_research'],70)
        self.assertEqual(r['fcf_payout_research'],.5)
        self.assertFalse(r['cashflow_verified'])
        self.assertIsNone(r['free_cf'])
    def test_missing_and_overlap(self):
        for facts in [[fact('cf',100),fact('ppe_purchase',-30)], [fact('cf',100),fact('noncurrent_purchase',-30),fact('ppe_purchase',-30)], [fact('cf',100),fact('noncurrent_purchase',30)]]:
            self.assertIsNone(assess(facts)['fcf_research'])
    def test_combined(self):
        self.assertEqual(assess([fact('cf',100),fact('noncurrent_purchase',-30)])['fcf_research'],70)
    def test_conflicting_cashflow(self):
        self.assertIsNone(assess([fact('cf',100),fact('cf',110),fact('noncurrent_purchase',-30)])['fcf_research'])

    def test_conflicting_component_not_absent(self):
        r=assess([fact('cf',100),fact('noncurrent_purchase',-30),fact('ppe_purchase',-10),fact('ppe_purchase',-20)])
        self.assertEqual(r['fact_status']['ppe_purchase'],'conflict')
        self.assertIsNone(r['fcf_research'])
    def test_conflicting_aggregate_not_absent(self):
        r=assess([fact('cf',100),fact('noncurrent_purchase',-30),fact('noncurrent_purchase',-40),fact('ppe_purchase',-20),fact('intangible_purchase',-10)])
        self.assertEqual(r['fact_status']['noncurrent_purchase'],'conflict')
        self.assertIsNone(r['fcf_research'])
