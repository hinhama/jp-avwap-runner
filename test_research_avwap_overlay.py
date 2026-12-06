import unittest
import pandas as pd
import exchange_calendars as xc
from research_avwap_overlay import assess
class OverlayTests(unittest.TestCase):
    def setUp(self):
        c=xc.get_calendar('XTKS')
        ix=pd.DatetimeIndex([pd.Timestamp(x.date()) for x in c.sessions_in_range('2024-01-04','2025-03-31')])
        self.h=pd.DataFrame(dict(High=101.,Low=99.,Close=100.,Volume=1000.),index=ix)
        self.day='2025-03-28'
    def test_causal(self):
        h=self.h.copy()
        h.loc['2025-03-31','Low']=1
        h.loc['2025-03-28','Low']=98
        r=assess(h,self.day)
        self.assertEqual(r,assess(h.loc[:self.day],self.day))
        self.assertEqual(r['values']['y']['anchor'],'2025-01-06')
        self.assertNotEqual(r['values']['s']['anchor'],self.day)
        self.assertIsNone(r['official_grade'])
        self.assertIsNone(r['e'])
    def test_missing(self):
        with self.assertRaises(ValueError):
            assess(self.h.drop(pd.Timestamp('2025-02-03')),self.day)
