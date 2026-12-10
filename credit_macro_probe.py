"""Read-only primary macro source diagnostics; never write a credit grade."""
import argparse
import csv
from datetime import datetime, timedelta
from io import StringIO
import json
import math
from pathlib import Path
from statistics import fmean
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import exchange_calendars as xc
import pandas as pd

US=ZoneInfo("America/New_York")
JP=ZoneInfo("Asia/Tokyo")
BOJ="https://www.stat-search.boj.or.jp/ssi/mtshtml/fm08_d_1_en.html"
FRED="https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd={start}&coed={end}"
TREASURY="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
MAX_BYTES=9_000_000

def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":"jp-avwap-runner macro evidence diagnostic/1.0"}),timeout=12) as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("source_too_large")
    return raw.decode("utf-8-sig")

def positive(value):
    try:
        v=float(value)
        return v if math.isfinite(v) and v>0 else None
    except (TypeError,ValueError):
        return None

def parse_csv(raw,key,treasury=False):
    r=csv.DictReader(StringIO(raw))
    d="Date" if treasury else "observation_date"
    if not r.fieldnames or d not in r.fieldnames or key not in r.fieldnames:
        raise ValueError("unexpected_csv_schema")
    rows={}
    for row in r:
        k=row[d]
        day=(datetime.strptime(k,"%m/%d/%Y") if treasury else datetime.strptime(k,"%Y-%m-%d")).date().isoformat()
        if day in rows:
            raise ValueError("duplicate_observation")
        rows[day]=positive(row[key])
    return rows

def parse_boj(raw):
    # Require the table containing the exact 17:00 series code; the neighboring
    # column is the central rate and must not be substituted.
    matches=[]
    for table in pd.read_html(StringIO(raw)):
        ix=[i for i in range(len(table.columns)) if table.iloc[:,i].astype(str).str.contains("FXERD04",regex=False).any()]
        if len(ix)!=1 or ix[0]==0:
            continue
        out={}
        for row in table.itertuples(index=False,name=None):
            day=str(row[0]).replace("/","-")
            if len(day)!=10 or not day[:4].isdigit():
                continue
            try:
                day=datetime.strptime(day,"%Y-%m-%d").date().isoformat()
            except ValueError:
                continue
            if day in out:
                raise ValueError("duplicate_boj_observation")
            out[day]=positive(row[ix[0]])
        if out:
            matches.append(out)
    if len(matches)!=1:
        raise ValueError("boj_17h_series_unconfirmed")
    return matches[0]

def sessions(calendar,day,count):
    c=xc.get_calendar(calendar)
    last=c.date_to_session(day.isoformat(),direction="previous")
    return [str(x.date()) for x in c.sessions[c.sessions.get_loc(last)-count+1:c.sessions.get_loc(last)+1]]

def audit(rows,days,kind):
    d=days[-1]
    observations=[k for k,v in rows.items() if v is not None and k<=d]
    last=max(observations,default=None)
    missing=[k for k in days if rows.get(k) is None]
    out=dict(expected_observation_date=d,last_observation_date=last,last_published_value=rows.get(last),
             missing_sessions=len(missing),missing_recent=missing[-6:],
             status="EXACT_WINDOW_AVAILABLE" if not missing else "EXPECTED_WINDOW_UNAVAILABLE")
    if not missing:
        x=[rows[k] for k in days]
        if kind=="sp500":
            out.update(sma200=fmean(x),window_start=days[0],observations=len(x),close=x[-1])
        if kind=="boj_usdjpy":
            out.update(return_5_sessions=x[-1]/x[0]-1,comparison_date=days[0],comparison_value=x[0],
                       quote_basis="BOJ Tokyo market USD/JPY 17:00 JST mid")
    return out

def collect(now):
    local=now.astimezone(JP)
    eastern=now.astimezone(US)
    # Avoid today's potentially incomplete close before 16:30 local time.
    cut_us=eastern.date()-timedelta(days=int((eastern.hour,eastern.minute)<(16,30)))
    cut_jp=local.date()-timedelta(days=int((local.hour,local.minute)<(17,0)))
    sp=sessions("XNYS",cut_us,200)
    jp=sessions("XTKS",cut_jp,6)
    urls={
        "us10y_treasury":(TREASURY.format(year=cut_us.year),sp[-1:],"us10y_treasury"),
        "us10y_fred":(FRED.format(code="DGS10",start=sp[-20],end=sp[-1]),sp[-1:],"DGS10"),
        "sp500":(FRED.format(code="SP500",start=sp[0],end=sp[-1]),sp,"SP500"),
        "brent_spot_only":(FRED.format(code="DCOILBRENTEU",start=sp[-20],end=sp[-1]),sp[-1:],"DCOILBRENTEU"),
        "boj_usdjpy":(BOJ,jp,"BOJ"),
    }
    report={}
    from concurrent.futures import ThreadPoolExecutor
    def worker(item):
        name,(url,dates,key)=item
        try:
            body=fetch(url)
            rows=(parse_boj(body) if key=="BOJ" else parse_csv(body,"10 Yr",True) if name=="us10y_treasury" else parse_csv(body,key))
            result=audit(rows,dates,name)
        except Exception as ex:
            result=dict(status="SOURCE_UNAVAILABLE",reason=type(ex).__name__+":"+str(ex)[:140],
                        expected_observation_date=dates[-1])
        return name,dict(source=url,**result)
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        report=dict(pool.map(worker,urls.items()))
    return dict(kind="CREDIT_INPUT_PROBE_ONLY",observed_at=local.isoformat(),sources=report,
                limitations=["Brent is EIA spot, not any futures contract. Do not substitute instruments.",
                             "Missing dates are not forward-filled. US stock and bond calendars may differ.",
                             "No scoring, hysteresis, formal gate, receipt publication, or order action."])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    report=collect(datetime.now(JP))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for k,v in report["sources"].items():
        print("Macro probe",k,json.dumps(v,allow_nan=False))

if __name__=="__main__":
    main()
