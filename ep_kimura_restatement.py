"""Rebuild 9368 annual EP from the five October 2026 EDINET amendments."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
from urllib.request import urlopen

# doc_id, PDF page indices for balance, operating statement, cash flow, debt note.
SOURCES = {
    2022:("S100ZAQ1",(46,47,52,83),"d0b4e78ebeee7469eee43a191d6c6c89e96acb9b7f1a5f39c4fc635dfe6531aa"),
    2023:("S100ZAQB",(52,53,58,91),"085c5f396c824058cd492fc831a8558ae7e86bac8d7ffdaede7bc9f71464dcc2"),
    2024:("S100ZAQT",(54,55,60,93),"684c86167e19d2e41d30ff69dd889b09ce074bf9a151f4ed83c2c1ae0020be13"),
    2025:("S100ZAR8",(56,57,62,95),"ef63367a5798e9c57df5f57d4184e97cd0406913552c8f2809f031441abf27c7"),
    2026:("S100ZARO",(63,64,69,101),"130bd63d476327a2b5a3aeaef31aece0dc70a60bd8d5981ed5c459d02c034471"),
}
PDF_BASE="https://disclosure2dl.edinet-fsa.go.jp/searchdocument/pdf/"
NOTE="【借入金等明細表】"
MAX=10_000_000

def integers(text,label):
    token=r"(?:△?[0-9][0-9,]*|[-−―])"
    pattern=rf"(?m)^\s*{re.escape(label)}[ \t]+(?:※[0-9]*[ \t]+)?({token})[ \t]+(?:※[0-9]*[ \t]+)?({token})(?:[ \t]+.*)?$"
    match=re.findall(pattern,text)
    if len(match)!=1:
        raise ValueError("financial line missing or duplicated: "+label)
    return tuple(0 if x in {"-","−","―"} else int(x.replace("△","-").replace(",","")) for x in match[0])

def parse_pages(year,pages):
    b,p,c,d=map(lambda x:unicodedata.normalize("NFKC",x),pages)
    date_cols=re.findall(r"(\d{4})年\s*3月\s*31日",b)
    if date_cols[:2]!=[str(year-1),str(year)] or not all("百万円" in x for x in (b,p,c)) or NOTE not in d:
        raise ValueError("statement dates, unit or debt schedule do not match")
    ds=d.split(NOTE,1)[1].split("(注)",1)[0]
    if not all(w in ds for w in ("当期首残高","当期末残高","百万円","割賦未払金")):
        raise ValueError("debt note section or scope does not match")
    total=integers(ds,"合計")
    assets=integers(b,"純資産合計")
    minority=integers(b,"非支配株主持分")
    cash=integers(c,"現金及び現金同等物の期末残高")
    op=integers(p,"営業利益")[1]
    # Some brief balance-sheet items are rounded independently. The schedule total
    # is taken as disclosed rather than re-summing the rounded components.
    if min(*total,*assets,*cash)<0 or any(x<y for x,y in zip(assets,minority)):
        raise ValueError("invalid balance amounts")
    leases=re.findall(r"(?m)^\s*リース債務\s+([-−―0-9,]+)\s+([-−―0-9,]+)\s*$",b)
    if len(leases)!=2:raise ValueError("missing/duplicated current or noncurrent lease")
    def val(x):return 0 if x in ("-","−","―") else int(x.replace(",",""))
    borrow=tuple(sum(integers(b,l)[j] for l in ("短期借入金","1年内返済予定の長期借入金","長期借入金"))+
                 sum(val(l[j]) for l in leases) for j in (0,1))
    current_installment=integers(ds,"1年以内に返済予定の割賦未払金")
    long_installment_row=re.findall(r"(?m)^\s*割賦未払金\(1年以内に返済予定のものを除[^\n]*\n([ \t]+[0-9,]+[ \t]+[0-9,]+[^\n]*)",ds)
    if len(long_installment_row)!=1:
        raise ValueError("noncurrent installment note not unique")
    long_installment=integers("Long "+long_installment_row[0].strip(),"Long")
    installment=tuple(current_installment[j]+long_installment[j] for j in (0,1))
    # 7 component rows are independently rounded down to million yen.
    if any(not 0<=total[j]-borrow[j]-installment[j]<=7 for j in (0,1)):
        raise ValueError("debt schedule component reconciliation exceeds rounding")
    out=[dict(parent_equity_million=assets[i]-minority[i],debt_schedule_total_million=total[i],
              visible_borrowing_and_lease_million=borrow[i],installment_payable_million=installment[i],cash_equivalents_million=cash[i])
         for i in (0,1)]
    return out,op

def open_extract(doc, page_numbers, expected_hash, local_dir):
    url=PDF_BASE+doc+".pdf"
    if local_dir:
        pdf=(local_dir/(doc+".pdf")).read_bytes()
    else:
        with urlopen(url,timeout=24) as r:
            if r.url!=url:raise ValueError("unexpected filing redirect")
            pdf=r.read(MAX+1)
    if len(pdf)>MAX or sha256(pdf).hexdigest()!=expected_hash:
        raise ValueError("filing hash or size mismatch "+doc)
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"source.pdf"
        f.write_bytes(pdf)
        return [subprocess.check_output(["pdftotext","-layout","-f",str(n),"-l",str(n),str(f),"-"],
                                    text=True,encoding="utf-8",timeout=20) for n in page_numbers]

def evaluate(periods,rules):
    out=[]; prior=None
    for row in periods:
        a,b=row["balances"]
        if prior is not None and prior!=a:
            raise ValueError("opening and prior closing restated values differ")
        prior=b
        points=[i["parent_equity_million"]+i["debt_schedule_total_million"]-i["cash_equivalents_million"] for i in (a,b)]
        cap=sum(points)/2
        if min(points)<=0: raise ValueError("non-positive capital")
        nopat=(1-rules["tax_rate"])*row["operating_profit_million"]
        out.append(row|{"average_capital_million":cap,
            "ep_million":round(nopat-rules["wacc"]*cap,5),
            "ep_stress_million":round(nopat-rules["stress_wacc"]*cap,5)})
    ep=[x["ep_million"] for x in out]
    if len(ep)!=5: raise ValueError("expected five successive annual periods")
    return {"code":"9368","quality":"RESTATED_ANNUAL_RESEARCH_ONLY","official_pass":None,
            "positive_increasing_ep_five":min(ep)>0 and all(a<b for a,b in zip(ep,ep[1:])),
            "rows":out,"limitations":["Amounts shown at issuer PDF precision.","TTM not certified: interim installment-payable principal is not separately evidenced here."]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--local-pdf-dir",type=Path)
    p.add_argument("--rules",type=Path,default=Path("ep_hunter_rules_v1.json"))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    rules=json.loads(a.rules.read_text())
    if rules.get("version")!="EP_HUNTER_V1":raise ValueError("unsupported rule version")
    rows=[]
    for year,(doc,pages,digest) in SOURCES.items():
        b,op=parse_pages(year,open_extract(doc,pages,digest,a.local_pdf_dir))
        rows.append(dict(fiscal_year_end=f"{year}-03-31",doc_id=doc,
            source_url=PDF_BASE+doc+".pdf",pages=dict(zip(("balance","profit","cashflow","debt"),pages)),
            sha256=digest,balances=b,operating_profit_million=op))
    r=evaluate(rows,rules)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Annual restated EP (JPY million):", [x["ep_million"] for x in r["rows"]])
    print("Five positive increasing annual periods:",r["positive_increasing_ep_five"])
    print("Official promotion: none")

if __name__=="__main__":
    main()
