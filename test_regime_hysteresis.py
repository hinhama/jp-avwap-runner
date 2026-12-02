import unittest
import pandas as pd
from regime_hysteresis import transition,history
class RegimeTests(unittest.TestCase):
    def test_immediate_cut(self):
        self.assertEqual(transition('A','C','A',2),('C',None,0))
    def test_recovery(self):
        a=transition('C','A')
        self.assertEqual(a,('C','B',1))
        a=transition(a[0],'A',a[1],a[2])
        self.assertEqual(a,('B',None,0))
        for i in range(3): a=transition(a[0],'A',a[1],a[2])
        self.assertEqual(a,('A',None,0))
    def test_reset(self):
        self.assertEqual(transition('B','B','A',2),('B',None,0))
    def test_history(self):
        ix=pd.bdate_range(end='2026-12-01',periods=260)
        h=pd.DataFrame({'Close':range(100,360)},index=ix)
        x=history(h,'2026-12-01')
        self.assertEqual(x['research_grade'],'A')
        self.assertIsNone(x['official_grade'])
if __name__=='__main__': unittest.main()
