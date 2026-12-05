import unittest
from dividend_policy_candidates import extract
class PolicyCandidateTests(unittest.TestCase):
    def test_candidates(self):
        rows=extract('累進配当を基本とし、ＤＯＥ３％を目安とする。普通配当50円、記念配当10円。',4)
        self.assertEqual({r['kind'] for r in rows},{'progressive','doe','ordinary','special'})
        self.assertTrue(all(r['page']==4 and not r['verified'] for r in rows))
    def test_negation(self):
        rows=extract('累進配当方針を廃止する。',2)
        self.assertEqual({r['kind'] for r in rows},{'progressive','policy_change'})
        self.assertTrue(all(not r['verified'] for r in rows))
    def test_empty(self):
        self.assertEqual(extract('営業利益は増加した。',1),[])
