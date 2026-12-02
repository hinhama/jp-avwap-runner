import unittest
import pandas as pd
from analyst_vendor_revisions import eps_revision,rating_changes
class TestRevisions(unittest.TestCase):
    def test_eps(self):
        self.assertAlmostEqual(eps_revision(pd.DataFrame({'current':[120],'30daysAgo':[100]},index=['0y'])),.2)
    def test_negative_base(self):
        self.assertIsNone(eps_revision(pd.DataFrame({'current':[10],'30daysAgo':[-10]},index=['0y'])))
    def test_rating(self):
        f=pd.DataFrame({'Action':['main','up','down','up']},index=pd.to_datetime(['2026-08-01','2026-10-01','2026-11-01','2026-12-03']))
        self.assertEqual(rating_changes(f,'2026-12-02'),(1,1))
    def test_truncated(self):
        f=pd.DataFrame({'Action':['up']},index=pd.to_datetime(['2026-11-01']))
        self.assertEqual(rating_changes(f,'2026-12-02'),(None,None))
if __name__=='__main__': unittest.main()
