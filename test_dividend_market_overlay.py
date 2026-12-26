import unittest,json,tempfile
from pathlib import Path
from dividend_market_overlay import load,assess

class OverlayTests(unittest.TestCase):
    def test_timing(self):
        row={'status':'ok','avwap':{'grade_diagnostics':{'research_grade':'A+','retest_long':True,'e_verified':True}}}
        for grade,expected in [('C','DEFER_NEW_BUY_WEAK_MARKET'),('A','PRIORITY_RESEARCH_ONLY')]:
            r=assess(row,{'hysteresis':{'asof':'2026-12-04','research_grade':grade}},'2026-12-04')
            self.assertEqual(r['timing_research'],expected)
            self.assertIsNone(r['allocation_multiplier'])
            self.assertIsNone(r['official_trade_permission'])
        self.assertEqual(assess(row,{},'2026-12-04')['timing_research'],'HOLD_MISSING_REGIME')
        self.assertEqual(assess({}, {'hysteresis':{'asof':'2026-12-04','research_grade':'A'}}, '2026-12-04')['timing_research'],'HOLD_MISSING_AVWAP')
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'index.json').write_text(json.dumps(dict(asof='2026-12-04',coverage='FULL_ATTEMPT',universe=1,attempted=1,usable=1)))
            (p/'all.json').write_text(json.dumps([dict(code='1301',status='ok')]))
            self.assertIn('1301',load(p,'2026-12-04',1)[1])
            with self.assertRaises(ValueError):load(p,'2026-12-07',1)

class PublishedOverlayTests(unittest.TestCase):
    def fixture(self, root):
        base=Path(root); published=base/'published'; full=base/'artifact'
        published.mkdir(); full.mkdir()
        day='2026-12-23'
        idx=dict(asof=day,coverage='FULL_ATTEMPT',universe=1,attempted=1,usable=1,
                 market=dict(hysteresis=dict(asof=day,research_grade='B')))
        row=dict(code='1301',status='ok',avwap=dict(grade_diagnostics=dict(research_grade='A',
                 retest_long=True,e_verified=True)))
        for p in (published,full): (p/'index.json').write_text(json.dumps(idx))
        (full/'all.json').write_text(json.dumps([row]))
        receipt=dict(run_id='51513252517',collector='success',publish='success',summary=idx)
        (published/'published_run.json').write_text(json.dumps(receipt))
        return published,full,day,idx,row,receipt
    def test_exact_receipt_beats_pilot(self):
        from dividend_market_overlay import load_published
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            (p/'latest_run.json').write_text(json.dumps(dict(run_id='999',collector='success',publish='skipped')))
            run,market,rows=load_published(p,f,day,{'1301'})
            self.assertEqual(run,'51513252517')
            self.assertEqual(assess(rows['1301'],market,day)['timing_research'],'PRIORITY_RESEARCH_ONLY')
    def test_legacy_matching_receipt(self):
        from dividend_market_overlay import published_run
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            (p/'published_run.json').rename(p/'latest_run.json')
            self.assertEqual(published_run(p,day)[0],'51513252517')
            receipt['publish']='failure';(p/'latest_run.json').write_text(json.dumps(receipt))
            with self.assertRaises(ValueError): published_run(p,day)
    def test_reject_stale_mismatched_and_wrong_universe(self):
        from dividend_market_overlay import load_published
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            with self.assertRaises(ValueError):load_published(p,f,'2026-12-24',{'1301'})
            with self.assertRaises(ValueError):load_published(p,f,day,{'7203'})
            idx['usable']=0;(f/'index.json').write_text(json.dumps(idx))
            with self.assertRaises(ValueError):load_published(p,f,day,{'1301'})
    def test_reject_market_hysteresis_stale(self):
        from dividend_market_overlay import load_published
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            idx['market']['hysteresis']['asof']='2026-12-22'
            for dest in (p,f):(dest/'index.json').write_text(json.dumps(idx))
            receipt['summary']=idx;(p/'published_run.json').write_text(json.dumps(receipt))
            with self.assertRaises(ValueError):load_published(p,f,day,{'1301'})

    def test_legacy_survives_pilot_execution_receipt(self):
        from dividend_market_overlay import preserve_legacy_publication,published_run
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            (p/'published_run.json').rename(p/'latest_run.json')
            self.assertTrue(preserve_legacy_publication(p))
            (p/'latest_run.json').write_text(json.dumps(dict(run_id='999',collector='success',publish='skipped')))
            self.assertFalse(preserve_legacy_publication(p))
            self.assertEqual(published_run(p,day)[0],receipt['run_id'])
    def test_preserve_never_promotes_pilot_or_mismatched_receipt(self):
        from dividend_market_overlay import preserve_legacy_publication
        with tempfile.TemporaryDirectory() as d:
            p,f,day,idx,row,receipt=self.fixture(d)
            (p/'published_run.json').unlink()
            for bad in (dict(receipt,publish='skipped'),dict(receipt,summary=dict(idx,usable=0))):
                (p/'latest_run.json').write_text(json.dumps(bad))
                self.assertFalse(preserve_legacy_publication(p))
                self.assertFalse((p/'published_run.json').exists())
