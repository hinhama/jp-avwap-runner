import unittest
from ep_scope_debt_replay import continuity, endpoints, valuation

class ReplayTests(unittest.TestCase):
    def test_bond_scope(self):
        base = dict(opening_schedule_yen=12, closing_schedule_yen=15)
        self.assertIsNone(endpoints(base))
        self.assertEqual(endpoints(base | dict(bond_scope="EXPLICIT_NO_SEPARATE_BONDS")), (12,15))
        self.assertEqual(endpoints(base | dict(bond_scope="SEPARATE_BONDS_ADDED",
                            opening_separate_bonds_yen=5, closing_separate_bonds_yen=0)), (17,15))
        with self.assertRaises(ValueError):
            endpoints(base | dict(bond_scope="SEPARATE_BONDS_ADDED", closing_separate_bonds_yen=0))

    def test_continuity(self):
        p = [dict(after=dict(opening_debt_yen=i, closing_debt_yen=i+1)) for i in range(5)]
        self.assertTrue(continuity(p))
        self.assertFalse(continuity(p[1:]))
        p[1]["after"]["opening_debt_yen"] += 1
        self.assertFalse(continuity(p))

    def test_valuation_uses_closing(self):
        p = [dict(ep_yen=12, closing_debt_yen=20, opening_debt_yen=40)]
        valuation(p, 90, 10)
        self.assertEqual(p[0]["ev_yen"], 100)
        self.assertAlmostEqual(p[0]["ep_ev"], .12)
