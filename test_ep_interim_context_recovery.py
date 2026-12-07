import unittest,io,csv,zipfile
from ep_interim_context_recovery import recover
def zipped(path,data):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr(path,data)
    return b.getvalue()
class RecoveryTests(unittest.TestCase):
    def test_periods(self):
        x='''<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"><xbrli:context id="InterimDuration"><xbrli:entity><xbrli:identifier scheme="test">A</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2026-04-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context><xbrli:context id="Previous"><xbrli:period><xbrli:startDate>2025-04-01</xbrli:startDate><xbrli:endDate>2025-09-30</xbrli:endDate></xbrli:period></xbrli:context><xbrli:context id="Wrong"><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate><xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context></xbrli:xbrl>'''
        f=io.StringIO();w=csv.writer(f,delimiter='\t')
        w.writerow(['要素ID','項目名','コンテキストID','連結・個別','ユニットID','値'])
        for cid,scope in [('InterimDuration','連結'),('Previous','連結'),('Wrong','連結'),('InterimDuration','個別')]:
            w.writerow(['jppfs_cor:OperatingIncome','営業利益',cid,scope,'JPY','100'])
        rows,audit,reject,n=recover(zipped('XBRL_TO_CSV/a.csv',f.getvalue().encode('utf-16')),zipped('XBRL/PublicDoc/a.xbrl',x),dict(periodStart='2026-04-01',periodEnd='2026-09-30'))
        self.assertEqual([r['context'] for r in rows],['CurrentInterimDuration','Prior1InterimDuration'])
        self.assertTrue(all(r['period_verified'] for r in rows))
        self.assertEqual(reject['not_exact_primary_period'],1)
        self.assertEqual(n,3)
