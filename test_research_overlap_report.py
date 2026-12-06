import unittest
from research_overlap_report import compare
def s(rows):
    return dict(quality='RESEARCH_ONLY',start='2025-01-06',end='2025-01-17',attempted=160,universe=3689,signal_count=len(rows),results=rows)
def r(id,day):
    return dict(id=id,code='1301',signal_date=day,status='pending',methods=['research'],regime='B')
class OverlapTests(unittest.TestCase):
    def test_no_future(self):
        x=compare({'a':s([r('a','2025-01-06')]),'b':s([r('b','2025-01-07')])})
        self.assertEqual(x['methods']['a']['5']['recorded_other_method']['signals'],0)
        self.assertEqual(x['methods']['b']['5']['recorded_other_method']['signals'],1)
        self.assertEqual(x['same_day_multi_method'],0)
    def test_same_day(self):
        x=compare({'a':s([r('a','2025-01-06'),r('a2','2025-01-06')]),'b':s([r('b','2025-01-06')])})
        self.assertEqual(x['same_day_multi_method'],1)
        self.assertEqual(x['methods']['a']['0']['recorded_other_method']['signals'],2)
