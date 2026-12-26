"""Strict, same-provider repair of the latest completed Nikkei OHLC session."""
import numpy as np
import pandas as pd

OHLC = ["Open", "High", "Low", "Close"]


def normalize_ohlc(frame, zone="Asia/Tokyo"):
    frame = frame.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    idx = pd.DatetimeIndex(pd.to_datetime(frame.index, errors="raise"))
    if idx.tz is not None:
        idx = idx.tz_convert(zone).tz_localize(None)
    frame.index = idx.normalize()
    if frame.index.has_duplicates or frame.columns.has_duplicates:
        raise ValueError("duplicate observations or columns")
    if not set(OHLC).issubset(frame.columns):
        raise ValueError("missing OHLC schema")
    frame[OHLC] = frame[OHLC].apply(pd.to_numeric, errors="coerce")
    return frame.sort_index()


def valid_ohlc(frame):
    values = frame[OHLC]
    return (
        pd.Series(np.isfinite(values.to_numpy(dtype=float)).all(axis=1), index=frame.index)
        & values.gt(0).all(axis=1)
        & values.High.ge(values[["Open", "Close", "Low"]].max(axis=1))
        & values.Low.le(values[["Open", "Close", "High"]].min(axis=1))
    )


def repair_session(primary, fallback, target, min_overlap=3, tolerance=0.02):
    """Return (frame, reason); only copy a complete, corroborated target row.

    Same unadjusted instrument, exact date, no proxy, no interpolation.
    Prior complete overlapping observations must agree, as must any
    available positive finite values on the incomplete target row.
    """
    target = pd.Timestamp(target).normalize()
    primary = normalize_ohlc(primary)
    if target in primary.index and valid_ohlc(primary).loc[target]:
        return primary, "primary_complete"
    fallback = normalize_ohlc(fallback)
    if target not in fallback.index or not valid_ohlc(fallback).loc[target]:
        return primary, "fallback_target_missing_or_invalid"
    left = primary.loc[valid_ohlc(primary) & (primary.index < target), OHLC]
    right = fallback.loc[valid_ohlc(fallback) & (fallback.index < target), OHLC]
    overlap = left.index.intersection(right.index).sort_values()
    if len(overlap) < min_overlap:
        return primary, "fallback_insufficient_overlap"
    if not np.allclose(left.loc[overlap].to_numpy(), right.loc[overlap].to_numpy(),
                       rtol=0, atol=tolerance):
        return primary, "fallback_overlap_conflict"
    row = fallback.loc[target, OHLC]
    if target in primary.index:
        old = primary.loc[target, OHLC]
        known = old.notna() & np.isfinite(old) & old.gt(0)
        if not np.allclose(old[known].to_numpy(), row[known].to_numpy(),
                           rtol=0, atol=tolerance):
            return primary, "fallback_target_conflict"
    # Copy the entire OHLC row, never combine independently retrieved components.
    primary.loc[target, OHLC] = row
    return primary.sort_index(), "fallback_complete"
