"""Compare published debt-schedule totals with the archived EP candidate input."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
from urllib.request import urlopen

BASE="https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/"
MAX=18_000_000
MARKER=re.compile(r"【\s*借入金等明細表\s*】")
BOND_MARKER=re.compile(r"【\s*社債明細表\s*】")
SCOPE=re.compile(r"【\s*(連結附属明細表|附属明細表)\s*】")
# This dated audited amendment is already reconciled in the repository.
AMENDMENTS={("9368","2026-03-31"):("S100ZARO","130bd63d476327a2b5a3aeaef31aece0dc70a60bd8d5981ed5c459d02c034471")}
AMOUNT=r"(?:[0-9][0-9,]*|[-−―])"


class AuditIssue(ValueError):
    pass


def normal(s):
    return unicodedata.normalize("NFKC",s)


def covers(raw, edinet, period):
    source=normal(raw).split("\f",1)[0]
    d=date.fromisoformat(period)
    ending=rf"至\s*{d.year}年\s*{d.month}月\s*{d.day}日"
    if not re.fullmatch(r"E[0-9]{5}",edinet) or edinet not in source or "有価証券報告書" not in source or not re.search(ending,source):
        raise AuditIssue("FILING_IDENTITY_OR_PERIOD_UNCONFIRMED")


def extract_schedule(raw):
    s=normal(raw)
    all_matches=list(MARKER.finditer(s))
    filtered=[]
    for m in all_matches:
        # The nearest marked enclosing schedule must be consolidated. Ignore
        # TOC matches and individual-company schedules.
        enclosing=list(SCOPE.finditer(s,0,m.start()))
        if not enclosing or enclosing[-1][1]!="連結附属明細表":continue
        after=s[m.end():]
        section=re.split(r"【|\(注\s*\)",after,maxsplit=1)[0]
        if "当期末残高" in section and "当期首残高" in section:
            filtered.append((m,section))
    if len(filtered)!=1:
        raise AuditIssue("NO_UNIQUE_CONSOLIDATED_SCHEDULE")
    m,sec=filtered[0]
    head=re.split(r"短期借入|長期借入|リース債務|その他有利子負債",sec,maxsplit=1)[0]
    units=set(re.findall(r"\(\s*(百万円|千円|円)\s*\)",head))
    if len(units)!=1:
        raise AuditIssue("UNCONFIRMED_SCHEDULE_UNIT")
    scale={"百万円":1_000_000,"千円":1000,"円":1}[next(iter(units))]
    totals=re.findall(rf"(?m)^\s*(?:合\s*計|計)[ \t]+({AMOUNT})[ \t]+({AMOUNT})(?:[ \t]+.*)?$",sec)
    if len(totals)!=1:
        raise AuditIssue("NO_UNIQUE_SCHEDULE_TOTAL")
    def money(v):return 0 if v in {"-","−","―"} else int(v.replace(",",""))*scale
    start,end=(money(v) for v in totals[0])
    return dict(pdf_start_page=s[:m.start()].count("\f")+1,unit_yen=scale,opening_schedule_yen=start,
                closing_schedule_yen=end,interest_item_labels=[x for x in
                   ("割賦未払金","預り保証金","その他有利子負債","コマーシャル・ペーパー","社債") if x in sec])


def extract_bond_schedule(raw, borrowing):
    """Return separate consolidated bonds only when scope/amounts are unambiguous."""
    s=normal(raw)
    scoped=[]
    for m in BOND_MARKER.finditer(s):
        enclosing=list(SCOPE.finditer(s,0,m.start()))
        if not enclosing or enclosing[-1][1]!="連結附属明細表":
            continue
        section=re.split(r"【|\(注\s*\)",s[m.end():],maxsplit=1)[0]
        scoped.append((m,section))
    if len(scoped)!=1:
        return {"bond_scope":"NO_UNIQUE_CONSOLIDATED_BOND_SCHEDULE"}
    m,section=scoped[0]
    page=s[:m.start()].count("\f")+1
    if re.fullmatch(r"\s*該当事項はありません[。.]?\s*",section):
        return {"bond_scope":"EXPLICIT_NO_SEPARATE_BONDS","bond_pdf_page":page,
                "closing_separate_bonds_yen":0}
    if "社債" in borrowing["interest_item_labels"]:
        return {"bond_scope":"POTENTIAL_DOUBLE_COUNT","bond_pdf_page":page}
    if not all(x in section for x in ("当期首残高","当期末残高")):
        return {"bond_scope":"BOND_COLUMNS_UNCONFIRMED","bond_pdf_page":page}
    head=re.split(r"(?m)^\s*(?:合\s*計|計)[ \t]+",section,maxsplit=1)[0]
    units=set(re.findall(r"\(\s*(百万円|千円|円)\s*\)",head))
    if len(units)!=1:
        return {"bond_scope":"BOND_UNIT_UNCONFIRMED","bond_pdf_page":page}
    total=re.findall(r"(?m)^\s*(?:合\s*計|計)[ \t]+(?:[-−―][ \t]+){0,4}"
                     r"([0-9][0-9,]*)[ \t]+([0-9][0-9,]*)(?:[ \t]+[-−―]){0,6}[ \t]*$",section)
    if len(total)!=1:
        # A matured issue can have a numeric opening balance and an explicit
        # dash for its closing balance. Do not infer the dash's column from
        # token order: metadata and coupon also use dashes.
        headers=[l for l in section.splitlines() if all(x in l for x in ("当期首残高","当期末残高"))]
        rows=[l for l in section.splitlines() if re.match(r"^\s*(?:合\s*計|計)[ \t]+",l)]
        if len(headers)==1 and len(rows)==1:
            h,line=headers[0],rows[0]
            def width(t):
                return sum(2 if unicodedata.east_asian_width(x) in ("F","W") else 1 for x in t)
            col0=width(h[:h.index("当期首残高")])
            col1=width(h[:h.index("当期末残高")])
            span=width("当期末残高")
            tokens=list(re.finditer(r"\S+",line))
            nums=[x for x in tokens if re.fullmatch(r"[0-9][0-9,]*",x[0])]
            close=[x for x in tokens if col1<=width(line[:x.start()])<col1+span]
            if (col0 < col1 and len(nums)==1 and len(close)==1 and close[0][0] in ("-","−","―")
                    and col0<=width(line[:nums[0].start()])<width(line[:nums[0].end()])<=col1):
                total=[(nums[0][0],"0")]
    if len(total)!=1:
        return {"bond_scope":"BOND_TOTAL_UNCONFIRMED","bond_pdf_page":page}
    scale={"百万円":1_000_000,"千円":1000,"円":1}[next(iter(units))]
    start,end=[int(v.replace(",",""))*scale for v in total[0]]
    return {"bond_scope":"SEPARATE_BONDS_ADDED","bond_pdf_page":page,
            "bond_unit_yen":scale,"opening_separate_bonds_yen":start,"closing_separate_bonds_yen":end}


def compare(candidate, total, unit):
    if not isinstance(candidate,(int,float)) or isinstance(candidate,bool) or not math.isfinite(candidate) or candidate<0:
        return "ARCHIVED_DEBT_UNAVAILABLE",None
    gap=total-candidate
    # Triage tolerance only: eight existing component buckets can be rounded
    # independently in the report. It is not an accounting or grading threshold.
    limit=8*unit
    return ("SCHEDULE_ABOVE_ARCHIVED" if gap>limit else "SCHEDULE_BELOW_ARCHIVED" if gap< -limit
            else "WITHIN_PUBLISHED_PRECISION_TOLERANCE"),gap


def fetch(doc,local):
    url=BASE+doc+".pdf"
    if local:
        return (local/(doc+".pdf")).read_bytes()
    with urlopen(url,timeout=22) as resp:
        if resp.url!=url:raise AuditIssue("UNEXPECTED_SOURCE_REDIRECT")
        return resp.read(MAX+1)


def decode(data):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"filing.pdf"
        f.write_bytes(data)
        return subprocess.check_output(["pdftotext","-layout",str(f),"-"],encoding="utf-8",timeout=25)


def audit_one(code,archived,local):
    rep=archived["report"]
    period=rep["periodEnd"]
    original=rep["docID"]
    amended=AMENDMENTS.get((code,period))
    doc,pin=amended or (original,None)
    row=dict(code=code, fiscal_period=period, source_doc_id=doc, archived_doc_id=original,
             source_url=BASE+doc+".pdf", known_amendment=bool(amended),
             archived_debt_yen=archived["current"].get("debt_candidate"))
    if (rep.get("secCode") or "")[:4]!=code or not re.fullmatch(r"S100[0-9A-Z]{4}",doc):
        return row|{"status":"ARCHIVE_IDENTITY_UNCONFIRMED"}
    try:
        data=fetch(doc,local)
        digest=sha256(data).hexdigest()
        row["source_sha256"]=digest
        if len(data)>MAX or not data.startswith(b"%PDF") or (pin and pin!=digest):
            raise AuditIssue("SOURCE_PDF_OR_HASH_UNCONFIRMED")
        body=decode(data)
        covers(body,rep["edinetCode"],period)
        evidence=extract_schedule(body)
        status,gap=compare(row["archived_debt_yen"],evidence["closing_schedule_yen"],evidence["unit_yen"])
        bonds=extract_bond_schedule(body,evidence)
        adj={}
        if "closing_separate_bonds_yen" in bonds:
            basis=evidence["closing_schedule_yen"]+bonds["closing_separate_bonds_yen"]
            normalized,delta=compare(row["archived_debt_yen"],basis,max(evidence["unit_yen"],bonds.get("bond_unit_yen",1)))
            adj={"aligned_closing_schedule_yen":basis,"aligned_gap_yen":delta,"aligned_status":normalized}
        return row|evidence|bonds|adj|{"gap_yen":gap,"status":status}
    except AuditIssue as exc:
        return row|{"status":str(exc)}
    except (OSError,ValueError,subprocess.SubprocessError,KeyError):
        return row|{"status":"SOURCE_OR_PDF_UNAVAILABLE"}


def build(history,formal,local):
    if history["asof"]!=formal["asof"]:
        raise ValueError("archive date mismatch")
    by={r["code"]:r for r in history["rows"]}
    codes=sorted(r["code"] for r in formal["rows"])
    if len(set(codes))!=len(codes) or not codes or not set(codes)<=by.keys():
        raise ValueError("cohort mismatch")
    def process(code):
        h=by[code]["history"]
        if not h:return {"code":code,"status":"NO_ARCHIVED_ANNUAL_FILING"}
        return audit_one(code,h[-1],local)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(process,codes))
    return dict(version="EP_COHORT_DEBT_AUDIT_V2",asof=formal["asof"],attempted=len(rows),counts=dict(Counter(r["status"] for r in rows)),
                bond_scope_counts=dict(Counter(r.get("bond_scope","BORROWING_BASIS_UNAVAILABLE") for r in rows)),
                aligned_counts=dict(Counter(r.get("aligned_status","NOT_ALIGNED") for r in rows)),
                official_pass_count=None,rows=rows,limitations=[
                "One annual filing per detailed candidate; not a full five-year or interim verification.",
                "Archive document versions are used except explicitly pinned known amendments.",
                "Bonds are added only from an unambiguous separate consolidated total, when the borrowing schedule does not mention bonds.",
                "A gap is an audit lead, not proof of the cause or a change to any grade."])


def main():
    p=ArgumentParser()
    for k in ("history","formal","output"):
        p.add_argument(k,type=Path)
    p.add_argument("--local-pdf-dir",type=Path)
    a=p.parse_args()
    out=build(*(json.loads(p.read_text(encoding="utf-8")) for p in (a.history,a.formal)),a.local_pdf_dir)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Cohort audit",json.dumps(out["counts"],sort_keys=True))
    print("Bond scope",json.dumps(out["bond_scope_counts"],sort_keys=True))
    print("Aligned audit",json.dumps(out["aligned_counts"],sort_keys=True))
    for row in sorted(out["rows"],key=lambda x:abs(x.get("gap_yen") or 0),reverse=True):
        if row["status"] in ("SCHEDULE_ABOVE_ARCHIVED","SCHEDULE_BELOW_ARCHIVED"):
            print("Difference",row["code"],row["gap_yen"],"bond_scope",row.get("bond_scope"),
                  "bonds_yen",row.get("closing_separate_bonds_yen"),"aligned_gap_yen",row.get("aligned_gap_yen"),
                  "labels",row.get("interest_item_labels"))
    for row in out["rows"]:
        if row.get("closing_separate_bonds_yen",0)>0 and row.get("status")=="WITHIN_PUBLISHED_PRECISION_TOLERANCE" and row.get("aligned_status")!="WITHIN_PUBLISHED_PRECISION_TOLERANCE":
            print("New scope difference",row["code"],row["aligned_gap_yen"])
    if not any("closing_schedule_yen" in row for row in out["rows"]):
        raise SystemExit("no comparable consolidated schedule")


if __name__=="__main__":
    main()
