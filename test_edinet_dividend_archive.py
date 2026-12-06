import unittest
from edinet_dividend_archive import merge,rebuild_months
class ArchiveTests(unittest.TestCase):
    def test_merge(self):
        a=dict(doc_id='D1',period_end='2026-03-31',submitted_jst='2026-06-15T09:00:00')
        b=dict(doc_id='D2',period_end='2026-06-30',submitted_jst='2026-09-15T09:00:00')
        meta,data=merge([({}, {'1301':[a]}),({}, {'1301':[a,b]})])
        self.assertEqual(meta['indexed'],2)
        self.assertEqual(meta['filing_months'],['2026-06','2026-09'])
        self.assertIsNone(meta['official_pass_count'])
    def test_conflict(self):
        a=dict(doc_id='D1',period_end='2026-03-31',submitted_jst='2026-06-15T09:00:00')
        meta,data=merge([({}, {'1301':[a]}),({}, {'1301':[dict(a,sha256='changed')]})])
        self.assertEqual(meta['indexed'],0)
        self.assertEqual(meta['conflicting_document_ids'],['D1'])
        self.assertEqual(merge([(meta,data),({}, {'1301':[a]})])[0]['indexed'],0)

    def test_additive_schema(self):
        a=dict(doc_id='D1',sha256='same',period_end='2026-03-31',submitted_jst='2026-06-15T09:00:00')
        b=dict(a,reported_dps_history=[100,110])
        meta,data=merge([({}, {'1301':[a]}),({}, {'1301':[b]})])
        self.assertEqual(meta['indexed'],1)
        self.assertEqual(data['1301'][0]['reported_dps_history'],[100,110])

    def test_full_month_reextraction(self):
        a=dict(doc_id='D1',sha256='old',period_end='2026-03-31',submitted_jst='2026-06-15T09:00:00')
        b=dict(a,sha256='new',reported_dps_history=[100])
        m=dict(source_coverage='FULL_ELIGIBLE_ATTEMPT',attempted=1,indexed=1,rejected=0)
        selected,rev=rebuild_months([('old',m,{'1301':[a]}),('new',m,{'1301':[b]})])
        self.assertEqual(selected['2026-06'][2]['1301'][0]['sha256'],'new')
        self.assertEqual(len(rev),1)
    def test_full_month_lost_id(self):
        a=dict(doc_id='D1',submitted_jst='2026-06-15T09:00:00')
        m=dict(source_coverage='FULL_ELIGIBLE_ATTEMPT',attempted=1,indexed=1,rejected=0)
        with self.assertRaises(ValueError):
            rebuild_months([('old',m,{'1301':[a]}),('new',m,{'1301':[dict(a,doc_id='D2')]})])
