import unittest
from avwap_grade_diagnostics import grade_avwap
class GradeTests(unittest.TestCase):
    def evidence(self,gap=.05,slope=.01):
        return dict(quality='POSITION_ONLY',values={k:dict(gap=gap,slope5=slope,
            quality='ENDPOINT_MATCH_RESEARCH',verified=False) for k in ('y','e','s')})
    def test_positive(self):
        x=grade_avwap(self.evidence())
        self.assertEqual(x['research_grade'],'A+')
        self.assertIsNone(x['official_grade'])
        self.assertFalse(x['e_verified'])
    def test_negative(self):
        self.assertEqual(grade_avwap(self.evidence(-.05,-.01))['research_grade'],'D')
    def test_missing(self):
        e=self.evidence();del e['values']['e']
        self.assertIsNone(grade_avwap(e)['research_grade'])
    def test_slope_missing(self):
        e=self.evidence();e['values']['s']['quality']='UNAVAILABLE'
        self.assertIsNone(grade_avwap(e)['research_grade'])
if __name__=='__main__': unittest.main()
