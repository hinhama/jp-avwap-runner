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
