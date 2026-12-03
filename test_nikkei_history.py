import unittest
import pandas as pd
from nikkei_history import acquire
class Fake:
    def __init__(self,frames): self.frames=iter(frames)
    def history(self,**kwargs): return next(self.frames)
class NikkeiTests(unittest.TestCase):
    def test_fallback(self):
        h=pd.DataFrame({'Close':range(100,350)},index=pd.bdate_range(end='2026-12-02',periods=250))
        stale=h.iloc[:-1]
        result,source=acquire(Fake([stale,h]),'2026-12-02')
        self.assertEqual(source,'explicit_range')
        self.assertEqual(len(result),250)
        with self.assertRaises(ValueError): acquire(Fake([stale,stale]),'2026-12-02')
