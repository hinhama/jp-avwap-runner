import unittest
from io import BytesIO
from unittest.mock import patch
import exchange_calendars as xc
import pandas as pd
from nikkei_history import acquire, fred_close
class Fake:
    def __init__(self,frames): self.frames=iter(frames)
    def history(self,**kwargs): return next(self.frames)
class NikkeiTests(unittest.TestCase):
    def test_fallback(self):
        h=pd.DataFrame({'Close':range(100,350)},index=pd.bdate_range(end='2026-12-02',periods=250))
        stale=h.iloc[:-1]
        result,source=acquire(Fake([stale,h]),'2026-12-02')
        self.assertEqual(source,'explicit_range')
        self.assertEqual(len(result),250)
        with patch('nikkei_history.fred_close',side_effect=ValueError('not available')):
            with self.assertRaises(ValueError): acquire(Fake([stale,stale]),'2026-12-02')

    def test_prefer_ohlc(self):
        h=pd.DataFrame({'Close':range(100,350)},index=pd.bdate_range(end='2026-12-02',periods=250))
        full=h.assign(Open=h.Close,High=h.Close+1,Low=h.Close-1)
        result,source=acquire(Fake([h,full]),'2026-12-02')
        self.assertEqual(source,'explicit_range')
        self.assertIn('High',result)
        result,source=acquire(Fake([h,h]),'2026-12-02')
        self.assertEqual(source,'period_2y')
        self.assertNotIn('High',result)

    def fred_payload(self,drop=None,duplicate=False):
        days=list(xc.get_calendar('XTKS').sessions_in_range('2025-12-01','2026-12-16'))
        if drop is not None:
            days.pop(drop)
        if duplicate:
            days.append(days[-1])
        payload='observation_date,NIKKEI225\n'+''.join(f'{day.date()},{30000+i}\n' for i,day in enumerate(days))
        return BytesIO(payload.encode())

    def test_fred_close_only_when_primary_inputs_missing(self):
        with patch('nikkei_history.urlopen',return_value=self.fred_payload()) as fetch:
            result,source=acquire(Fake([pd.DataFrame(),pd.DataFrame()]),'2026-12-16')
        self.assertEqual(source,'FRED_NIKKEI225_CLOSE_ONLY')
        self.assertEqual(result.index[-1],pd.Timestamp('2026-12-16'))
        self.assertEqual(list(result),['Close'])
        self.assertIn('id=NIKKEI225',fetch.call_args.args[0])

    def test_fred_rejects_stale_missing_and_duplicate_sessions(self):
        for opts in ({'drop':-1},{'drop':-20},{'duplicate':True}):
            with self.subTest(opts=opts),patch('nikkei_history.urlopen',return_value=self.fred_payload(**opts)):
                with self.assertRaises(ValueError): fred_close('2026-12-16')
