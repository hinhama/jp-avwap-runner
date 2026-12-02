import unittest
from analyst_revision_history import revisions,append
class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.now=dict(target_mean=120,currency='JPY',quote_aligned=True,split_basis_verified=True,share_basis_id='basis1')
        self.old={**self.now,'target_mean':100}
    def test_revision(self):
        a=revisions({'2026-11-02':self.old,'2026-09-03':self.old},'2026-12-02',self.now)
        self.assertAlmostEqual(a['target_revision_1m'],.2)
        self.assertAlmostEqual(a['target_revision_3m'],.2)
    def test_future_or_late(self):
        self.assertIsNone(revisions({'2026-11-03':self.old},'2026-12-02',self.now)['target_revision_1m'])
    def test_share_basis(self):
        self.assertIsNone(revisions({'2026-11-02':{**self.old,'share_basis_id':'other'}},'2026-12-02',self.now)['target_revision_1m'])
    def test_immutable(self):
        self.assertEqual(append({'2026-12-02':self.old},'2026-12-02',self.now)['2026-12-02'],self.old)
if __name__=='__main__': unittest.main()
