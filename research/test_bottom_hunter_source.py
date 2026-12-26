import unittest

import numpy as np
import pandas as pd

from bottom_hunter_source import normalize_ohlc, repair_session, valid_ohlc


class SourceTest(unittest.TestCase):
    def setUp(self):
        self.dates = pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22",
                                     "2026-12-23", "2026-12-24"])
        self.clean = pd.DataFrame(
            [[100+i, 103+i, 99+i, 102+i] for i in range(5)],
            index=self.dates, columns=["Open", "High", "Low", "Close"], dtype=float)
        self.target = self.dates[-1]
        self.partial = self.clean.copy()
        self.partial.loc[self.target, ["Open", "Low"]] = np.nan

    def test_primary_complete(self):
        got, reason = repair_session(self.clean, self.partial, self.target)
        self.assertEqual(reason, "primary_complete")
        pd.testing.assert_frame_equal(got, self.clean, check_freq=False)

    def test_repair_partial_and_missing(self):
        for primary in [self.partial, self.clean.iloc[:-1]]:
            got, reason = repair_session(primary, self.clean, self.target)
            self.assertEqual(reason, "fallback_complete")
            pd.testing.assert_frame_equal(got, self.clean, check_freq=False)

    def test_no_wrong_date_or_partial(self):
        for fallback in [self.clean.iloc[:-1], self.partial]:
            got, reason = repair_session(self.partial, fallback, self.target)
            self.assertEqual(reason, "fallback_target_missing_or_invalid")
            self.assertFalse(valid_ohlc(got).loc[self.target])

    def test_conflict_previous_and_target(self):
        for row, expected in [(self.dates[1], "fallback_overlap_conflict"),
                              (self.target, "fallback_target_conflict")]:
            fallback = self.clean.copy()
            fallback.loc[row, "Close"] -= 0.5
            got, reason = repair_session(self.partial, fallback, self.target)
            self.assertEqual(reason, expected)
            self.assertFalse(valid_ohlc(got).loc[self.target])

    def test_too_few_prior_rows(self):
        got, reason = repair_session(self.partial, self.clean.iloc[-2:], self.target)
        self.assertEqual(reason, "fallback_insufficient_overlap")
        self.assertFalse(valid_ohlc(got).loc[self.target])

    def test_timezone_and_invalid_prices(self):
        fallback = self.clean.copy()
        fallback.index = fallback.index.tz_localize("Asia/Tokyo")
        got, reason = repair_session(self.partial, fallback, self.target)
        self.assertEqual(reason, "fallback_complete")
        bad = self.clean.copy()
        bad.loc[self.target, "High"] = 0
        self.assertFalse(valid_ohlc(bad).loc[self.target])
        bad.loc[self.target, "High"] = 98
        self.assertFalse(valid_ohlc(bad).loc[self.target])

    def test_duplicate_dates_rejected(self):
        with self.assertRaises(ValueError):
            normalize_ohlc(pd.concat([self.clean, self.clean.iloc[-1:]]))


if __name__ == "__main__":
    unittest.main()
