import json
import unittest
from pathlib import Path

from ep_hunter_formal import grade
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

    def gs_yuasa_facts(self):
        root = Path(__file__).resolve().parent
        evidence = json.loads((root / "data/ep_formal/evidence_reviews/2026-12-11-6674-fcf.json").read_text())
        for year in evidence["years"]:
            yield year, assess([fact(k, year[k] * 1_000_000) for k in
                                ("cf", "investing_cf", "ppe_purchase", "intangible_purchase")])

    def test_gs_yuasa_annual_fcf_uses_gross_purchases(self):
        for year, cashflow in self.gs_yuasa_facts():
            with self.subTest(year=year["ended"]):
                self.assertEqual(cashflow["fcf_research"], year["fcf_expected"] * 1_000_000)
                self.assertLess(cashflow["fcf_research"], 0)
                if year["ended"] == "2026-03-31":
                    self.assertEqual(cashflow["operating_plus_investing_cf"], 4_645_000_000)

    def test_gs_yuasa_verified_negative_input_is_not_a_formal_upgrade(self):
        root = Path(__file__).resolve().parent
        rules = json.loads((root / "ep_hunter_rules_v1.json").read_text())
        cashflow = list(self.gs_yuasa_facts())[-1][1]
        cashflow["cashflow_verified"] = True
        result = grade({"code": "6674"}, {}, {"cashflow": cashflow}, {}, {}, rules)
        self.assertFalse(result["checks"]["fcf_positive"])
        self.assertEqual(result["numerical_screening"], "FAIL")
        self.assertEqual(result["formal_status"], "NOT_EVALUABLE")
        self.assertFalse(result["official_buy_permission"])
