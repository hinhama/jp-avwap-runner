"""Acquire adjusted AVWAP history for exactly the requested Tokyo session."""
import numpy as np
import pandas as pd

COLS = ["Open", "High", "Low", "Close", "Volume"]


def clean(frame, start, target):
    if frame is None or frame.empty:
        return pd.DataFrame(columns=COLS)
    frame = frame.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    if frame.columns.has_duplicates or not set(COLS).issubset(frame.columns):
        raise ValueError("unexpected OHLCV columns")
    idx = pd.DatetimeIndex(frame.index)
    if idx.tz is not None:
        idx = idx.tz_convert("Asia/Tokyo").tz_localize(None)
    frame.index = idx.normalize()
    frame = frame[COLS].sort_index().loc[pd.Timestamp(start):pd.Timestamp(target)]
    if frame.index.has_duplicates:
        raise ValueError("duplicate session")
    frame = frame.apply(pd.to_numeric, errors="coerce")
    ok = np.isfinite(frame).all(axis=1) & frame.gt(0).all(axis=1)
    ok &= frame["High"].ge(frame[["Open","Low","Close"]].max(axis=1))
    ok &= frame["Low"].le(frame[["Open","High","Close"]].min(axis=1))
    return frame.loc[ok]


def acquire(download, code, start, target):
    target = pd.Timestamp(target)
    kw = dict(interval="1d", auto_adjust=True, actions=False,
              progress=False, threads=False, timeout=25)
    bounded = clean(download(f"{code}.T", start=str(pd.Timestamp(start).date()),
                             end=str((target + pd.Timedelta(days=1)).date()), **kw), start, target)
    dates = {"bounded": str(bounded.index[-1].date()) if not bounded.empty else None}
    if not bounded.empty and bounded.index[-1] == target:
        return bounded, "bounded", dates
    # Fetch a full independently adjusted series, not a raw or hand-spliced bar.
    other = clean(download(f"{code}.T", period="2y", **kw), start, target)
    dates["relative_2y"] = str(other.index[-1].date()) if not other.empty else None
    if other.empty or other.index[-1] != target:
        raise ValueError(f"target session unavailable: {dates}")
    if len(other) < 30:
        raise ValueError(f"short relative history: {dates}")
    if not bounded.empty:
        # Reject lost historical sessions. Adjustment factors can legitimately
        # differ at a corporate action, so do not combine these two series.
        if not bounded.index.isin(other.index).all():
            raise ValueError(f"relative history lost prior sessions: {dates}")
        # The adjusted basis may move, but trading volume is not dividend-adjusted.
        if not np.array_equal(bounded["Volume"].to_numpy(),
                              other.loc[bounded.index, "Volume"].to_numpy()):
            raise ValueError(f"relative volume history disagrees: {dates}")
    return other, "relative_2y", dates


if __name__ == "__main__":
    import argparse
    import json
    import yfinance as yf

    p = argparse.ArgumentParser()
    p.add_argument("--target", required=True)
    p.add_argument("codes", nargs="+")
    a = p.parse_args()
    target = pd.Timestamp(a.target)
    start = target - pd.Timedelta(days=550)
    failures = 0
    for code in a.codes:
        try:
            frame, source, dates = acquire(yf.download, code, start, target)
            print(json.dumps(dict(code=code, status="OK", source=source, dates=dates,
                                  n=len(frame), adjusted_close=float(frame.Close.iloc[-1]))))
        except Exception as ex:
            failures += 1
            print(json.dumps(dict(code=code, status="UNAVAILABLE", error=str(ex))))
    raise SystemExit(bool(failures))
