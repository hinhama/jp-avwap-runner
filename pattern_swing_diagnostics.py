"""Causal swing-based pattern research. Not official Pattern-0 stages or orders."""
import math
import pandas as pd

def detect(frame, asof):
    h=frame.copy()
    idx=pd.DatetimeIndex(h.index)
    if idx.tz is not None: idx=idx.tz_convert('Asia/Tokyo').tz_localize(None)
    h.index=idx.normalize()
    h=h.sort_index().loc[:pd.Timestamp(asof)]
    if h.index.has_duplicates: raise ValueError('duplicate dates')
    h=h[['High','Low','Close','Volume']].dropna().tail(120)
    if len(h)<60 or h.index[-1]!=pd.Timestamp(asof): raise ValueError('short or stale history')
    hi,lo,c,v=([float(x) for x in h[k]] for k in ('High','Low','Close','Volume'))
    if any(not all(math.isfinite(z) for z in (a,b,d,e)) or not 0<b<=d<=a or e<0 for a,b,d,e in zip(hi,lo,c,v)):
        raise ValueError('invalid bars')
    # A pivot is known only after three subsequent completed sessions.
    lows=[i for i in range(3,len(h)-3) if lo[i]==min(lo[i-3:i+4]) and lo[i-3:i+4].count(lo[i])==1]
    highs=[i for i in range(3,len(h)-3) if hi[i]==max(hi[i-3:i+4]) and hi[i-3:i+4].count(hi[i])==1]
    close=c[-1]; out=[]
    def unit(x): return min(1.0,max(0.0,float(x)))
    def quality(*parts): return round(25*sum(unit(x) for x in parts)/len(parts),2)
    def add(kind,side,anchor,level,invalid,geometry):
        if level<=0 or invalid<=0: return
        gap=(level-close)/level if side=='long' else (close-level)/level
        if not 0<=gap<=.06: return
        if (side=='long' and not invalid<close<=level) or (side=='short' and not level<=close<invalid): return
        out.append(dict(pattern=kind,side=side,anchor=str(h.index[anchor].date()),
                        trigger=level,invalidation=invalid,gap=gap,geometry_research=geometry,decision='diagnostic_only'))
    for pivots,side in [(lows,'long'),(highs,'short')]:
        vals=lo if side=='long' else hi
        opposite=hi if side=='long' else lo
        if len(pivots)>=2:
            a,b=pivots[-2:]
            if 8<=b-a<=50 and len(h)-1-b<=25 and abs(vals[a]/vals[b]-1)<=.035:
                level=(max if side=='long' else min)(opposite[a+1:b])
                depth=(level/min(vals[a],vals[b])-1) if side=='long' else (max(vals[a],vals[b])/level-1)
                if depth>=.05:
                    add('double_bottom' if side=='long' else 'double_top',side,b,level,(min if side=='long' else max)(vals[a],vals[b]),quality(1-abs(vals[a]/vals[b]-1)/.035,depth/.15,1-abs(b-a-25)/33))
        if len(pivots)>=3:
            a,b,d=pivots[-3:]
            if 5<=b-a<=40 and 5<=d-b<=40 and len(h)-1-d<=25 and abs(vals[a]/vals[d]-1)<=.05:
                head=vals[b]
                deep=head<min(vals[a],vals[d])*.97 if side=='long' else head>max(vals[a],vals[d])*1.03
                if deep:
                    x=(max if side=='long' else min)(opposite[a+1:b]); y=(max if side=='long' else min)(opposite[b+1:d])
                    if abs(x/y-1)<=.04:
                        add('inverse_head_shoulders' if side=='long' else 'head_shoulders',side,d,(x+y)/2,vals[d],quality(1-abs(vals[a]/vals[d]-1)/.05,1-abs(x/y-1)/.04,min(b-a,d-b)/max(b-a,d-b)))
    # Converging boundaries fitted to confirmed pivots only.
    import statistics
    def line(points,values):
        xbar=statistics.mean(points); ybar=statistics.mean(values)
        den=sum((x-xbar)**2 for x in points)
        if not den: raise ValueError('degenerate pivot line')
        slope=sum((x-xbar)*(y-ybar) for x,y in zip(points,values))/den
        return slope,ybar-slope*xbar
    recent_h=[i for i in highs if i>=len(h)-45][-4:]
    recent_l=[i for i in lows if i>=len(h)-45][-4:]
    if len(recent_h)>=3 and len(recent_l)>=3:
        uh,ub=line(recent_h,[hi[i] for i in recent_h])
        ll,lb=line(recent_l,[lo[i] for i in recent_l])
        n=len(h)-1; start=max(recent_h[0],recent_l[0])
        upper=uh*n+ub; lower=ll*n+lb
        width=upper-lower; old_width=(uh-ll)*start+ub-lb
        fit=max(abs(hi[i]-(uh*i+ub)) for i in recent_h)+max(abs(lo[i]-(ll*i+lb)) for i in recent_l)
        if 0<width<=.75*old_width and fit<=.03*close and lower<close<upper:
            flat=.0005*close
            if uh < -flat and ll > flat: kind='symmetrical_triangle'
            elif abs(uh)<=flat and ll>flat: kind='ascending_triangle'
            elif uh < -flat and abs(ll)<=flat: kind='descending_triangle'
            elif uh< -flat and ll< -flat: kind='falling_wedge'
            elif uh>flat and ll>flat: kind='rising_wedge'
            else: kind=None
            if kind in ('symmetrical_triangle','ascending_triangle','falling_wedge'):
                add(kind,'long',max(recent_h[-1],recent_l[-1]),upper,lower,quality(1-width/old_width,1-fit/(.03*close),min(len(recent_h),len(recent_l))/4))
            if kind in ('symmetrical_triangle','descending_triangle','rising_wedge'):
                add(kind,'short',max(recent_h[-1],recent_l[-1]),lower,upper,quality(1-width/old_width,1-fit/(.03*close),min(len(recent_h),len(recent_l))/4))
    # Flag: directional impulse followed by shallow, contracting countertrend.
    for side in ('long','short'):
        sign=1 if side=='long' else -1
        pole_start=len(c)-26; pole_end=len(c)-11
        impulse=sign*(c[pole_end]/c[pole_start]-1)
        flag=c[pole_end+1:]
        pullback=sign*(flag[-1]/c[pole_end]-1)
        pole_range=max(hi[pole_start:pole_end+1])-min(lo[pole_start:pole_end+1])
        flag_range=max(hi[pole_end+1:])-min(lo[pole_end+1:])
        retrace=(c[pole_end]-min(lo[pole_end+1:])) if side=='long' else (max(hi[pole_end+1:])-c[pole_end])
        if impulse>=.10 and -.08<=pullback<=0 and 0<=retrace<=.5*pole_range and flag_range<=.65*pole_range:
            if statistics.mean(v[pole_end+1:])<=.8*statistics.mean(v[pole_start:pole_end+1]):
                level=max(hi[pole_end:]) if side=='long' else min(lo[pole_end:])
                invalid=min(lo[pole_end+1:]) if side=='long' else max(hi[pole_end+1:])
                add('bull_flag' if side=='long' else 'bear_flag',side,pole_end,level,invalid,quality(impulse/.25,1-retrace/pole_range,1-flag_range/pole_range))
    # Cup with handle: separated rims, depth, rounded recovery, shallow handle.
    n=len(c); left=max(range(n-90,n-45),key=lambda i:hi[i]) if n>=90 else None
    if left is not None:
        right=max(range(n-20,n-5),key=lambda i:hi[i])
        bottom=min(range(left+1,right),key=lambda i:lo[i])
        rim=(hi[left]+hi[right])/2
        depth=(rim-lo[bottom])/rim
        handle_low=min(lo[right+1:])
        if (right-left>=35 and bottom-left>=10 and right-bottom>=10
                and abs(hi[left]/hi[right]-1)<=.06 and .12<=depth<=.35
                and handle_low>=rim-(rim-lo[bottom])*.35
                and len(c)-1-right>=5):
            mid=(lo[bottom]+rim)/2
            if sum(z<=mid for z in lo[left:right])>=8:
                add('cup_handle','long',right,max(hi[left],hi[right]),handle_low,quality(1-abs(hi[left]/hi[right]-1)/.06,1-abs((bottom-left)/(right-left)-.5)*2,1-(rim-handle_low)/(rim-lo[bottom])))
    # Rounding: quadratic fit to 60 completed closes, with sustained curvature.
    import numpy as np
    y=np.asarray(c[-60:],dtype=float)/c[-60]
    x=np.linspace(-1,1,len(y))
    aa,bb,cc=np.polyfit(x,y,2)
    fit=aa*x*x+bb*x+cc
    denom=float(np.sum((y-y.mean())**2))
    r2=1-float(np.sum((y-fit)**2))/denom if denom>0 else 0
    vertex=-bb/(2*aa) if aa else 2
    if r2>=.75 and abs(vertex)<=.45 and abs(aa)>=.06:
        if aa>0 and c[-1]>c[-10]:
            add('rounding_bottom','long',len(c)-1,max(hi[-60:-45]),min(lo[-60:]),quality(r2,1-abs(vertex)/.45,abs(aa)/.2))
        elif aa<0 and c[-1]<c[-10]:
            add('rounding_top','short',len(c)-1,min(lo[-60:-45]),max(hi[-60:]),quality(r2,1-abs(vertex)/.45,abs(aa)/.2))
    # Project moving-average convergence using only the latest completed bars.
    # 50/200 is calculated from the original history, not the 120-bar swing window.
    full=frame.copy()
    full.index=idx.normalize()
    closes=full.sort_index().loc[:pd.Timestamp(asof),'Close'].dropna()
    if len(closes)>=205 and closes.map(math.isfinite).all() and (closes>0).all():
        for short,long in ((25,75),(50,200)):
            spread=closes.rolling(short).mean()-closes.rolling(long).mean()
            now=float(spread.iloc[-1]); velocity=float((spread.iloc[-1]-spread.iloc[-6])/5)
            if velocity and now*velocity<0:
                eta=-now/velocity
                if 1<=eta<=10:
                    out.append(dict(pattern='gc_forecast' if velocity>0 else 'dc_forecast',
                                    side='long' if velocity>0 else 'short',
                                    ma_pair=f'{short}/{long}',eta_sessions=eta,
                                    spread=now,geometry_research=quality(1-eta/11,abs(velocity)*10/abs(now)),decision='diagnostic_only'))
    return out
