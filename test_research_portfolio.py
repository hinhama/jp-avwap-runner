import unittest
from research_portfolio import simulate
D=['2025-01-06','2025-01-07','2025-01-08']
def signal(code):
    return dict(id=code,code=code,signal_date=D[0],limit=100,stop=80,target=120,entry_sessions=2,hold_sessions=3)
class PortfolioTests(unittest.TestCase):
    def test_nav(self):
        h=dict(zip(D,[(100,101,99,100),(100,105,85,90),(120,125,119,120)]))
        r=simulate([signal('A')],{'A':h},D,initial=1000,weight=.5,cost_bps=0)
        self.assertEqual(r['curve'][0]['positions'],0)
        self.assertEqual(r['curve'][0]['reserved'],500)
        self.assertEqual(r['curve'][1]['nav'],950)
        self.assertEqual(r['final_nav'],1100)
        self.assertAlmostEqual(r['daily_close_max_drawdown_pct'],5)
    def test_cash_limit(self):
        h={d:(100,101,99,100) for d in D}
        r=simulate([signal('A'),signal('B')],{'A':h,'B':h},D,initial=1000,weight=.6,cost_bps=0)
        self.assertEqual(r['counts']['skipped_cash'],1)
        self.assertEqual(r['counts']['filled'],1)
    def test_missing_active(self):
        h={D[0]:(100,101,99,100),D[1]:(100,101,99,100)}
        with self.assertRaises(ValueError):simulate([signal('A')],{'A':h},D)

    def test_zero_volume_no_execution(self):
        h={D[0]:(100,101,99,100,1000),D[1]:(100,125,75,100,0),D[2]:(100,101,99,100,1000)}
        r=simulate([signal('A')],{'A':h},D,initial=1000,weight=.5,cost_bps=0)
        self.assertEqual(r['counts']['nontrading_order_days'],1)
        self.assertEqual(r['curve'][1]['positions'],0)
        self.assertEqual(r['curve'][2]['positions'],1)
    def test_zero_volume_position_mark(self):
        h={D[0]:(100,101,99,100,1000),D[1]:(100,101,99,100,1000),D[2]:(100,130,75,90,0)}
        r=simulate([signal('A')],{'A':h},D,initial=1000,weight=.5,cost_bps=0)
        self.assertEqual(r['counts']['nontrading_position_days'],1)
        self.assertEqual(r['closed'],0)
        self.assertEqual(r['final_nav'],950)

    def test_financing_calendar_days(self):
        days=['2025-01-09','2025-01-10','2025-01-14']
        h=dict(zip(days,[(100,101,99,100),(100,101,99,100),(120,125,119,120)]))
        s=dict(signal('A'),signal_date=days[0])
        r=simulate([s],{'A':h},days,initial=1000,weight=.5,cost_bps=0,annual_financing_rate=.0365)
        self.assertAlmostEqual(r['financing_total'],.25)
        self.assertAlmostEqual(r['final_nav'],1099.75)
    def test_financed_exposure(self):
        h={d:(100,101,99,100) for d in D}
        r=simulate([signal('A'),signal('B')],{'A':h,'B':h},D,initial=1000,weight=.7,cost_bps=0,gross_cap=1.5)
        self.assertEqual(r['counts']['filled'],2)
        self.assertAlmostEqual(r['peak_gross_ratio'],1.4)
        self.assertAlmostEqual(r['curve'][1]['cash'],-400)
