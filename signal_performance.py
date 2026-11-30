"""Forward paper-trade evaluation. No orders. Prices must be on the same split basis."""
import csv, json, math
from collections import defaultdict
from datetime import date
from pathlib import Path

def evaluate(s, bars, cost_bps=20):
    limit, stop, target = (float(s[k]) for k in ('limit','stop','target'))
    if not 0 < stop < limit < target: raise ValueError('invalid levels')
    start=date.fromisoformat(s['signal_date'])
    expiry=int(s.get('entry_sessions',5)); hold=int(s.get('hold_sessions',20))
    if min(expiry,hold)<1: raise ValueError('invalid horizon')
    bars=sorted((b for b in bars if date.fromisoformat(b['date'])>start),key=lambda b:b['date'])
    if len({b['date'] for b in bars})!=len(bars): raise ValueError('duplicate bars')
    entry=None
    for i,b in enumerate(bars):
        o,h,l,c=(float(b[k]) for k in ('open','high','low','close'))
        if not all(math.isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h: raise ValueError('invalid OHLC')
        if entry is None:
            if i>=expiry: return {'status':'expired'}
            if l>limit: continue
            entry=min(o,limit); j=i
        # Entry-day target may have preceded the fill; never credit it.
        if i>j and o>=target: exit_price=o; reason='target'
        elif l<=stop: exit_price=min(o,stop) if i>j or o<=limit else stop; reason='stop'
        elif i>j and h>=target: exit_price=max(o,target); reason='target'
        elif i-j+1>=hold: exit_price=c; reason='time'
        else: continue
        days=(date.fromisoformat(b['date'])-date.fromisoformat(bars[j]['date'])).days+1
        rate=float(s.get('annual_financing_rate',0))
        if not math.isfinite(rate) or rate<0: raise ValueError('invalid financing rate')
        financing=rate*days/365 if s.get('financing')=='margin' else 0
        return {'financing_cost':financing,'calendar_days':days,'status':'closed','entry':entry,'exit':exit_price,'entry_date':bars[j]['date'],'exit_date':b['date'],'reason':reason,'net_return':exit_price/entry-1-cost_bps/10000-financing}
    return {'status':'open' if entry is not None else ('expired' if len(bars)>=expiry else 'pending')}

def aggregate(rows):
    groups=defaultdict(list)
    for r in rows:
        methods=sorted(set(r['methods']))
        for k in ['ALL']+['method:'+m for m in methods]+['regime:'+r['regime'],'overlap:'+str(len(methods))]:
            groups[k].append(r)
    out={}
    for k,rs in groups.items():
        v=[r['net_return'] for r in rs if r['status']=='closed']
        gains=sum(x for x in v if x>0); losses=-sum(x for x in v if x<0)
        # Equal notional, realized P&L grouped by exit date; not portfolio NAV.
        daily=defaultdict(float)
        for row in rs:
            if row['status']=='closed': daily[row['exit_date']]+=row['net_return']
        equity=peak=1.0; dd=0.0
        for day in sorted(daily):
            equity+=daily[day]
            peak=max(peak,equity)
            dd=max(dd,(peak-equity)/peak)
        out[k]={'realized_equal_notional_drawdown':dd if v else None,'signals':len(rs),'closed':len(v),'expired':sum(r['status']=='expired' for r in rs),'pending':sum(r['status']=='pending' for r in rs),'open':sum(r['status']=='open' for r in rs),'win_rate':sum(x>0 for x in v)/len(v) if v else None,'expectancy':sum(v)/len(v) if v else None,'profit_factor':gains/losses if losses else None}
    return out

def main():
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('signals'); p.add_argument('bars'); p.add_argument('output'); p.add_argument('--cost-bps',type=float,default=20); a=p.parse_args()
    signals=json.loads(Path(a.signals).read_text()); bars=json.loads(Path(a.bars).read_text())
    if len({s['id'] for s in signals})!=len(signals): raise ValueError('duplicate signal IDs')
    rows=[{**s,**evaluate(s,bars.get(s['code'],[]),a.cost_bps)} for s in signals]
    Path(a.output).write_text(json.dumps({'results':rows,'groups':aggregate(rows)},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
