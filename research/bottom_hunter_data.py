"""Experimental only. US observations strictly before Japanese session date.
US holiday repeats are not counted as fresh observations in US indicators.
No proxy for JPX breadth or turnover; missing fields remain NaN.
"""
import argparse
import json
import pandas as pd
import numpy as np
import yfinance as yf
from bottom_hunter_v1 import score
from bottom_hunter_source import normalize_ohlc, repair_session, valid_ohlc

def download(ticker,start,end):
    # Explicit exclusive end avoids provider default-date ambiguity.
    end=end or str((pd.Timestamp.now(tz='Asia/Tokyo').normalize()+pd.Timedelta(days=1)).date())
    x=yf.download(ticker,start=start,end=end,auto_adjust=False,progress=False)
    if isinstance(x.columns,pd.MultiIndex): x.columns=x.columns.get_level_values(0)
    if x.empty: raise RuntimeError('No data: '+ticker)
    x.index=pd.to_datetime(x.index).tz_localize(None).normalize()
    x=x.sort_index()
    required=['Open','High','Low','Close']
    invalid=x[required].isna().any(axis=1)
    print('Daily source',ticker,'requested_end',end,'last_row',str(x.index[-1].date()),'incomplete_rows',int(invalid.sum()),'last_valid',str(x.loc[~invalid].index[-1].date()) if (~invalid).any() else None)
    return x

def recover_nikkei(primary):
    import exchange_calendars as xc
    day = pd.Timestamp.now(tz="Asia/Tokyo").tz_localize(None).normalize()
    sessions = xc.get_calendar("XTKS").sessions_in_range(
        day - pd.Timedelta(days=30), day - pd.Timedelta(days=1))
    target = pd.Timestamp(sessions[-1].date())
    primary = normalize_ohlc(primary)
    attempts = []
    method = "download"
    if target not in primary.index or not valid_ohlc(primary).loc[target]:
        for label, kwargs in [
            ("history_explicit", dict(start=str((target-pd.Timedelta(days=20)).date()),
                                      end=str((target+pd.Timedelta(days=1)).date()))),
            ("history_1mo", dict(period="1mo")),
        ]:
            try:
                candidate = yf.Ticker("^N225").history(
                    **kwargs, auto_adjust=False, timeout=25, repair=False)
                primary, reason = repair_session(primary, candidate, target)
            except Exception as exc:
                reason = "fetch_or_validation_error:" + type(exc).__name__
            attempts.append({"method": label, "result": reason})
            if reason == "fallback_complete":
                method = label
                break
    complete = target in primary.index and bool(valid_ohlc(primary).loc[target])
    # Do not allow an incoherent OHLC row to enter the daily indicator calculations.
    primary.loc[~valid_ohlc(primary), ["Open", "High", "Low", "Close"]] = np.nan
    evidence = {"target": str(target.date()), "complete": complete,
                "method": method if complete else None, "attempts": attempts}
    with open("bottom_hunter_source.json", "w") as f:
        json.dump(evidence, f)
    print("Nikkei daily source", json.dumps(evidence))
    return primary


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--start',default='2007-01-01')
    p.add_argument('--end',default=None)
    p.add_argument('--breadth',help='Optional verified JPX daily CSV: date,advancers,decliners,turnover,advance25,decline25')
    p.add_argument('--daily', action='store_true', help='Repair only the latest prior Japanese session')
    a=p.parse_args()
    if a.daily and a.end is not None: p.error('--daily does not support a historical --end')
    jp=download('^N225',a.start,a.end)
    if a.daily: jp=recover_nikkei(jp)
    sp=download('^GSPC',a.start,a.end)
    vx=download('^VIX',a.start,a.end)
    d=jp[['Open','High','Low','Close']].rename(columns=str.lower).rename_axis('date').reset_index()
    for name,series in [('sp_low',sp.Low),('vix',vx.Close)]:
        u=series.rename(name).rename_axis('us_date').reset_index()
        d=pd.merge_asof(d,u,left_on='date',right_on='us_date',direction='backward',allow_exact_matches=False)
        d=d.rename(columns={'us_date':name+'_date'})
    if a.breadth:
        b=pd.read_csv(a.breadth,parse_dates=['date'])
        d=d.merge(b,on='date',how='left',validate='one_to_one')
    for c in ['advancers','decliners','turnover','advance25','decline25']:
        if c not in d: d[c]=np.nan
    d.to_csv('bottom_hunter_input.csv',index=False)
    s=score(d)
    # Calculate US indicators on actual US sessions, not repeated Japanese rows.
    sp_signal=(sp.Low.diff()>0)&(sp.Low.diff().shift()>0)
    vx_peak=vx.Close.rolling(5).max()
    vx_signal=(vx.Close<=.85*vx_peak).where(vx_peak.notna())
    s['p8']=s.vix_date.map(vx_signal.astype(float))
    s['p9']=s.sp_low_date.map(sp_signal.astype(float).where(sp.Low.rolling(3).count()==3))
    cols=['p1','p2','p3','p4','p5','p8','p9']
    s['reduced_score']=s[cols].sum(axis=1).where(s[cols].count(axis=1)==7)
    allcols=[f'p{i}' for i in range(1,11)]
    s['score']=s[allcols].sum(axis=1).where(s[allcols].count(axis=1)==10)
    s.to_csv('bottom_hunter_scored.csv',index=False)
    rows=[]
    for label, thresholds in [('reduced_score',[4,5,6]),('score',[6,7,8])]:
        for t in thresholds:
            signal=s[label].ge(t)
            for i in np.flatnonzero((signal&~signal.shift(fill_value=False)).to_numpy()):
                if i+20>=len(s): continue
                entry=s.open.iloc[i+1]
                w=s.iloc[i+1:i+21]
                if not np.isfinite(entry) or entry<=0 or w[['low','close']].isna().any().any(): continue
                rows.append(dict(model=label,threshold=t,date=s.date.iloc[i],entry=entry,
                    ret5=w.close.iloc[4]/entry-1-.002,ret10=w.close.iloc[9]/entry-1-.002,
                    ret20=w.close.iloc[19]/entry-1-.002,mae=w.low.min()/entry-1,
                    rebreak=w.low.min()<s.low.iloc[max(0,i-4):i+1].min()))
    out=pd.DataFrame(rows,columns=['model','threshold','date','entry','ret5','ret10','ret20','mae','rebreak'])
    out.to_csv('bottom_hunter_comparison.csv',index=False)
    if out.empty: print('No evaluable signals')
    else:
        out['period']=np.where(out.date<pd.Timestamp('2020-01-01'),'development','holdout')
        print(out.groupby(['model','threshold','period']).agg(n=('ret10','size'),mean10=('ret10','mean'),win10=('ret10',lambda x:(x>0).mean()),mae=('mae','mean'),rebreak=('rebreak','mean')).to_string())
if __name__=='__main__': main()
