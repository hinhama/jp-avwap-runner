import unittest
from analyst_consensus_input import normalize
from analyst_hunter_diagnostics import assess
class ConsensusTests(unittest.TestCase):
    def test_scale(self):
        x=normalize(dict(recommendationMean=1.7,numberOfAnalystOpinions=8,
             targetMeanPrice=130,currentPrice=100,currency='JPY'),100)
        self.assertAlmostEqual(x['consensus_5_bullish'],4.3)
        a=assess(x)
        self.assertTrue(a['basic_gate'])
        self.assertEqual(a['observed_score'],45)
        self.assertIsNone(a['research_grade'])
        self.assertFalse(a['official_pass'])
    def test_currency_mismatch(self):
        x=normalize(dict(targetMeanPrice=130,currentPrice=100,currency='USD'),100)
        self.assertIsNone(x['target_mean'])
    def test_price_mismatch(self):
        x=normalize(dict(targetMeanPrice=130,currentPrice=50,currency='JPY'),100)
        self.assertIsNone(x['target_mean'])
    def test_extreme_upside(self):
        x=normalize(dict(targetMeanPrice=200,currentPrice=100,currency='JPY'),100)
        self.assertIn('extreme_target_upside',assess(x)['quality_flags'])
if __name__=='__main__': unittest.main()
