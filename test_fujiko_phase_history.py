import unittest
from fujiko_phase_history import update
class PhaseTests(unittest.TestCase):
    def row(self,phase):
        return {'code':'1301','fujiko_inputs':{'research_phase':phase}}
    def test_unknown_initial(self):
        r=self.row('ACE_PROXY');update([r],'2026-12-01',{},True)
        self.assertEqual(r['fujiko_inputs']['freshness'],'UNKNOWN')
    def test_confirmed_transition(self):
        a=self.row(None);p=update([a],'2026-11-30',{},True)
        b=self.row('ACE_PROXY');q=update([b],'2026-12-01',p,True)
        self.assertEqual(b['fujiko_inputs']['phase_state']['age_sessions'],0)
        c=self.row('ACE_PROXY');update([c],'2026-12-02',q,True)
        self.assertEqual(c['fujiko_inputs']['phase_state']['age_sessions'],1)
    def test_gap(self):
        a=self.row(None);p=update([a],'2026-11-27',{},True)
        b=self.row('ACE_PROXY');update([b],'2026-12-01',p,True)
        self.assertEqual(b['fujiko_inputs']['freshness'],'UNKNOWN')
if __name__=='__main__': unittest.main()
