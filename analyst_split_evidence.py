"""Vendor corporate action evidence, research only until independently verified."""
import math
import pandas as pd
def collect_split_evidence(ticker,asof):
    out=dict(corporate_actions_checked=False,split_basis_verified=False,split_evidence_quality='UNAVAILABLE')
    try:
        end=pd.Timestamp(asof)+pd.Timedelta(days=1)
        start=end-pd.Timedelta(days=120)
        h=ticker.history(start=str(start.date()),end=str(end.date()),auto_adjust=False,actions=True,timeout=20)
        if h.empty or 'Stock Splits' not in h: return out
        h.index=pd.to_datetime(h.index).tz_localize(None).normalize()
        if h.index.has_duplicates or h.index[-1]!=pd.Timestamp(asof) or h.index[0]>start+pd.Timedelta(days=7): return out
        splits=[]
        for day,value in h['Stock Splits'].items():
            v=float(value)
            if not math.isfinite(v) or v<0: return out
            if v: splits.append(dict(date=str(day.date()),ratio=v))
        out.update(corporate_actions_checked=True,split_evidence_quality='VENDOR_RESEARCH_ONLY',split_events=splits,split_window_start=str(h.index[0].date()),split_window_end=asof)
    except Exception: pass
    return out
