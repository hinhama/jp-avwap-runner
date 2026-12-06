import unittest
from research_backtest_report import report
def row(code,signal,exit,ret,regime='B'):
    return dict(code=code,signal_date=signal,exit_date=exit,net_return=ret,regime=regime,status='closed',methods=['research'],relative_strength={'20':.1})
class ReportTests(unittest.TestCase):
    def test_year_and_cost(self):
        rows=[row('1301','2025-12-30','2026-01-06',.02),row('1302','2025-06-01','2025-06-05',.01),row('1303','2026-03-01','2026-03-05',-.01,'C')]
        r=report(rows)['variants']
        self.assertEqual(r['all']['by_signal_year']['2025']['closed'],1)
        self.assertEqual(r['all']['by_signal_year']['2025']['excluded_cross_year_or_unresolved'],1)
        self.assertAlmostEqual(r['AB_only']['cost_sensitivity']['50']['expectancy'],.012)
        self.assertEqual(r['AB_only']['cost_sensitivity']['20']['distinct_closed_codes'],2)
