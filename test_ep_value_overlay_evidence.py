import json
import unittest
from pathlib import Path
from ep_value_overlay_evidence import evaluate

RULES=json.loads(Path("ep_hunter_rules_v1.json").read_text())
ROW=json.loads(Path("data/ep_formal/evidence_reviews/2026-12-11-9934-dividend.json").read_text())

class OverlayTest(unittest.TestCase):
    def test_special_never_promotes_ordinary_gate(self):
        r=evaluate(ROW,RULES)
        self.assertEqual(r["ordinary_yield_gate"],"BELOW")
        self.assertEqual(r["max_price_at_ordinary_yield_threshold_yen"],"2125")
        self.assertIsNone(r["official_pass"])
        # Including the special dividend at 2,500 yen would exceed 4%.
        r=evaluate(ROW|{"price":ROW["price"]|{"yen":2500}},RULES)
        self.assertGreater(r["total_yield"],.04)
        self.assertEqual(r["ordinary_yield_gate"],"BELOW")
    def test_share_basis_or_mismatched_date_is_rejected(self):
        for patch in ({"share_basis":"pre-split"},{"session":"2026-12-10"}):
            with self.assertRaises(ValueError):
                evaluate(ROW|{"price":ROW["price"]|patch},RULES)
    def test_ordinary_hits_exact_threshold(self):
        r=evaluate(ROW|{"price":ROW["price"]|{"yen":2125}},RULES)
        self.assertEqual(r["ordinary_yield_gate"],"MET")

    def test_3153_uses_ordinary_not_anniversary_dividend(self):
        row=json.loads(Path("data/ep_formal/evidence_reviews/2026-12-10-3153-dividend.json").read_text())
        result=evaluate(row,RULES)
        self.assertEqual(result["ordinary_yield_gate"],"BELOW")
        self.assertAlmostEqual(result["ordinary_yield"],60/2787)
        self.assertEqual(result["max_price_at_ordinary_yield_threshold_yen"],"1500")

    def test_4220_total_can_rule_out_but_cannot_promote(self):
        row=json.loads(Path("data/ep_formal/evidence_reviews/2026-12-10-4220-dividend.json").read_text())
        result=evaluate(row,RULES)
        self.assertEqual(result["ordinary_yield_gate"],"BELOW_EVEN_IF_ALL_ORDINARY")
        self.assertIsNone(result["ordinary_yield"])
        self.assertEqual(result["upper_bound_price_at_threshold_yen"],"2225")
        for close in (2225,2000):
            result=evaluate(row|{"price":row["price"]|{"yen":close}},RULES)
            self.assertEqual(result["ordinary_yield_gate"],"NOT_EVALUABLE")
            self.assertIsNone(result["official_pass"])

    def test_unknown_breakdown_cannot_mix_in_components(self):
        row=json.loads(Path("data/ep_formal/evidence_reviews/2026-12-10-4220-dividend.json").read_text())
        with self.assertRaises(ValueError):
            evaluate(row|{"dividend":row["dividend"]|{"special_yen":0}},RULES)
