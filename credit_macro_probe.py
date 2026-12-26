"""Read-only primary macro source diagnostics; never write a credit grade."""
import argparse
import csv
from datetime import date, datetime, timedelta
from io import StringIO
import json
import math
import os
import re
import subprocess
import unicodedata
import time
from pathlib import Path
from statistics import fmean
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlparse, urlencode
from zoneinfo import ZoneInfo

import exchange_calendars as xc
import pandas as pd
from lxml import html

US=ZoneInfo("America/New_York")
JP=ZoneInfo("Asia/Tokyo")
LONDON=ZoneInfo("Europe/London")
BOJ="https://www.stat-search.boj.or.jp/ssi/mtshtml/fm08_d_1_en.html"
BOJ_PDF="https://www.boj.or.jp/en/statistics/market/forex/fxdaily/fxlist/fx{day}.pdf"
FRED="https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd={start}&coed={end}"
FRED_SP500_TABLE="https://fred.stlouisfed.org/data/SP500"
FRED_API="https://api.stlouisfed.org/fred/series"
TREASURY="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
ICE_BRENT_SPEC="https://www.ice.com/products/219"
ICE_BRENT_CALENDAR="https://www.ice.com/publicdocs/Trading_Schedule.pdf"
ICE_BRENT_EXPIRIES="https://www.ice.com/products/219/brent-crude-futures/expiry"
BRENT_REVIEW="DTN_REUTERS_DATED_SETTLEMENT_USER_APPROVED"
# ICE Futures Europe Oil, Utilities & Agricultural trading schedule (December
# 2026 edition), 2026/27 tables and product exceptions. Only complete exchange
# closures are excluded, not US equity/bond or UK bank holidays when Brent trades.
# Explicit bounded coverage; no extrapolation beyond the reviewed schedules.
ICE_BRENT_CALENDAR_START=date(2026,1,1)
ICE_BRENT_CALENDAR_END=date(2027,12,31)
ICE_BRENT_CLOSED=frozenset(date.fromisoformat(d) for d in (
    "2026-01-01","2026-04-03","2026-12-25","2027-01-01","2027-03-26"))
MAX_BYTES=9_000_000
CBOE_SPX="https://www.cboe.com/data/quotes/SPX/metrics"
SPDJI="https://www.spglobal.com/spdji/en//index-family/equity/us-equity/"

def fetch_bytes(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":"jp-avwap-runner macro evidence diagnostic/1.0"}),timeout=25 if 'fred.stlouisfed.org' in url else 12) as f:
                raw=f.read(MAX_BYTES+1)
            break
        except (URLError, TimeoutError) as ex:
            if attempt>=2 or (isinstance(ex,HTTPError) and ex.code not in (408,429,500,502,503,504)):
                raise
            time.sleep(1+attempt)
    if len(raw)>MAX_BYTES:
        raise ValueError("source_too_large")
    return raw

def fetch(url):
    return fetch_bytes(url).decode("utf-8-sig")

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

def parse_fred_sp500_table(raw):
    doc=html.fromstring(raw)
    meta={}
    for tr in doc.xpath("//tr[th and td]"):
        label=tr.xpath("normalize-space(th[1])")
        value=tr.xpath("normalize-space(td[1])")
        if label in {"Series ID","Source","Frequency"}:
            if label in meta and meta[label]!=value:
                raise ValueError("conflicting_fred_metadata")
            meta[label]=value
    if meta!={"Series ID":"SP500","Source":"S&P Dow Jones Indices LLC","Frequency":"Daily, Close"}:
        raise ValueError("fred_close_table_identity_unconfirmed")
    panels=doc.xpath("//*[@id='extra-rows']")
    if len(panels)!=1:
        raise ValueError("fred_close_table_rows_unconfirmed")
    rows={}
    # Accept whitespace-separated records as well as one record per line.
    # Reject unexpected residual text instead of silently dropping it.
    raw_rows=panels[0].text_content()
    pattern=r"#(\d{4}-\d\d-\d\d)\|\s*(\d+(?:\.\d+)?|\.)(?=\s|#|$)"
    if re.sub(pattern,"",raw_rows).strip():
        raise ValueError("fred_close_table_row_invalid")
    for m in re.finditer(pattern,raw_rows):
        d,v=m.groups()
        datetime.strptime(d,"%Y-%m-%d")
        if d in rows:
            raise ValueError("duplicate_fred_close_table_session")
        rows[d]=positive(v)
    if not rows:
        raise ValueError("empty_fred_close_table")
    return rows

class FredTransportUnavailable(ValueError):
    """Both official endpoints failed without yielding any valid observations."""
    def __init__(self,errors):
        self.errors=errors
        super().__init__("fred_csv_and_table_unavailable: "+str(errors))

def retrieve_fred_sp500(csv_url,dates):
    """Use the exact same S&P series through a second official FRED endpoint."""
    errors={}
    try:
        rows=parse_csv(fetch(csv_url),"SP500")
    except (OSError,ValueError) as ex:
        rows={}
        errors["csv"]=type(ex).__name__+":"+str(ex)[:110]
    if all(rows.get(d) is not None for d in dates):
        return rows,{"history_endpoint":"FRED_CSV","history_source":csv_url}
    try:
        table=parse_fred_sp500_table(fetch(FRED_SP500_TABLE))
    except (OSError,ValueError) as ex:
        errors["table"]=type(ex).__name__+":"+str(ex)[:110]
        if rows:
            return rows,{"history_endpoint":"FRED_CSV","history_source":csv_url,"endpoint_errors":errors}
        # A malformed response or source-identity conflict is not a network
        # outage. Do not let reviewed snapshots hide those failures.
        if len(errors)==2 and not any(v.startswith("ValueError:") for v in errors.values()):
            raise FredTransportUnavailable(errors) from ex
        raise ValueError("fred_csv_and_table_unavailable: "+str(errors)) from ex
    if any(rows.get(d) is not None and table.get(d) is not None and
           not math.isclose(rows[d],table[d],rel_tol=0,abs_tol=.005) for d in dates):
        raise ValueError("fred_csv_table_disagreement")
    final=rows.copy()
    additions=[d for d in dates if final.get(d) is None and table.get(d) is not None]
    for d in additions:
        final[d]=table[d]
    return final,{"history_endpoint":"FRED_CSV_AND_TABLE" if rows and additions else "FRED_CSV" if rows else "FRED_TABLE",
                  "history_source":FRED_SP500_TABLE if not rows or additions else csv_url,
                  "fred_table_sessions_added":len(additions),"endpoint_errors":errors}

def apply_reviewed_fred_history(rows,days,evidence,now,endpoint_errors=None):
    """Reconcile a reviewed FRED 199-session snapshot for exactly today's target.

    The manually reviewed official-source archive is an auditable transport
    fallback, not a new source or a previous day's result. The 200th close must
    still come from the exact official provider card (or a live FRED print).
    """
    hist=(evidence or {}).get("fred_history") or {}
    if "observations" not in hist:
        return rows,{"status":"NO_REVIEWED_FRED_SNAPSHOT"}
    if (len(days)!=200 or days!=sorted(set(days)) or
            evidence.get("session")!=days[-1] or
            evidence.get("source")!=SPDJI or
            evidence.get("instrument")!="S&P 500 USD Price Return" or
            evidence.get("review")!="INDEX_PROVIDER_PAGE_RECONCILED" or
            hist.get("source")!=FRED_SP500_TABLE or
            hist.get("review")!="FRED_TABLE_199_XNYS_SESSION_MATCH_REVIEWED"):
        raise ValueError("fred_snapshot_identity_or_session_unconfirmed")
    try:
        recorded=datetime.fromisoformat(hist["recorded_at"].replace("Z","+00:00"))
        source_stamp=datetime.fromisoformat(evidence["source_timestamp"])
    except (KeyError,TypeError,ValueError,AttributeError) as ex:
        raise ValueError("fred_snapshot_timestamp_unconfirmed") from ex
    if (recorded.tzinfo is None or source_stamp.tzinfo is None or
            recorded>now or recorded<source_stamp or
            not re.fullmatch(r"[0-9a-f]{40}",str(hist.get("recorded_in_commit","")))):
        raise ValueError("fred_snapshot_timestamp_unconfirmed")
    obs=hist["observations"]
    if (not isinstance(obs,list) or len(obs)!=199 or hist.get("observation_count")!=199 or
            any(not isinstance(x,list) or len(x)!=2 for x in obs) or
            [x[0] for x in obs]!=days[:-1] or
            hist.get("first_date")!=days[0] or hist.get("last_date")!=days[-2]):
        raise ValueError("fred_snapshot_calendar_mismatch")
    saved={}
    for day,v in obs:
        if type(v) not in (int,float) or positive(v) is None:
            raise ValueError("fred_snapshot_invalid_close")
        saved[day]=float(v)
    if any(rows.get(d) is not None and
           not math.isclose(rows[d],v,rel_tol=0,abs_tol=.005) for d,v in saved.items()):
        raise ValueError("fred_live_snapshot_disagreement")
    # A published close on a date that is not in the expected exchange calendar
    # is a provenance conflict inside the reviewed window, never silently ignored.
    if any(days[0]<=d<=days[-1] and d not in days and v is not None for d,v in rows.items()):
        raise ValueError("fred_live_calendar_disagreement")
    additions=[d for d in days[:-1] if rows.get(d) is None]
    if additions and any(str(v).startswith("ValueError:") for v in (endpoint_errors or {}).values()):
        raise ValueError("fred_snapshot_cannot_mask_source_integrity_error")
    result=rows|{d:saved[d] for d in additions}
    return result,{"status":"REVIEWED_FRED_SNAPSHOT_USED" if additions else "REVIEWED_FRED_SNAPSHOT_MATCHES_LIVE",
                   "source":FRED_SP500_TABLE,"session":days[-1],"recorded_at":hist["recorded_at"],
                   "recorded_in_commit":hist["recorded_in_commit"],"observations_verified":199,
                   "sessions_added":len(additions),"live_overlap":199-len(additions),
                   "scope":"DIAGNOSTIC_ONLY_NOT_FORMAL_GATE"}

def fred_api_sp500(days,key):
    """Optional official API, enabled only with a registered key. Never log the key."""
    if not re.fullmatch(r"[a-z0-9]{32}",key):
        raise ValueError("fred_api_key_format_invalid")
    params={"series_id":"SP500","api_key":key,"file_type":"json"}
    def read(endpoint,extra=None):
        try:
            raw=fetch(endpoint+"?"+urlencode(params|(extra or {})))
        except OSError as ex:
            # Exception details may include the query string and credential.
            raise OSError("fred_api_transport_"+type(ex).__name__) from None
        except ValueError:
            raise ValueError("fred_api_response_invalid") from None
        try:
            return json.loads(raw)
        except (TypeError,ValueError):
            raise ValueError("fred_api_response_invalid") from None
    meta=read(FRED_API)
    matches=meta.get("seriess") if isinstance(meta,dict) else None
    expected={"id":"SP500","title":"S&P 500","frequency":"Daily, Close","units":"Index",
              "seasonal_adjustment":"Not Seasonally Adjusted"}
    if (not isinstance(matches,list) or len(matches)!=1 or not isinstance(matches[0],dict) or
            any(matches[0].get(k)!=v for k,v in expected.items())):
        raise ValueError("fred_api_series_identity_unconfirmed")
    data=read(FRED_API+"/observations",{"observation_start":days[0],"observation_end":days[-1],
                                       "units":"lin","limit":1000,"sort_order":"asc"})
    obs=data.get("observations") if isinstance(data,dict) else None
    if (not isinstance(obs,list) or data.get("count")!=len(obs) or data.get("offset")!=0 or
            data.get("units")!="lin"):
        raise ValueError("fred_api_observations_unconfirmed")
    rows={}
    for item in obs:
        if not isinstance(item,dict):
            raise ValueError("fred_api_row_invalid")
        d=item.get("date")
        if (not isinstance(d,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",d) or
                not days[0]<=d<=days[-1] or d in rows):
            raise ValueError("fred_api_date_invalid_or_duplicate")
        try:
            date.fromisoformat(d)
        except ValueError:
            raise ValueError("fred_api_date_invalid_or_duplicate") from None
        v=positive(item.get("value"))
        if item.get("value")!="." and v is None:
            raise ValueError("fred_api_close_invalid")
        if d not in days and v is not None:
            raise ValueError("fred_api_calendar_disagreement")
        rows[d]=v
    return rows


def add_fred_api_fallback(rows,days,proof,key):
    if not key or all(rows.get(d) is not None for d in days):
        return rows,proof
    errors=proof.get("endpoint_errors",{})
    if any(str(v).startswith("ValueError:") for v in errors.values()):
        raise ValueError("fred_api_cannot_mask_source_integrity_error")
    try:
        api=fred_api_sp500(days,key)
    except OSError:
        return rows,proof|{"fred_api_status":"TRANSPORT_UNAVAILABLE"}
    if any(rows.get(d) is not None and api.get(d) is not None and
           not math.isclose(rows[d],api[d],rel_tol=0,abs_tol=.005) for d in days):
        raise ValueError("fred_api_live_disagreement")
    additions={d:api[d] for d in days if rows.get(d) is None and api.get(d) is not None}
    if additions:
        overlap=sum(rows.get(d) is not None and api.get(d) is not None for d in days)
        proof=proof|{"history_endpoint":"FRED_API_WITH_LIVE_DATA" if any(rows.get(d) is not None for d in days) else "FRED_API",
                     "history_source":FRED_API+"/observations","fred_api_sessions_added":len(additions),
                     "fred_api_live_overlap":overlap}
    return rows|additions,proof|{"fred_api_status":"OBSERVATIONS_RECONCILED"}


def retrieve_sp500_window(url,days,evidence,now):
    """Prefer live FRED sources and accept a reviewed archive only on exact dates."""
    try:
        rows,proof=retrieve_fred_sp500(url,days)
    except FredTransportUnavailable as ex:
        rows={}
        proof={"history_endpoint":"FRED_TRANSPORT_UNAVAILABLE","endpoint_errors":ex.errors}
    rows,proof=add_fred_api_fallback(rows,days,proof,os.getenv("FRED_API_KEY",""))
    rows,snapshot=apply_reviewed_fred_history(rows,days,evidence,now,proof.get("endpoint_errors"))
    if snapshot.get("sessions_added",0):
        proof["history_endpoint"]="FRED_REVIEWED_SNAPSHOT_WITH_LIVE_OVERLAP" if snapshot["live_overlap"] else "FRED_REVIEWED_SNAPSHOT"
        proof["history_source"]=FRED_SP500_TABLE
    if not rows and proof.get("history_endpoint")=="FRED_TRANSPORT_UNAVAILABLE":
        raise FredTransportUnavailable(proof["endpoint_errors"])
    rows,latest=add_confirmed_sp_close(rows,days,evidence,now)
    return rows,proof|{"reviewed_fred_snapshot":snapshot,"latest_close_provenance":latest}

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

def parse_boj_pdf(text,day):
    d=datetime.strptime(day,"%Y-%m-%d")
    text=unicodedata.normalize("NFKC",text)
    marker=rf"{d.strftime('%B')}\s+0?{d.day}\s*,\s*{d.year}\b"
    if (not re.search(marker,text,re.I) or not re.search(r"Bank\s+of\s+Japan",text,re.I)
            or not re.search(r"US\s+dollar\s*/\s*yen",text,re.I)):
        raise ValueError("boj_pdf_identity_unconfirmed")
    rows=re.findall(r"(?im)(?:\bAt[ \t]+17[ \t]*:[ \t]*00[ \t]*JST|^[ \t]*17[ \t]*:[ \t]*00[ \t]*時点)[ \t]+([0-9]+\.[0-9]{2})[ \t]*[-–−‐][ \t]*([0-9]{2})(?=[ \t]|$)",text)
    if len(rows)!=1:
        raise ValueError("boj_pdf_quote_unconfirmed")
    left,right=rows[0]
    bid=float(left)
    ask=float(left.split(".")[0]+"."+right)
    if ask<bid:
        ask+=1
    if not 0<=ask-bid<=.20:
        raise ValueError("boj_pdf_spread_invalid")
    return round((bid+ask)/2,3)

def boj_daily(day):
    url=BOJ_PDF.format(day=day[2:].replace("-",""))
    pdf=fetch_bytes(url)
    if not pdf.startswith(b"%PDF"):
        raise ValueError("boj_daily_not_pdf")
    proc=subprocess.run(["pdftotext","-layout","-","-"],input=pdf,capture_output=True,timeout=10,check=True)
    return parse_boj_pdf(proc.stdout.decode("utf-8"),day),url

def sessions(calendar,day,count):
    c=xc.get_calendar(calendar)
    last=c.date_to_session(day.isoformat(),direction="previous")
    return [str(x.date()) for x in c.sessions[c.sessions.get_loc(last)-count+1:c.sessions.get_loc(last)+1]]

def xnys_post_close(session,delay_minutes=30):
    """Actual NYSE session close, including exchange-calendar early closes."""
    cal=xc.get_calendar("XNYS")
    close=cal.session_close(pd.Timestamp(session))
    return close.to_pydatetime()+timedelta(minutes=delay_minutes)


def completed_xnys_date(now):
    """Use the latest session whose close plus 30 minutes has elapsed."""
    day=now.astimezone(US).date()
    cal=xc.get_calendar("XNYS")
    last=cal.date_to_session(day.isoformat(),direction="previous")
    if now>=xnys_post_close(str(last.date())):
        return last.date()
    return cal.previous_session(last).date()


def treasury_sessions(day):
    """Independent US fixed-income calendar; never infer sessions from available rows."""
    import pandas_market_calendars as pmc
    cal=pmc.get_calendar("SIFMAUS")
    valid=cal.valid_days(start_date=day-timedelta(days=45),end_date=day)
    days=[str(x.date()) for x in valid][-6:]
    if len(days)!=6:
        raise ValueError("treasury_calendar_window_unavailable")
    return days

def treasury_window(rows,days):
    """Require six actual published Treasury observations on expected sessions."""
    if len(days)!=6 or days!=sorted(set(days)):
        raise ValueError("invalid_treasury_calendar_window")
    out=audit(rows,days,"us10y_treasury")
    observed=sorted(k for k,v in rows.items() if days[0]<=k<=days[-1] and v is not None)
    candidate=dict(calendar="SIFMAUS",calendar_reference="https://www.sifma.org/resources/guidelines/holiday-schedule",
                   expected_dates=days,observed_dates=observed)
    if observed==days:
        candidate.update(dates=days,values=[rows[k] for k in days],
                         change_5_bp=round((rows[days[-1]]-rows[days[0]])*100,8),
                         status="SIFMA_CALENDAR_MATCH")
    else:
        candidate.update(status="TREASURY_CALENDAR_OR_OBSERVATION_MISMATCH")
        out["status"]="EXPECTED_WINDOW_UNAVAILABLE"
    out["v1_observation_candidate"]=candidate
    return out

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
            if len(x)==200:
                out.update(v1_sessions=days,v1_closes=x,sma50=fmean(x[-50:]),high60=max(x[-60:]),
                           below_sma50_three=all(x[-k]<fmean(x[-(49+k):len(x)-k+1]) for k in (1,2,3)))
        if kind=="boj_usdjpy" and len(x)>=6:
            out.update(return_5_sessions=x[-1]/x[-6]-1,comparison_date=days[-6],comparison_value=x[-6],
                       quote_basis="BOJ Tokyo market USD/JPY 17:00 JST mid")
            if len(x)==21:
                out.update(return_20_sessions=x[-1]/x[0]-1,comparison_20_date=days[0],comparison_20_value=x[0],v1_sessions=days)
    return out

def add_confirmed_sp_close(rows,days,evidence,now):
    """Only fill the final session with a separately checked index-provider quote."""
    if evidence is None or evidence.get("session")!=days[-1]:
        return rows,{"status":"NO_MATCHING_INDEX_PROVIDER_EVIDENCE"}
    research=(evidence.get("source")==CBOE_SPX and evidence.get("review")=="CBOE_POST_CLOSE_AP_MATCH_RESEARCH_ONLY")
    provider=(evidence.get("source")==SPDJI and evidence.get("review")=="INDEX_PROVIDER_PAGE_RECONCILED")
    if evidence.get("instrument")!="S&P 500 USD Price Return" or not (research or provider):
        raise ValueError("sp_close_source_or_instrument_unconfirmed")
    if research:
        corroboration=evidence.get("corroboration") or {}
        if (not re.fullmatch(r"https://apnews\.com/article/[a-zA-Z0-9-]+",corroboration.get("source",""))
                or corroboration.get("session")!=days[-1]
                or positive(corroboration.get("close"))!=positive(evidence.get("close"))):
            raise ValueError("sp_close_corroboration_mismatch")
    stamp=datetime.fromisoformat(evidence["source_timestamp"])
    if stamp.tzinfo is None:
        raise ValueError("sp_close_unzoned")
    e=stamp.astimezone(US)
    # Require a dated post-close provider observation rather than an
    # intraday print, futures quote, or a stale quote shown on the page.
    if stamp>now or e.date().isoformat()!=days[-1] or stamp<xnys_post_close(days[-1],0 if research else 30):
        raise ValueError("sp_close_timestamp_unconfirmed")
    price=positive(evidence.get("close"))
    if price is None:
        raise ValueError("sp_close_invalid")
    prev=rows.get(days[-1])
    if prev is not None:
        if not math.isclose(prev,price,rel_tol=0,abs_tol=.005):
            raise ValueError("sp_close_provider_disagreement")
        return rows,{"status":"FRED_AND_INDEX_PROVIDER_AGREE","evidence":evidence}
    if any(rows.get(d) is None for d in days[:-1]):
        return rows,{"status":"MULTIPLE_SESSIONS_MISSING"}
    return rows|{days[-1]:price},{"status":"CORROBORATED_POST_CLOSE_RESEARCH_ONLY" if research else
                                  "FINAL_SESSION_FROM_INDEX_PROVIDER","evidence":evidence,
                                  "needs_official_close_for_production":research}

def dated_sp_evidence(directory,session):
    # Use an explicit session key, derived from the market calendar. Never
    # pick the latest filename or substitute a prior observation.
    day=datetime.strptime(session,"%Y-%m-%d").date().isoformat()
    if day!=session:
        raise ValueError("noncanonical_session_date")
    p=Path(directory)/f"{day}-sp500.json"
    try:
        row=json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(row,dict) or row.get("session")!=session:
        raise ValueError("source_fixture_session_mismatch")
    return row

def yahoo_sp500_research(days):
    """Secondary diagnostic only; does not replace the official close window."""
    import yfinance as yf
    end=(pd.Timestamp(days[-1])+pd.Timedelta(days=1)).date().isoformat()
    x=yf.download("^GSPC",start=days[0],end=end,auto_adjust=False,progress=False,timeout=15)
    if isinstance(x.columns,pd.MultiIndex):
        x.columns=x.columns.get_level_values(0)
    if x.empty or "Close" not in x:
        raise ValueError("yahoo_sp500_empty")
    dates=pd.to_datetime(x.index).tz_localize(None).strftime("%Y-%m-%d")
    if dates.duplicated().any():
        raise ValueError("yahoo_duplicate_session")
    rows={d:positive(v) for d,v in zip(dates,x["Close"])}
    result=audit(rows,days,"sp500")
    result["source"]="https://finance.yahoo.com/quote/%5EGSPC/history/"
    result["instrument"]="S&P 500 price index (^GSPC)"
    if result["status"]=="EXACT_WINDOW_AVAILABLE":
        result["status"]="RESEARCH_WINDOW_AVAILABLE_OFFICIAL_CLOSE_UNCONFIRMED"
        result["below_sma200_research"]=result["close"]<result["sma200"]
    result["production_eligible"]=False
    return result

def brent_sessions(day):
    """Prior six ICE Brent trading sessions, independently of XNYS/SIFMA."""
    if not ICE_BRENT_CALENDAR_START<=day<=ICE_BRENT_CALENDAR_END:
        raise ValueError("ice_brent_calendar_out_of_coverage")
    days=[]
    while len(days)<6:
        if day<ICE_BRENT_CALENDAR_START:
            raise ValueError("ice_brent_calendar_out_of_coverage")
        if day.weekday()<5 and day not in ICE_BRENT_CLOSED:
            days.append(day.isoformat())
        day-=timedelta(days=1)
    return days[::-1]

def dated_brent_evidence(directory,session):
    if datetime.strptime(session,"%Y-%m-%d").date().isoformat()!=session:
        raise ValueError("noncanonical_brent_session")
    p=Path(directory)/f"{session}-brent.json"
    try:
        evidence=json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(evidence,dict) or evidence.get("session")!=session:
        raise ValueError("brent_evidence_session_mismatch")
    return evidence

def brent_source_url(value,publisher,session):
    if not isinstance(value,str):
        return False
    u=urlparse(value)
    if u.scheme!="https" or u.username or u.password or u.port not in (None,443):
        return False
    if publisher=="DTN":
        return u.hostname in ("dtnpf.com","www.dtnpf.com") and "/"+session.replace("-","/")+"/" in u.path
    if publisher=="Reuters":
        # Only a direct dated Reuters article is accepted by this validator.
        # A repost or a Reuters-like title is not automatically an independent source.
        return u.hostname in ("reuters.com","www.reuters.com") and session in u.path
    return False

def reviewed_brent_window(days,evidence,now):
    """Validate independently reviewed same-contract DTN+Reuters settlement facts.

    The caller must have read the actual articles; this validates the dated
    structured evidence, not the truth of unreviewed metadata or a live quote.
    It never writes or authorizes a formal credit gate.
    """
    base={"source":"DTN + Reuters (reviewed daily settlement reports)",
          "expected_observation_date":days[-1],"last_observation_date":None}
    if evidence is None or evidence.get("review")!=BRENT_REVIEW:
        return base|{"status":"NO_APPROVED_BRENT_DATED_EVIDENCE",
                     "reason":"Dated, reviewed two-source settlement evidence unavailable"}
    if (len(days)!=6 or days!=brent_sessions(date.fromisoformat(days[-1])) or
            evidence.get("session")!=days[-1] or
            evidence.get("comparison_session")!=days[0] or
            evidence.get("instrument")!="ICE Brent Crude Futures" or
            evidence.get("unit")!="USD/bbl" or
            evidence.get("calendar_source")!=ICE_BRENT_CALENDAR or
            evidence.get("calendar_sessions")!=days):
        raise ValueError("brent_session_calendar_or_instrument_mismatch")
    try:
        recorded=datetime.fromisoformat(evidence["reviewed_at"])
    except (KeyError,ValueError,TypeError) as ex:
        raise ValueError("brent_review_time_unconfirmed") from ex
    if (recorded.tzinfo is None or recorded>now or
            recorded.astimezone(LONDON).date()<date.fromisoformat(days[-1]) or
            (recorded.astimezone(LONDON).date()==date.fromisoformat(days[-1])
             and (recorded.astimezone(LONDON).hour,recorded.astimezone(LONDON).minute)<(19,30))):
        raise ValueError("brent_review_time_unconfirmed")
    month=evidence.get("delivery_month","")
    if not isinstance(month,str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])",month):
        raise ValueError("brent_delivery_month_unconfirmed")
    try:
        expiry=date.fromisoformat(evidence["expiry_date"])
        delivery=date.fromisoformat(month+"-01")
    except (KeyError,TypeError,ValueError) as ex:
        raise ValueError("brent_expiry_unconfirmed") from ex
    if (evidence.get("expiry_source")!=ICE_BRENT_EXPIRIES or expiry<date.fromisoformat(days[-1]) or
            (delivery.year-expiry.year)*12+delivery.month-expiry.month!=2):
        raise ValueError("brent_expiry_unconfirmed")
    obs=evidence.get("observations")
    if not isinstance(obs,list) or len(obs)!=2:
        raise ValueError("brent_pair_missing")
    prices=[]
    source_records=[]
    from decimal import Decimal
    for target,entry in zip((days[0],days[-1]),obs):
        if (not isinstance(entry,dict) or entry.get("session")!=target or
                entry.get("delivery_month")!=month):
            raise ValueError("brent_pair_date_or_month_mismatch")
        quote={}
        links={}
        for name in ("DTN","Reuters"):
            q=entry.get(name)
            if (not isinstance(q,dict) or q.get("publisher")!=name or
                    not brent_source_url(q.get("source"),name,target) or
                    q.get("observation_date")!=target or q.get("unit")!="USD/bbl" or
                    q.get("quote_type")!="DAILY_SETTLEMENT" or
                    q.get("instrument")!=("ICE Brent Crude Futures" if name=="DTN" else "Brent crude futures benchmark") or
                    (name=="DTN" and q.get("delivery_month")!=month) or
                    (name=="Reuters" and q.get("delivery_month") not in (None,month))):
                raise ValueError("brent_source_identity_or_settlement_unconfirmed")
            v=q.get("settlement")
            if type(v) not in (int,float) or positive(v) is None:
                raise ValueError("brent_settlement_invalid")
            val=Decimal(str(v))
            if val*100!=(val*100).to_integral_value():
                raise ValueError("brent_settlement_precision_invalid")
            quote[name]=val
            links[name]=q["source"]
        if quote["DTN"]!=quote["Reuters"]:
            raise ValueError("brent_dtn_reuters_settlement_disagreement")
        prices.append(quote["DTN"])
        source_records.append({"observation_date":target,"delivery_month":month,
                               "settlement":float(quote["DTN"]),**links})
    return base|{"status":"EXACT_WINDOW_AVAILABLE","last_observation_date":days[-1],
                 "last_published_value":float(prices[1]),"comparison_date":days[0],
                 "comparison_value":float(prices[0]),"return_5_sessions":float(prices[1]/prices[0]-1),
                 "instrument":"ICE Brent Crude Futures","delivery_month":month,"unit":"USD/bbl",
                 "source_kind":"DTN_REUTERS_DATED_SETTLEMENT","source_records":source_records,
                 "calendar_sessions":days,"calendar_source":ICE_BRENT_CALENDAR,
                 "expiry_date":evidence["expiry_date"],"expiry_source":ICE_BRENT_EXPIRIES,
                 "reviewed_at":evidence["reviewed_at"],"exchange_file_verified":False,
                 "scope":"DIAGNOSTIC_INPUT_CANDIDATE_ONLY_NO_FORMAL_GATE"}

def forced_c_diagnostic(report):
    """A confirmed trigger suffices to block; absence of one is not an A/B grade."""
    def exact(name):
        row=report.get(name,{})
        return row if row.get("status")=="EXACT_WINDOW_AVAILABLE" else {}
    def compare(value, threshold, op):
        if not isinstance(value,(int,float)) or not math.isfinite(value):
            return None
        return op(value,threshold)
    from operator import gt, le
    bond=exact("us10y_treasury")
    sp=exact("sp500")
    fx=exact("boj_usdjpy")
    brent=exact("brent_futures")
    if brent.get("source_kind")!="DTN_REUTERS_DATED_SETTLEMENT":
        brent={}
    # EIA spot and unreviewed news are never used as futures settlements.
    spclose=positive(sp.get("close"))
    sma=positive(sp.get("sma200"))
    flags={"brent":compare(brent.get("last_published_value"),110,gt),
           "us10y":compare(bond.get("last_published_value"),5.50,gt),
           "sp500":spclose<sma if spclose is not None and sma is not None and sp.get("observations")==200 else None,
           "boj_usdjpy":compare(fx.get("return_5_sessions"),-.05,le)}
    return {"kind":"FORCED_C_DIAGNOSTIC_ONLY","flags":flags,
            "forced_c":True if any(v is True for v in flags.values()) else False if all(v is False for v in flags.values()) else None,
            "credit_authorization":False,"formal_grade":None}

def collect(now,sp_close_evidence=None,sp_evidence_directory=None):
    local=now.astimezone(JP)
    eastern=now.astimezone(US)
    # Avoid today's potentially incomplete close before 16:30 local time.
    cut_us=eastern.date()-timedelta(days=int((eastern.hour,eastern.minute)<(16,30)))
    cut_jp=local.date()-timedelta(days=int((local.hour,local.minute)<(17,0)))
    sp=sessions("XNYS",completed_xnys_date(now),200)
    jp=sessions("XTKS",cut_jp,21)
    if sp_evidence_directory is not None:
        sp_close_evidence=dated_sp_evidence(sp_evidence_directory,sp[-1])
    # SIFMA fixed-income holidays can differ from XNYS (e.g. Veterans Day).
    try:
        bond=treasury_sessions(cut_us)
        bond_error=None
    except Exception as ex:
        bond=[]
        bond_error=type(ex).__name__+":"+str(ex)[:140]
    urls={
        "us10y_fred":(FRED.format(code="DGS10",start=sp[-20],end=sp[-1]),sp[-1:],"DGS10"),
        "sp500":(FRED.format(code="SP500",start=sp[0],end=sp[-1]),sp,"SP500"),
        "brent_spot_only":(FRED.format(code="DCOILBRENTEU",start=sp[-20],end=sp[-1]),sp[-1:],"DCOILBRENTEU"),
        "boj_usdjpy":(BOJ,jp,"BOJ"),
    }
    if bond:
        urls["us10y_treasury"]=(TREASURY.format(year=int(bond[-1][:4])),bond,"us10y_treasury")
    report={}
    from concurrent.futures import ThreadPoolExecutor
    def worker(item):
        name,(url,dates,key)=item
        try:
            if key=="BOJ":
                errors={}
                try:
                    rows=parse_boj(fetch(url))
                except Exception as ex:
                    rows={}
                    errors["table"]=type(ex).__name__
                used={}
                def pdf_if_available(d):
                    try:
                        return d,boj_daily(d),None
                    except (OSError,ValueError,subprocess.SubprocessError) as ex:
                        return d,None,type(ex).__name__+":"+str(ex)[:90]
                with ThreadPoolExecutor(max_workers=3) as boj_pool:
                    for d,pair,error in boj_pool.map(pdf_if_available,[d for d in dates if rows.get(d) is None]):
                        if error:
                            errors[d]=error
                        else:
                            rows[d],used[d]=pair
                result=audit(rows,dates[-6:],name)|dict(daily_pdf_sources=used,unavailable_fallbacks=errors,
                             v1_window_21=audit(rows,dates,name))
            elif name=="sp500":
                rows,history_provenance=retrieve_sp500_window(url,dates,sp_close_evidence,now)
                close_provenance=history_provenance["latest_close_provenance"]
                result=audit(rows,dates,name)|history_provenance
                if (result["status"]=="EXACT_WINDOW_AVAILABLE" and
                        close_provenance.get("needs_official_close_for_production")):
                    result["status"]="RESEARCH_WINDOW_AVAILABLE_OFFICIAL_CLOSE_UNCONFIRMED"
            elif name=="us10y_treasury":
                # Fetch each required calendar year; don't silently skip a failed year.
                years=sorted(set(int(d[:4]) for d in dates))
                rows={}
                sources=[TREASURY.format(year=y) for y in years]
                for source in sources:
                    part=parse_csv(fetch(source),"10 Yr",True)
                    if set(rows)&set(part):
                        raise ValueError("treasury_year_overlap")
                    rows.update(part)
                result=treasury_window(rows,dates)|{"observation_sources":sources}
            else:
                rows=parse_csv(fetch(url),key)
                result=audit(rows,dates,name)
        except Exception as ex:
            result=dict(status="SOURCE_UNAVAILABLE",reason=type(ex).__name__+":"+str(ex)[:140],
                        expected_observation_date=dates[-1])
        return name,dict(source=url,**result)
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        report=dict(pool.map(worker,urls.items()))
    if not bond:
        report["us10y_treasury"]={"status":"CALENDAR_UNAVAILABLE","reason":bond_error,
                                  "source":TREASURY,"expected_observation_date":None}
    # Product-specific ICE calendar. Use the last London date after the
    # regular settlement window (conservative 20:30 cutoff).
    london=now.astimezone(LONDON)
    cut_brent=london.date()-timedelta(days=int((london.hour,london.minute)<(20,30)))
    brent=[]
    try:
        brent=brent_sessions(cut_brent)
        ev=dated_brent_evidence(sp_evidence_directory,brent[-1]) if sp_evidence_directory is not None else None
        report["brent_futures"]=reviewed_brent_window(brent,ev,now)
    except Exception as ex:
        report["brent_futures"]={"status":"SOURCE_OR_CALENDAR_UNAVAILABLE",
            "expected_observation_date":brent[-1] if brent else None,
            "reason":type(ex).__name__+":"+str(ex)[:140]}
    if report["sp500"]["status"]!="EXACT_WINDOW_AVAILABLE":
        try:
            report["sp500_yahoo_research"]=yahoo_sp500_research(sp)
        except Exception as ex:
            report["sp500_yahoo_research"]={"status":"SOURCE_UNAVAILABLE","reason":type(ex).__name__+":"+str(ex)[:140],"production_eligible":False}
    return dict(kind="CREDIT_INPUT_PROBE_ONLY",observed_at=local.isoformat(),sources=report,forced_c_diagnostic=forced_c_diagnostic(report),
                limitations=["Brent spot is reference-only; verified dual-report futures settlement evidence is separate from exchange originals.",
                             "Missing dates are not forward-filled. Treasury uses an independent SIFMAUS session window; mismatches are held for review.",
                             "No scoring, hysteresis, formal gate, receipt publication, or order action."])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    evidence_arg=p.add_mutually_exclusive_group()
    evidence_arg.add_argument("--sp500-close-evidence",type=Path)
    evidence_arg.add_argument("--sp500-evidence-dir",type=Path)
    a=p.parse_args()
    evidence=json.loads(a.sp500_close_evidence.read_text()) if a.sp500_close_evidence else None
    report=collect(datetime.now(JP),evidence,a.sp500_evidence_dir)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Macro probe metadata",json.dumps({"kind":report["kind"],"observed_at":report["observed_at"]},allow_nan=False))
    for k,v in report["sources"].items():
        print("Macro probe",k,json.dumps(v,allow_nan=False))
    print("Forced C diagnostic",json.dumps(report["forced_c_diagnostic"],allow_nan=False))

if __name__=="__main__":
    main()
