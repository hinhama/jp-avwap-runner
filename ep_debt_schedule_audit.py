"""Reconcile issuer debt schedules and balance sheets without grading stocks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
from urllib.parse import urlparse
from urllib.request import urlopen

TOKEN = r"(?:[0-9][0-9,]*|[−―–—-])"
AMOUNTS = re.compile(rf"^\s*({TOKEN})\s+({TOKEN})(?:\s|$)")
NAMES = {
    "短期借入金": "short_borrowing",
    "1年以内に返済予定の長期借入金": "current_long_borrowing",
    "一年以内返済予定の長期借入金": "current_long_borrowing",
    "1年内返済予定の長期借入金": "current_long_borrowing",
    "長期借入金": "long_borrowing",
    "一年以内返済予定のリース債務": "current_lease",
    "預り保証金": "interest_bearing_deposits",
}
DASHES = {"−","―","–","—","-"}
CURRENTLY_TRACKED = {"short_borrowing","current_long_borrowing","long_borrowing","current_lease","long_lease"}
MAX = 10_000_000

def source_unit(text):
    units = set(re.findall(r"\((?:単位\s*:\s*)?(百万円|千円)\)",text))
    if len(units)!=1:
        raise ValueError("missing or mixed debt units")
    return 1_000_000 if "百万円" in units else 1_000

def amounts(rest):
    # Inline note reference markers do not belong to the monetary columns.
    m = AMOUNTS.match(re.sub(r"※\s*\d*", "", rest))
    if m is None:
        return None
    return tuple(0 if x in DASHES else int(x.replace(",","")) for x in m.groups())

def schedule(pages):
    found = [(i,p) for i,p in enumerate(pages,1) if "【借入金等明細表】" in p]
    if len(found)!=1:
        raise ValueError("borrowing schedule is not unique")
    i,page = found[0]
    section=page.split("【借入金等明細表】",1)[1].split("(注)",1)[0]
    if not all(x in section for x in ("当期首残高","当期末残高")):
        raise ValueError("missing schedule column identification")
    scale=source_unit(section)
    rows={}
    pending=None
    for line in section.splitlines():
        line=line.strip()
        if not line:
            continue
        if pending is not None:
            val=amounts(line)
            if val is None:
                raise ValueError("missing continuation for "+pending)
            key=pending
            pending=None
        else:
            key=None
            val=None
            for label in sorted(NAMES|{"リース債務":None,"その他有利子負債":None,"合計":None},key=len,reverse=True):
                if line.startswith(label):
                    key={"リース債務":"long_lease","合計":"reported_total","その他有利子負債":"other_interest_bearing_debt"}.get(label,NAMES.get(label))
                    rest=line[len(label):].split(")",1)[-1] if line[len(label):].startswith("(") else line[len(label):]
                    val=amounts(rest)
                    break
            if key is None:
                continue
            if val is None:
                if key=="other_interest_bearing_debt":
                    # Some schedules introduce a subsection before named items.
                    continue
                pending=key
                continue
        if key in rows:
            raise ValueError("duplicate schedule line: "+key)
        rows[key]=[x*scale for x in val]
        if key=="reported_total":
            break
    if "reported_total" not in rows or "short_borrowing" not in rows:
        raise ValueError("missing reported total or short borrowing")
    total=rows.pop("reported_total")
    itemized=[sum(a[j] for a in rows.values()) for j in (0,1)]
    known=[sum(a[j] for k,a in rows.items() if k in CURRENTLY_TRACKED) for j in (0,1)]
    return dict(page=i,unit_yen=scale,reported_schedule_total_yen=total,components_yen=rows,
                difference_schedule_minus_items_yen=[t-y for t,y in zip(total,itemized)],
                difference_schedule_minus_tracked_categories_yen=[t-y for t,y in zip(total,known)])

def interim(pages,year):
    found=[]
    for i,p in enumerate(pages,1):
        if "短期借入金" not in p or "固定負債" not in p or "流動負債" not in p:
            continue
        date_cols=[tuple(map(int,x)) for x in re.findall(r"(\d{4})年\s*(\d+)月\s*(\d+)日",p)]
        if date_cols[:2]==[(year,3,31),(year,9,30)]:
            found.append((i,p))
    if len(found)!=1:
        raise ValueError("interim balance page/date columns not unique")
    i,p=found[0]
    scale=source_unit(p)
    scope=None
    rows={}
    for line in p.splitlines():
        line=line.strip()
        if line in ("流動負債","固定負債"):
            scope=line
            continue
        if line.startswith(("固定負債合計","流動負債合計","負債合計")):
            scope=None
        if scope is None:
            continue
        for label in sorted(NAMES|{"リース債務":None},key=len,reverse=True):
            if line.startswith(label):
                key=NAMES.get(label) or ("current_lease" if scope=="流動負債" else "long_lease")
                val=amounts(line[len(label):])
                if val is None or key in rows:
                    raise ValueError("ambiguous interim debt line: "+key)
                rows[key]=[v*scale for v in val]
                break
    if "short_borrowing" not in rows:
        raise ValueError("missing interim short borrowing")
    return dict(page=i,unit_yen=scale,components_yen=rows,
                visible_components_sum_yen=[sum(r[j] for r in rows.values()) for j in (0,1)],
                full_debt_total_verified=False)

def extract(pdf,year,annual):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"original.pdf"
        path.write_bytes(pdf)
        raw=subprocess.check_output(["pdftotext","-layout",str(path),"-"], encoding="utf-8",timeout=25)
    pages=[unicodedata.normalize("NFKC",p) for p in raw.split("\f")]
    return schedule(pages) if annual else interim(pages,year)

def fetch(url):
    if urlparse(url).netloc!="contents.xj-storage.jp" or urlparse(url).scheme!="https":
        raise ValueError("unexpected issuer filing host")
    with urlopen(url,timeout=25) as r:
        if r.url!=url: raise ValueError("unexpected PDF redirect")
        return r.read(MAX+1)

def build(sources,local=None):
    out={}
    for doc,index in sources.items():
        annual=index["title"].startswith("有価証券報告書")
        if not annual and not index["title"].startswith("半期報告書"):
            raise ValueError("source title outside annual/interim reports")
        year=int(index["published"][:4])
        raw=(local/(doc+".pdf")).read_bytes() if local else fetch(index["url"])
        digest=sha256(raw).hexdigest()
        if len(raw)>MAX or index["sha256"]!=digest:
            raise ValueError("unexpected PDF size or digest: "+doc)
        row=dict(index,sha256=digest,doc_id=doc)
        row.update(extract(raw,year,annual))
        row["periods"]=[f"{year-1}-03-31",f"{year}-03-31"] if annual else [f"{year}-03-31",f"{year}-09-30"]
        company=out.setdefault(index["code"],{"annual":[],"interim":[]})
        company["annual" if annual else "interim"].append(row)
    if not out:
        raise ValueError("no original-source filings")
    for company in out.values():
        for w in ("annual","interim"):
            company[w].sort(key=lambda r:r["periods"][-1])
        annual=company["annual"]
        if len(annual)!=5 or len(company["interim"])!=3:
            raise ValueError("expected five annual and three interim reports per company")
        year_ends={r["periods"][1] for r in annual}
        if len(year_ends)!=5 or any(r["periods"][0] not in year_ends for r in company["interim"]):
            raise ValueError("duplicate or mismatched period coverage")
        checks=[a["reported_schedule_total_yen"][1]==b["reported_schedule_total_yen"][0] and a["periods"][1]==b["periods"][0] for a,b in zip(annual,annual[1:])]
        company["annual_reported_carry_matches"]=checks
        published={r["periods"][1]:r["reported_schedule_total_yen"][1] for r in annual}
        for r in company["interim"]:
            r["march_schedule_total_minus_visible_components_yen"] = (
                published[r["periods"][0]] - r["visible_components_sum_yen"][0])
    return dict(version="EP_DEBT_SCHEDULE_RESEARCH_V1",asof="2026-12-07",
                official_pass_count=None,notes=["Annual totals are the issuer's disclosed borrowing-schedule totals at published precision.",
                     "Interim component sums are not proof of total debt. Missing categories are not inferred zero.",
                     "Sighted issuer schedule differences are not automatically reconciled into EP calculation inputs."],rows=out)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--local-pdf-dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    sources=json.loads(a.sources.read_text(encoding="utf-8"))
    v=build(sources,a.local_pdf_dir)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("annual filings:",sum(len(x["annual"]) for x in v["rows"].values()),
          "| interim filings:",sum(len(x["interim"]) for x in v["rows"].values()),
          "| formal promotion: none")

if __name__=="__main__":main()
