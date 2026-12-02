import unittest
import pandas as pd
from pattern_completion import completed,previous_session
class CompletionTests(unittest.TestCase):
    def frame(self):
        ix=pd.bdate_range(end='2026-12-01',periods=30)
        h=pd.DataFrame(dict(Close=109.,Volume=1000.),index=ix)
        h.iloc[-1]=[111.,2000.]
        return h
    def test_cross(self):
        h=self.frame()
        p=dict(pattern='double_bottom',side='long',trigger=110,invalidation=100)
        x=completed([p],h,'2026-12-01')
        self.assertEqual(x[0]['research_stage'],'P5_RESEARCH')
        self.assertEqual(x[0]['relative_volume'],2)
        self.assertFalse(x[0]['official_pass'])
    def test_no_cross(self):
        p=dict(pattern='double_bottom',side='long',trigger=112,invalidation=100)
        self.assertEqual(completed([p],self.frame(),'2026-12-01'),[])
    def test_previous(self):
        self.assertEqual(previous_session(self.frame(),'2026-12-01'),'2026-11-30')
if __name__=='__main__': unittest.main()
