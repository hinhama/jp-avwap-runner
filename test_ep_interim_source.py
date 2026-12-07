import unittest,io,csv,zipfile
from ep_interim_source import select,extract
def row(id='a',pub='2026-11-10T09:00:00',kind='160'):
    return dict(docID=id,secCode='13010',periodStart='2026-04-01',periodEnd='2026-09-30',submitDateTime=pub,docTypeCode=kind,withdrawalStatus='0',disclosureStatus='0',csvFlag='1')
class InterimTests(unittest.TestCase):
    def test_cutoff(self):
        rows=[row(),row('b','2026-12-05T09:00:00','170')]
        self.assertEqual(len(select(rows,{'1301'},'2026-12-04T23:59:59')[0]),1)
        self.assertEqual(len(select(rows,{'1301'},'2026-12-06T23:59:59')[0]),0)
    def test_duplicate_original(self):
        self.assertEqual(select([row(),row('b')],{'1301'},'2026-12-04T23:59:59')[0],[])
    def test_contexts(self):
        f=io.StringIO();w=csv.writer(f,delimiter='\t')
        w.writerow(['要素ID','項目名','コンテキストID','連結・個別','ユニットID','値'])
        for ctx,scope in [('CurrentInterimDuration','連結'),('Prior1InterimDuration','連結'),('CurrentInterimDuration','個別'),('CurrentInterimDuration_SegmentMember','連結')]:
            w.writerow(['jppfs_cor:OperatingIncome','営業利益',ctx,scope,'JPY','100'])
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('XBRL_TO_CSV/example.csv',f.getvalue().encode('utf-16'))
        self.assertEqual(len(extract(b.getvalue())),2)

    def test_identical_metadata(self):
        self.assertEqual(len(select([row(),row()],{'1301'},'2026-12-04T23:59:59')[0]),1)
    def test_conflicting_metadata(self):
        x=row();y=dict(x,withdrawalStatus='1')
        z=dict(row('b'),secCode='13020')
        selected,blocked=select([x,y,z],{'1301','1302'},'2026-12-04T23:59:59')
        self.assertEqual([r['docID'] for r in selected],['b'])
        self.assertEqual(blocked,1)
    def test_correction_parent(self):
        c=dict(row('b',kind='170'),parentDocID='a',periodEnd='2026-09-29')
        self.assertEqual(select([row(),c],{'1301'},'2026-12-04T23:59:59')[0],[])
