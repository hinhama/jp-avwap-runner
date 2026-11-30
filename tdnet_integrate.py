import csv,json,re,os
from pathlib import Path
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urljoin,urlsplit
from collections import Counter
import requests
from bs4 import BeautifulSoup
BASE='https://www.release.tdnet.info/inbs/'
def url(s):
    u=urlsplit(s.split('rd.php?',1)[-1]); return u.path if u.scheme=='https' and u.hostname=='www.release.tdnet.info' and re.fullmatch(r'/inbs/\d+\.pdf',u.path) else ''
def read(p):
    with open(p,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(p,rows,fields):
    with open(p,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def parse(html):
    out=[]
    for tr in BeautifulSoup(html,'html.parser').select('tr'):
        t=tr.select('td'); a=tr.select_one('a[href]')
        if len(t)<4 or not a:continue
        tm=t[0].get_text(strip=True); code=t[1].get_text(strip=True); title=a.get_text(strip=True); path=url(urljoin(BASE,a['href']))
        if re.fullmatch(r'\d{2}:\d{2}',tm) and re.fullmatch(r'[0-9A-Z]{4}0',code) and path and '決算短信' in title and not re.search('訂正|修正|補足|説明資料|サマリー',title):out.append((code[:4],path,tm))
    return out
def main():
    rows=read('verified.csv'); today=datetime.now(ZoneInfo('Asia/Tokyo')).date(); index={}; errors={}; session=requests.Session()
    for d in sorted({r['disclosure_date'] for r in rows if r['verification']=='E2'}):
        if not 0<=(today-date.fromisoformat(d)).days<=31:continue
        seen=set()
        for i in range(1,51):
            try:
                resp=session.get(BASE+f'I_list_{i:03}_{d.replace("-","")}.html',timeout=15)
                if resp.status_code==404:break
                resp.raise_for_status(); resp.encoding=resp.apparent_encoding
                entries=parse(resp.text)
                if not entries or tuple(entries) in seen:break
                seen.add(tuple(entries))
                for c,p,t in entries:index.setdefault((d,c,p),set()).add(t)
            except Exception as e:errors[d]=str(e)[:150];break
    dest=Path('data/tdnet');dest.mkdir(parents=True,exist_ok=True)
    fields=['code','disclosure_date','source_url','pdf_sha256','verification','official_time','event_grade','reason']
    for r in rows:
        times=index.get((r['disclosure_date'],r['code'],url(r['source_url'])),set())
        r['official_time']=next(iter(times)) if len(times)==1 else ''
        r['event_grade']='E1_EVENT' if r['verification']=='E2' and r['official_time'] else r['verification']
    write(dest/'verification.csv',rows,fields)
    lookup={r['code']:r for r in rows}; av=read('public-data/data/avwap_market_latest.csv'); joined=[]
    for a in av:
        r=lookup.get(a['code'],{}); match=bool(r and url(r['source_url']) and url(r['source_url'])==url(a.get('e_source_url','')) and r['disclosure_date']==a.get('e_announcement_date'))
        joined.append(dict(code=a['code'],price_date=a.get('price_date'),e_anchor=a.get('e_anchor'),event_grade=r.get('event_grade') if match else 'UNMATCHED',official_time=r.get('official_time') if match else '',e_gap_pct=a.get('e_gap_pct'),decision='watch_only'))
    write(dest/'avwap_verification.csv',joined,['code','price_date','e_anchor','event_grade','official_time','e_gap_pct','decision'])
    ep=Path('data/ep/ep_watchlist.csv'); j={r['code']:r for r in joined}; out=[]
    if ep.exists():
        for r in read(ep):
            a=j.get(r['code'],{}); match=bool(a and r.get('price_date') and r['price_date']==a['price_date'] and r.get('e_anchor')==a['e_anchor']);out.append(dict(code=r['code'],price_date=r.get('price_date',''),event_grade=a.get('event_grade') if match else 'UNMATCHED',decision='watch_only'))
    write(dest/'ep_verification.csv',out,['code','price_date','event_grade','decision'])
    (dest/'index.json').write_text(json.dumps(dict(asof_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),run_id=os.getenv('GITHUB_RUN_ID'),counts=dict(Counter(r['event_grade'] for r in rows)),avwap_counts=dict(Counter(r['event_grade'] for r in joined)),ep_counts=dict(Counter(r['event_grade'] for r in out)),price_dates=sorted({r['price_date'] or '' for r in joined}),price_date_counts=dict(Counter(r['price_date'] or '' for r in joined)),ep_source_present=ep.exists(),official_errors=errors,notes='E1_EVENT verifies listed event only, not latest release or trade eligibility. Existing anchors unchanged.'),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
