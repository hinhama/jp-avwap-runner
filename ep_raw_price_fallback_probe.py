"""Bounded read-only replay of known failed raw price rows; never publish eligibility."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path
import pandas as pd
import yfinance as yf
from ep_market_v8 import valid_price_window,download_raw
from ep_failed_shard_audit import classify

asof="2026-12-29"
def select(root,limit=8):
    codes=[]
    for p in sorted(Path(root).glob("ep-v8-part-*/ep_latest.csv")):
        with p.open(encoding="utf-8-sig",newline="") as f:
            for row in csv.DictReader(f):
                if classify(row.get("error"))=="raw_price":
                    codes.append(row["code"])
                    break
        if len(codes)>=limit:break
    if len(codes)<limit:raise ValueError("insufficient pinned raw-price failure samples")
    return codes

def run(root):
    counts=Counter()
    rows=[]
    day=pd.Timestamp(asof)
    start=str((day-pd.Timedelta(days=90)).date())
    for code in select(root):
        results={}
        t=yf.Ticker(code+".T")
        methods={
            "history_exact": lambda: t.history(start=start,end=str((day+pd.Timedelta(days=1)).date()),auto_adjust=False,timeout=20),
            "download_extended_end": lambda: download_raw(code,start=start,end=str((day+pd.Timedelta(days=2)).date()),auto_adjust=False,timeout=20),
        }
        for name,fn in methods.items():
            try:
                close,turnover=valid_price_window(fn(),asof)
                results[name]={"status":"VALID","close":close,"turnover":turnover}
            except Exception as e:
                results[name]={"status":"UNAVAILABLE","reason":classify(str(e))}
            counts[name+":"+results[name]["status"]]+=1
        a,b=results.values()
        if a["status"]==b["status"]=="VALID":
            counts["both_agree" if abs(a["close"]/b["close"]-1)<1e-8 and abs(a["turnover"]/b["turnover"]-1)<1e-6 else "both_differ"]+=1
        if a["status"]=="UNAVAILABLE" and b["status"]=="VALID":counts["alternate_only"]+=1
        rows.append({"code":code,"methods":results})
    return {"asof":asof,"source_run":"52604739586","quality":"RESEARCH_ONLY",
            "counts":dict(counts),"rows":rows,"publication":False}

if __name__=="__main__":
    report=run(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(report,indent=2,allow_nan=False))
    print(report["counts"])
