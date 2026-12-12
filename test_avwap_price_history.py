import unittest
from unittest.mock import Mock

import pandas as pd

from avwap_price_history import acquire

target = "2026-12-11"
start = "2026-01-01"


def data(until):
    ix = pd.bdate_range("2026-09-01", until, tz="Asia/Tokyo")
    return pd.DataFrame(dict(Open=100, High=102, Low=99, Close=101,
                             Volume=1000), index=ix)


class AdjustedHistoryTest(unittest.TestCase):
    def test_fresh_bounded_makes_one_call(self):
        dl = Mock(return_value=data(target))
        frame, source, _ = acquire(dl, "7203", start, target)
        self.assertEqual((source, str(frame.index[-1].date())), ("bounded", target))
        dl.assert_called_once()
        self.assertTrue(dl.call_args.kwargs["auto_adjust"])

    def test_stale_bounded_recovers_with_entire_relative_series(self):
        recent = data("2026-12-14")
        recent.loc[:, "Close"] = 100
        dl = Mock(side_effect=[data("2026-12-10"), recent])
        frame, source, dates = acquire(dl, "7203", start, target)
        self.assertEqual(source, "relative_2y")
        self.assertEqual(dates, dict(bounded="2026-12-10", relative_2y=target))
        self.assertEqual(frame.Close.tolist(), [100] * len(frame))
        self.assertEqual(dl.call_args.kwargs["period"], "2y")

    def test_both_stale_are_rejected_without_forward_fill(self):
        dl = Mock(return_value=data("2026-12-10"))
        with self.assertRaisesRegex(ValueError, "target session unavailable"):
            acquire(dl, "7203", start, target)

    def test_zero_volume_never_counts_as_fresh_close(self):
        z = data(target)
        z.iloc[-1, z.columns.get_loc("Volume")] = 0
        dl = Mock(return_value=z)
        with self.assertRaisesRegex(ValueError, "target session unavailable"):
            acquire(dl, "7203", start, target)

    def test_conflicting_relative_history_is_not_published(self):
        bounded, recent = data("2026-12-10"), data(target)
        recent.loc[recent.index[0], "Volume"] = 2000
        with self.assertRaisesRegex(ValueError, "volume history disagrees"):
            acquire(Mock(side_effect=[bounded, recent]), "7203", start, target)
