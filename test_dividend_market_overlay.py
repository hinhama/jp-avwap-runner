import unittest,json,tempfile
from pathlib import Path
from dividend_market_overlay import load,assess

class OverlayTests(unittest.TestCase):
    def test_timing(self):
        row={'status':'ok','avwap':{'grade_diagnostics':{'research_grade':'A+','retest_long':True,'e_verified':True}}}
        for grade,expected in [('C','DEFER_NEW_BUY_WEAK_MARKET'),('A','PRIORITY_RESEARCH_ONLY')]:
            r=assess(row,{'hysteresis':{'asof':'2026-12-04','research_grade':grade}},'2026-12-04')
            self.assertEqual(r['timing_research'],expected)
            self.assertIsNone(r['allocation_multiplier'])
            self.assertIsNone(r['official_trade_permission'])
        self.assertEqual(assess(row,{},'2026-12-04')['timing_research'],'HOLD_MISSING_REGIME')
        self.assertEqual(assess({}, {'hysteresis':{'asof':'2026-12-04','research_grade':'A'}}, '2026-12-04')['timing_research'],'HOLD_MISSING_AVWAP')
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'index.json').write_text(json.dumps(dict(asof='2026-12-04',coverage='FULL_ATTEMPT',universe=1,attempted=1,usable=1)))
            (p/'all.json').write_text(json.dumps([dict(code='1301',status='ok')]))
            self.assertIn('1301',load(p,'2026-12-04',1)[1])
            with self.assertRaises(ValueError):load(p,'2026-12-07',1)
