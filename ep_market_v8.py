import argparse, time, json, math
from pathlib import Path
import pandas as pd
import yfinance as yf
import requests
from ep_verified_operating_income import reviewed_operating_income
from ep_failed_shard_audit import classify

def val(frame, names, date):
    for n in names:
        if n in frame.index and date in frame.columns:
            v=frame.loc[n,date]
            if pd.notna(v): return float(v)
    raise ValueError('missing '+ '/'.join(names))

def debt(frame, date):
    try: return val(frame, ['Total Debt'], date)
    except ValueError: pass
    # Match lease-inclusive or lease-exclusive definitions; never mix buckets.
    for current, long in [('Current Debt And Capital Lease Obligation','Long Term Debt And Capital Lease Obligation'), ('Current Debt','Long Term Debt')]:
        try: return val(frame,[current],date)+val(frame,[long],date)
        except ValueError: pass
    # Explicit zero total debt is already accepted above; zero total liabilities also proves no debt.
    try:
        if val(frame,['Total Liabilities Net Minority Interest'],date)==0: return 0.0
    except ValueError: pass
    # A complete component breakdown is acceptable, not a missing bucket.
    try:
        return sum(val(frame,[n],date) for n in ['Current Debt','Long Term Debt','Current Capital Lease Obligation','Long Term Capital Lease Obligation'])
    except ValueError: raise ValueError('missing verified debt breakdown')

def equity(frame,date):
    try: return val(frame,['Stockholders Equity','Common Stock Equity'],date)
    except ValueError:
        return val(frame,['Total Equity Gross Minority Interest'],date)-val(frame,['Minority Interest'],date)

def dated_shares(t,bs,asof):
    ref=pd.Timestamp(asof).date()
    try:
        shares=t.get_shares_full(start=(pd.Timestamp(asof)-pd.Timedelta(days=365)).strftime('%Y-%m-%d'),end=(pd.Timestamp(asof)+pd.Timedelta(days=1)).strftime('%Y-%m-%d'))
        if isinstance(shares,pd.Series):
            shares=shares[shares.index.date<=ref].dropna().sort_index()
            shares=shares[shares>0]
            if not shares.empty: return float(shares.iloc[-1]),str(shares.index[-1].date()),'dated_share_series'
    except Exception: pass
    # Annual statement fallback is a proxy: date is fiscal period end, not publication date.
    for d in sorted(bs.columns,reverse=True):
        if d.date()>ref: continue
        try:
            n=val(bs,['Ordinary Shares Number'],d)
            if n<=0: continue
            h=t.history(start=str(d.date()),end=str(pd.Timestamp(asof).date()+pd.Timedelta(days=1)),auto_adjust=False)
            if h.empty or 'Stock Splits' not in h or str(h.index[-1].date())!=asof: continue
            splits=h.loc[h.index.date>d.date(),'Stock Splits']
            if splits.isna().any(): continue
            n*=float(splits[splits>0].prod())
            return n,str(d.date()),'annual_shares_proxy'
        except Exception: continue
    raise ValueError('missing verified shares outstanding')

def valid_price_window(hist,asof):
    if not isinstance(hist,pd.DataFrame) or not {'Close','Volume'}<=set(hist):
        raise ValueError('missing raw price columns')
    h=hist[['Close','Volume']].copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)].tail(20)
    if len(h)!=20 or h.index.has_duplicates or h.index[-1]!=pd.Timestamp(asof):
        raise ValueError('missing reference-date raw close or price history')
    import exchange_calendars as xc
    expected=xc.get_calendar('XTKS').sessions_in_range(pd.Timestamp(asof)-pd.Timedelta(days=75),pd.Timestamp(asof))[-20:]
    if expected.tz is not None: expected=expected.tz_localize(None)
    if list(h.index.date)!=list(expected.date): raise ValueError('missing exact 20-session raw price history')
    h=h.apply(pd.to_numeric,errors='coerce')
    if not h.apply(lambda col:col.map(math.isfinite)).all().all() or (h.Close<=0).any() or (h.Volume<0).any():
        raise ValueError('missing or invalid raw close/volume')
    close=float(h.Close.iloc[-1]);turnover=float((h.Close*h.Volume).mean())
    if not math.isfinite(turnover):raise ValueError('nonfinite turnover')
    return close,turnover

def acquire_price_evidence(t,asof,download=None):
    day=pd.Timestamp(asof)
    primary=dict(start=(day-pd.Timedelta(days=90)).strftime('%Y-%m-%d'),
                 end=(day+pd.Timedelta(days=1)).strftime('%Y-%m-%d'))
    for method,kwargs in (('history_exact',primary),('history_period',dict(period='3mo'))):
        try:
            close,turnover=valid_price_window(t.history(**kwargs,auto_adjust=False,timeout=20),asof)
            return close,turnover,method
        except (KeyError,TypeError,ValueError) as exc:
            error=exc
    # One bounded alternative client/window. The extra end day is never consumed:
    # validation truncates at asof and requires the exact 20 XTKS sessions.
    if download is not None:
        try:
            end=(day+pd.Timedelta(days=2)).strftime('%Y-%m-%d')
            h=download(start=primary['start'],end=end,auto_adjust=False,timeout=20)
            close,turnover=valid_price_window(h,asof)
            return close,turnover,'download_extended_end'
        except (KeyError,TypeError,ValueError) as exc:
            error=exc
    raise ValueError('raw price evidence unavailable: '+str(error)) from error

def acquire_price_window(t,asof,download=None):
    return acquire_price_evidence(t,asof,download)[:2]

def download_raw(code,**kwargs):
    h=yf.download(code+'.T',threads=False,progress=False,group_by='column',
                  multi_level_index=False,**kwargs)
    return h

def calculate(nopat, capital, ev, wacc):
    if not all(math.isfinite(x) for x in (nopat,capital,ev,wacc)):
        raise ValueError('nonfinite EP inputs')
    if capital<=0 or ev<=0: raise ValueError('nonpositive capital/EV')
    ep=nopat-capital*wacc
    return ep, ep/ev, nopat/capital-wacc

CACHE = {"hit":0,"miss":0,"saved":0}

def financial_frames(t,code,asof):
    # Cache only complete annual frames, for at most seven calendar days.
    root=Path('ep_financial_cache'); root.mkdir(exist_ok=True)
    p=root/(code+'.json')
    if p.exists():
        try:
            obj=json.loads(p.read_text()); age=(pd.Timestamp(asof)-pd.Timestamp(obj['asof'])).days
            if 0<=age<7:
                from io import StringIO
                frames=[pd.read_json(StringIO(x),orient='split') for x in obj['frames']]
                for f in frames: f.columns=pd.to_datetime(f.columns,unit='ms') if pd.api.types.is_numeric_dtype(f.columns) else pd.to_datetime(f.columns)
                CACHE["hit"]+=1
                return frames
        except (ValueError,KeyError,TypeError): pass
    CACHE["miss"]+=1
    frames=[t.income_stmt,t.balance_sheet,t.cashflow]
    if all(not f.empty for f in frames) and len(set(frames[0].columns)&set(frames[1].columns))>=4:
        tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps({'asof':asof,'frames':[f.to_json(orient='split',date_format='iso') for f in frames]})); tmp.replace(p); CACHE["saved"]+=1
    return frames

def inspect(code, asof, official=None, sector=None):
    t=yf.Ticker(code+'.T'); info={'sector':sector}
    if sector in ('銀行業','証券、商品先物取引業','保険業','その他金融業'): return {'status':'excluded_financial'}
    if not sector or sector=='nan': raise ValueError('missing JPX sector')
    inc,bs,cf=financial_frames(t,code,asof)
    dates=sorted(set(inc.columns)&set(bs.columns),reverse=True)
    if len(dates)<4: raise ValueError('need four annual balance sheets')
    sources=[]
    def read(field, d, fn):
        if field == 'op':
            reviewed, source = reviewed_operating_income(code, str(d.date()), asof)
            if reviewed is not None:
                sources.append('op:'+str(d.date())+':'+source)
                return reviewed
        try: return fn()
        except ValueError:
            if official is None: raise
            try: value=official.get(code,d,field,asof)
            except (ValueError,KeyError): raise ValueError('missing '+field+'; EDINET unavailable') from None
            sources.append(field+':'+str(d.date()))
            return value
    def cash(d): return read('cash',d,lambda: val(bs,['Cash And Cash Equivalents'],d))
    def eq(d): return read('equity',d,lambda: equity(bs,d))
    def cap(d): return eq(d)+debt(bs,d)-cash(d)
    eps=[]; nops=[]; caps=[]
    for i,d in enumerate(dates[:3]):
        n=read('op',d,lambda: val(inc,['Operating Income'],d))*.7; c=(cap(d)+cap(dates[i+1]))/2
        if c<=0: raise ValueError('nonpositive capital')
        eps.append(n-.06*c); nops.append(n); caps.append(c)
    close,turnover,price_source=acquire_price_evidence(t,asof,lambda **kw:download_raw(code,**kw))
    shares,shares_date,shares_source=dated_shares(t,bs,asof)
    latest_debt=debt(bs,dates[0]); latest_cash=cash(dates[0])
    ev=close*shares+latest_debt-latest_cash
    ep,ratio,spread=calculate(nops[0],caps[0],ev,.06)
    growth=ep/eps[1]-1 if eps[1]>0 else None
    cf_values=[]
    for d in dates[:3]:
        try: cf_values.append(read('cf',d,lambda: val(cf,['Operating Cash Flow','Cash Flow From Continuing Operating Activities','Total Cash From Operating Activities'],d)))
        except ValueError: cf_values.append(None)
    cf_ok=all(v is not None and v>0 for v in cf_values)
    liquid=close>=300 and turnover>=1e8
    robust=nops[0]-.08*caps[0]>0
    base=liquid and ep>0 and spread>=.03 and robust and cf_ok and growth is not None and growth>=.10 and eps[0]>eps[1]>eps[2]
    research={}
    for key,fn in [('gross_profit',lambda:val(inc,['Gross Profit'],dates[0])),('assets',lambda:val(bs,['Total Assets'],dates[0])),('equity',lambda:eq(dates[0])),('operating_income',lambda:read('op',dates[0],lambda:val(inc,['Operating Income'],dates[0])))]:
        try:
            x=fn()
            research[key]=x if math.isfinite(x) else None
        except ValueError: research[key]=None
    research['market_cap']=close*shares
    return dict(**research,edinet_fields=';'.join(sorted(set(sources))),status='proxy_shares' if shares_source=='annual_shares_proxy' else ('ok' if None not in cf_values else 'partial_cf'),interest_debt=latest_debt,cash=latest_cash,nopat=nops[0],capital=caps[0],shares=shares,shares_date=shares_date,shares_source=shares_source,cf_complete=None not in cf_values,sector=info['sector'],financial_date=str(dates[0].date()),price_date=asof,price_source=price_source,close=close,turnover20=turnover,ep=ep,ep_previous=eps[1],ep_two_years_ago=eps[2],ep_growth=growth,ev=ev,ep_ev=ratio,spread=spread,ep_wacc8=nops[0]-.08*caps[0],base_pass=base,classification='turnaround_watch' if ep>0 and eps[1]<=0 and liquid and robust and cf_ok else 'review',basis='annual; fixed tax30%; fixed WACC6%; sensitivity8%')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--avwap-file',default='https://raw.githubusercontent.com/hinhama/jp-avwap-data/main/data/avwap_market_latest.csv'); p.add_argument('--limit',type=int,default=10); p.add_argument('--shard',type=int,default=0); p.add_argument('--shards',type=int,default=1); a=p.parse_args(); assert 0<=a.shard<a.shards
    from market_prepare import download_listing
    df,_=download_listing(); df=df[df['市場・商品区分'].str.contains('内国株式',na=False)]
    av=pd.read_csv(a.avwap_file,dtype={'code':str})
    asof=str(av.loc[av.status.eq('ok'),'price_date'].dropna().max())
    if asof=='nan': raise ValueError('no valid AVWAP reference date')
    from edinet_financial import Official
    official=Official()
    rows=[]; target=df if a.limit==0 else df.head(a.limit)
    if a.limit==100 and Path('ep_pilot_codes.csv').exists():
        target=pd.read_csv('ep_pilot_codes.csv',dtype={'code':str}).rename(columns={'code':'コード','name':'銘柄名'}).merge(df[['コード','33業種区分']],on='コード',how='left',validate='one_to_one')
    target=target.sort_values('コード').iloc[a.shard::a.shards]
    for _,r in target.iterrows():
        code=str(r['コード']); row={'code':code,'name':r['銘柄名']}
        try: row.update(inspect(code,asof,official,str(r["33業種区分"])))
        except Exception as e:
            msg=str(e)
            status='special_capital' if 'nonpositive capital' in msg else ('short_history' if 'four annual' in msg else 'unavailable')
            row.update(status=status,error=msg)
        try:
            d=official.reports.loc[code,'periodEnd']; amount,parts=official.debt_candidate(code,d,asof)
            row.update(edinet_debt_candidate=amount,edinet_debt_parts=json.dumps(parts),edinet_debt_date=d)
        except (ValueError,KeyError,AttributeError): pass
        rows.append(row); print(code,row['status'],flush=True); time.sleep(1)
    out=pd.DataFrame(rows); dest=Path('ep_results'); dest.mkdir(exist_ok=True)
    if 'base_pass' in out:
        mask=out['base_pass'].eq(True)&out['ep_ev'].ge(.03)&out.status.eq('ok')
        out.loc[out.status.eq('proxy_shares'),'classification']='shares_proxy_review'
        out.loc[mask,'classification']='provisional_pass'
    out.to_csv(dest/'ep_latest.csv',index=False,encoding='utf-8-sig')
    from collections import Counter
    summary={'asof':asof,'universe':len(df),'attempted':len(out),'cache':CACHE,'status':out.status.value_counts().to_dict(),
             'error_counts':dict(Counter(classify(r.get('error')) for r in rows if r.get('error'))),
             'price_source_counts':dict(Counter(r['price_source'] for r in rows if r.get('price_source'))),
             'basis':'annual fixed WACC proxy; not TTM or final screening'}
    (dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(summary,flush=True)
    if not out.status.isin(['ok','proxy_shares','partial_cf']).any(): raise RuntimeError('no successful EP calculations')
    try:
        merged=out.merge(av,on='code',how='left',suffixes=('','_avwap'),validate='one_to_one')
        merged['avwap_aligned']=merged.get('price_date',pd.Series(index=merged.index,dtype=str)).eq(merged['price_date_avwap']) & merged['status_avwap'].eq('ok')
        merged.to_csv(dest/'ep_avwap.csv',index=False,encoding='utf-8-sig')
    except Exception as e: raise RuntimeError('AVWAP merge unavailable') from e
if __name__=='__main__': main()
