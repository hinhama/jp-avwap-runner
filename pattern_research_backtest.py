"""Research-only rolling Pattern-0 backtest with next-session limit fills.
Current universe and vendor-adjusted histories imply survivorship/revision bias.
No official signal snapshots are written.
"""
import argparse,json,math
from pathlib import Path
import pandas as pd
import yfinance as yf
from pattern_swing_diagnostics import detect
from pattern_scorecard import levels
from price_volume_diagnostics import features
from signal_performance import evaluate,aggregate

def replay(code,frame,start,end,step=1):
    h=frame.copy()
    ix=pd.DatetimeIndex(h.index)
    if ix.tz is not None: ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=ix.normalize()
    h=h.sort_index().loc[:pd.Timestamp(end)].dropna(subset=['Open','High','Low','Close','Volume'])
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    rows=[]; seen=set()
    for i in range(204,len(h),step):
        day=str(h.index[i].date())
        if day<start: continue
        past=h.iloc[:i+1]
        f=features(past,day)
        for pat in detect(past,day):
            if pat.get('side')!='long' or not 0<pat.get('gap',1)<=.02: continue
            lev=levels(pat,f['close'],f['atr14'])
            if lev is None or not lev['rr_at_least_2']: continue
            key=(pat['pattern'],pat.get('anchor'))
            if key in seen: continue
            seen.add(key)
            signal=dict(id=f'{code}:{day}:{key[0]}:{key[1]}',code=code,signal_date=day,
                methods=['Pattern-0-price-only-research'],regime='unknown',pattern=key[0],
                limit=lev['entry_proxy'],stop=lev['sl_proxy'],target=lev['tp1_proxy'],
                entry_sessions=5,hold_sessions=20)
            bars=[dict(date=str(d.date()),open=float(b.Open),high=float(b.High),
                        low=float(b.Low),close=float(b.Close)) for d,b in h.iloc[i+1:i+25].iterrows()]
            rows.append({**signal,**evaluate(signal,bars)})
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('universe');p.add_argument('output');p.add_argument('--start',required=True)
    p.add_argument('--end',required=True);p.add_argument('--limit',type=int,default=40)
    a=p.parse_args()
    if a.start>a.end or a.limit<1: raise ValueError('invalid range/limit')
    u=pd.read_csv(a.universe,dtype={'code':str},encoding='utf-8-sig').sort_values('code')
    if u.code.duplicated().any(): raise ValueError('duplicate universe')
    # Spread pilot across the sorted universe rather than only first industry.
    n=min(a.limit,len(u)); selected=u.iloc[[i*len(u)//n for i in range(n)]] if n else u
    start=pd.Timestamp(a.start)-pd.Timedelta(days=440)
    end=pd.Timestamp(a.end)+pd.Timedelta(days=1)
    rows=[];errors={};usable=0
    for code in selected.code:
        try:
            h=yf.Ticker(code+'.T').history(start=str(start.date()),end=str(end.date()),auto_adjust=True,timeout=20)
            if len(h)<205: raise ValueError('insufficient history')
            rows.extend(replay(code,h,a.start,a.end))
            usable+=1
        except Exception as e: errors[code]=str(e)[:180]
    result=dict(quality='RESEARCH_ONLY',start=a.start,end=a.end,attempted=n,usable=usable,
        universe=len(u),errors=errors,signal_count=len(rows),groups=aggregate(rows),results=rows,
        limitations=['current universe survivorship bias','vendor adjusted OHLC revisions','price-only P4 proxy','no historical AVWAP/TDnet/regime or formal score filter','no portfolio capital constraints'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('results','errors')},ensure_ascii=False))
    if not usable: raise RuntimeError('no usable backtest data')
if __name__=='__main__': main()
