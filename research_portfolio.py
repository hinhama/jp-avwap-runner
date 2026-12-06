"""Research portfolio: daily marked cash + positions, no leverage or actual orders."""
import argparse,json,math
from pathlib import Path
from collections import defaultdict,Counter
from datetime import date
import pandas as pd
import yfinance as yf
import exchange_calendars as xc

def tradable(b):
    return len(b)==4 or b[4]>0

def simulate(rows,frames,sessions,initial=10_000_000,weight=.1,cost_bps=20,*,gross_cap=1.,annual_financing_rate=0.):
    if not 0<weight<=1 or initial<=0 or cost_bps<0 or not 1<=gross_cap<=3 or not 0<=annual_financing_rate<=.2:raise ValueError('invalid parameters')
    credit=annual_financing_rate>0 or gross_cap>1
    financing_total=0.;previous_day=None
    fee=cost_bps/20000; cash=float(initial); orders={}; positions={}; marks={}; curve=[];counts=Counter(); trades=[]
    by_day=defaultdict(list)
    for r in rows:
        if r['signal_date'] not in sessions:raise ValueError('non-session signal')
        if not 0<float(r['stop'])<float(r['limit'])<float(r['target']):raise ValueError('invalid levels')
        by_day[r['signal_date']].append(r)
    for day in sessions:
        # Full financed principal accrues interest for calendar days, including nontrading days.
        elapsed=(date.fromisoformat(day)-date.fromisoformat(previous_day)).days if previous_day else 0
        previous_day=day
        interest=sum(p['principal']*annual_financing_rate*elapsed/365 for p in positions.values())
        cash-=interest;financing_total+=interest
        # Pending orders reserve their maximum cash cost; exits do not fund new intraday orders.
        for code,p in list(positions.items()):
            b=frames.get(code,{}).get(day)
            if b is None:raise ValueError('missing active position bar '+code+' '+day)
            p['age']+=1
            o,h,l,c=b[:4]
            if not tradable(b):
                counts['nontrading_position_days']+=1
                continue
            price=None
            if o>=p['target']:price,reason=o,'target'
            elif l<=p['stop']:price,reason=min(o,p['stop']),'stop'
            elif h>=p['target']:price,reason=p['target'],'target'
            elif p['age']>=p['hold_sessions']:price,reason=c,'time'
            if price is not None:
                cash+=p['units']*price*(1-fee)
                trades.append(dict(id=p['id'],exit_date=day,reason=reason))
                del positions[code]
        for code,p in list(orders.items()):
            p['age']+=1; b=frames.get(code,{}).get(day)
            if b is None:raise ValueError('missing pending order bar '+code+' '+day)
            o,h,l,c=b[:4]
            if not tradable(b):counts['nontrading_order_days']+=1
            if tradable(b) and l<=p['limit']:
                price=min(o,p['limit']); units=p['budget']/(p['limit']*(1+fee))
                cash-=units*price*(1+fee)
                p.update(units=units,age=1,principal=units*price)
                interest=p['principal']*annual_financing_rate/365
                cash-=interest;financing_total+=interest
                counts['filled']+=1
                # Conservative entry-day stop, never credit same-day target.
                if l<=p['stop']:
                    exit_price=min(o,p['stop']) if o<=p['limit'] else p['stop']
                    cash+=units*exit_price*(1-fee)
                    trades.append(dict(id=p['id'],exit_date=day,reason='stop'))
                elif p['hold_sessions']==1:
                    cash+=units*c*(1-fee)
                    trades.append(dict(id=p['id'],exit_date=day,reason='time'))
                else:positions[code]=p
                del orders[code]
            elif p['age']>=p['entry_sessions']:
                del orders[code];counts['expired']+=1
        nav=cash;gross=0.
        for code,p in positions.items():
            b=frames.get(code,{}).get(day)
            if b is None:raise ValueError('missing valuation')
            market_value=p['units']*b[3]
            nav+=market_value;gross+=market_value
        if nav<=0:raise ValueError('nonpositive equity; liquidation model unavailable')
        if gross>nav*gross_cap+1e-6:counts['gross_cap_breach_days']+=1
        reserved=sum(p['budget'] for p in orders.values())
        for r in sorted(by_day[day],key=lambda x:(x['code'],x['id'])):
            code=r['code']
            if code in orders or code in positions:counts['skipped_duplicate']+=1;continue
            b=frames.get(code,{}).get(day)
            if b is None or not tradable(b) or abs(b[3]/r['limit']-1)>.005:
                counts['skipped_signal_basis']+=1;continue
            available=nav*gross_cap-gross-reserved if credit else cash-reserved
            budget=min(nav*weight,available)
            if budget<nav*weight*.999999:counts['skipped_cash']+=1;continue
            orders[code]={**r,'budget':budget,'age':0};reserved+=budget;counts['submitted']+=1
        if not credit and (cash<-1e-6 or reserved>cash+1e-6):raise ValueError('cash reservation violation')
        curve.append(dict(date=day,nav=nav,cash=cash,reserved=reserved,gross=gross,positions=len(positions),pending=len(orders)))
    peak=initial;dd=0
    for r in curve:
        peak=max(peak,r['nav']);dd=max(dd,1-r['nav']/peak)
    return dict(initial=initial,gross_cap=gross_cap,annual_financing_rate=annual_financing_rate,financing_total=financing_total,peak_gross_ratio=max(r['gross']/r['nav'] for r in curve),final_nav=curve[-1]['nav'],return_pct=100*(curve[-1]['nav']/initial-1),
        daily_close_max_drawdown_pct=100*dd,counts=dict(counts),closed=len(trades),
        remaining_positions=len(positions),remaining_orders=len(orders),curve=curve)

def main():
    p=argparse.ArgumentParser();p.add_argument('pattern');p.add_argument('two_week');p.add_argument('fujiko');p.add_argument('output');a=p.parse_args()
    data={k:json.loads(Path(getattr(a,k)).read_text()) for k in ('pattern','two_week','fujiko')}
    base=data['pattern'];start,end=base['start'],base['end']
    for s in data.values():
        if s.get('quality')!='RESEARCH_ONLY' or (s['start'],s['end'])!=(start,end):raise ValueError('incompatible data')
    sessions=[str(x.date()) for x in xc.get_calendar('XTKS').sessions_in_range(start,end)]
    frames={};errors={};bar_quality=Counter()
    for code in sorted({r['code'] for s in data.values() for r in s['results']}):
        try:
            h=yf.Ticker(code+'.T').history(start=start,end=str((pd.Timestamp(end)+pd.Timedelta(days=1)).date()),auto_adjust=True,timeout=25)
            ix=pd.DatetimeIndex(h.index)
            if ix.tz is not None:ix=ix.tz_convert('Asia/Tokyo').tz_localize(None)
            h.index=ix.normalize()
            if h.index.has_duplicates:raise ValueError('duplicate dates')
            b={}
            for t,r in h.iterrows():
                o,hi,lo,c=map(float,(r.Open,r.High,r.Low,r.Close))
                v=float(r.Volume)
                if all(math.isfinite(x) for x in (o,hi,lo,c,v)) and 0<lo<=min(o,c)<=max(o,c)<=hi and v>=0:
                    b[str(t.date())]=(o,hi,lo,c,v)
                    bar_quality['zero_volume' if v==0 else 'tradable']+=1
                else:bar_quality['invalid']+=1
            frames[code]=b
        except Exception as e:errors[code]=str(e)[:150]
    results={}
    for name,s in data.items():
        rows=s['results']
        variants={'all':rows,'AB':[r for r in rows if r['regime'] in ('A','B')],
            'AB_RS':[r for r in rows if r['regime'] in ('A','B') and r.get('relative_strength') is not None and r['relative_strength']['20']>0]}
        for variant,rs in variants.items():
            for weight in (.05,.1):
                key=f'{name}:{variant}:{weight}'
                try:results[key]=simulate(rs,frames,sessions,weight=weight)
                except ValueError as e:results[key]=dict(error=str(e))
            if variant!='all':
                for cap in (1.,1.5):
                    key=f'{name}:{variant}:credit:{cap}'
                    try:results[key]=simulate(rs,frames,sessions,weight=.1,gross_cap=cap,annual_financing_rate=.03)
                    except ValueError as e:results[key]=dict(error=str(e))
    result=dict(quality='RESEARCH_CASH_AND_FINANCED_EXPOSURE_ONLY',start=start,end=end,fetch_errors=errors,bar_quality=dict(bar_quality),results=results,
        limitations=['adjusted synthetic fractional shares, not executable JPX lot sizing','credit scenarios use fixed 3% annual interest on full synthetic financed principal; no broker margin calls, forced liquidation, taxes or dividend cash flow','daily close drawdown, not intraday','same-day orders sorted by code without future outcome ranking','re-downloaded history; missing active bars invalidate scenario; zero-volume days cannot execute orders and may carry stale close marks','original signals use current universe and research proxies'])
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
    print('Portfolio research',json.dumps({**result,'results':{k:{x:y for x,y in v.items() if x!='curve'} for k,v in results.items()}},ensure_ascii=False))
    if not any('final_nav' in v for v in results.values()):raise ValueError('no valid portfolio scenario')
if __name__=='__main__':main()
