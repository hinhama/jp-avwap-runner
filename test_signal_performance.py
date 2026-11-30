import unittest
from signal_performance import evaluate, aggregate

S=dict(signal_date='2026-01-05',limit=100,stop=90,target=120,entry_sessions=2,hold_sessions=3)
def b(d,o,h,l,c): return dict(date=d,open=o,high=h,low=l,close=c)
class TestPerformance(unittest.TestCase):
    def test_unfilled(self):
        self.assertEqual(evaluate(S,[b('2026-01-06',110,115,105,110),b('2026-01-07',110,115,105,110)])['status'],'expired')
    def test_no_lookahead(self):
        self.assertEqual(evaluate(S,[b('2026-01-05',100,125,85,100)])['status'],'pending')
    def test_entry_day_target(self):
        self.assertEqual(evaluate(S,[b('2026-01-06',110,125,95,115)])['status'],'open')
    def test_stop_priority(self):
        r=evaluate(S,[b('2026-01-06',100,105,95,100),b('2026-01-07',100,125,85,110)])
        self.assertEqual(r['reason'],'stop')
        self.assertAlmostEqual(r['net_return'],-.102)
    def test_gap(self):
        r=evaluate(S,[b('2026-01-06',100,105,95,100),b('2026-01-07',80,85,75,80)])
        self.assertEqual(r['exit'],80)
    def test_target(self):
        r=evaluate(S,[b('2026-01-06',98,105,95,100),b('2026-01-07',121,125,110,122)])
        self.assertEqual((r['entry'],r['exit']),(98,121))
    def test_open_target_before_intraday_stop(self):
        r=evaluate(S,[b('2026-01-06',100,105,95,100),b('2026-01-07',125,130,85,100)])
        self.assertEqual((r['reason'],r['exit']),('target',125))
    def test_margin_cost(self):
        r=evaluate(dict(S,financing='margin',annual_financing_rate=.0365),[b('2026-01-06',100,105,95,100),b('2026-01-07',120,125,110,120)])
        self.assertAlmostEqual(r['financing_cost'],.0002)
    def test_time(self):
        r=evaluate(S,[b('2026-01-06',100,105,95,100),b('2026-01-07',100,105,95,100),b('2026-01-08',100,110,95,108)])
        self.assertEqual(r['reason'],'time')
    def test_aggregate(self):
        r=aggregate([dict(methods=['EP','EP','Pattern-0'],regime='C',status='closed',exit_date='2026-01-08',net_return=.1)])
        self.assertEqual(r['overlap:2']['closed'],1)
if __name__=='__main__': unittest.main()
