"""Read-only original-source spot checks. Never certifies a formal EP pass."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
from urllib.request import urlopen

FIXTURES = {
    "3153": dict(
        url="https://fs2.magicalir.net/tdnet/2026/3153/20261028558265.pdf",
        digest="289600a2cd335ef34b503c19eaf6e13524fdf9f5849fe031c63e0b9d4f6676f4",
        forecast=(82000, 8900, 9000, 6100, "288.60"),
        debt={"short_borrowing": (700_000_000, 700_000_000)},
    ),
    "4220": dict(
        url="https://www2.jpx.co.jp/disc/42200/140120261030560622.pdf",
        digest="afb4ea99076ecd6cfe3c3b01613e8869a66d929272241831480d4d563ba3d472",
        forecast=(145500, 15500, 15400, 10000, "221.04"),
        debt={
            "short_borrowing": (7_599_247_000, 7_807_361_000),
            "current_long_borrowing": (662_498_000, 687_510_000),
            "long_borrowing": (3_154_562_000, 3_639_261_000),
            "current_lease": (36_299_000, 30_274_000),
            "long_lease": (64_335_000, 62_232_000),
        },
    ),
}
LABELS = {
    "短期借入金": ("short_borrowing", "current"),
    "1年内返済予定の長期借入金": ("current_long_borrowing", "current"),
    "長期借入金": ("long_borrowing", "noncurrent"),
}
MAX_BYTES = 10_000_000


def nfkc(text):
    return unicodedata.normalize("NFKC", text)


def integer(text):
    return int(text.replace(",", ""))


def forecast(text):
    text = nfkc(text)
    heading = re.search(r"(?m)^\s*3\.\s*2027年\s*3月期の連結業績予想", text)
    if not heading:
        raise ValueError("missing consolidated FY2027 heading")
    region = text[heading.end():]
    if "百万円" not in region:
        raise ValueError("missing forecast unit")
    rows = re.findall(r"(?m)^\s*通期[ \t]+([^\n]+)$", region)
    if len(rows) != 1:
        raise ValueError("forecast row not unique")
    cols = rows[0].split()
    if len(cols) != 9 or not all(re.fullmatch(r"[0-9,]+", cols[i]) for i in (0,2,4,6)) or not re.fullmatch(r"\d+\.\d{2}", cols[8]):
        raise ValueError("unexpected forecast row layout")
    return tuple(integer(cols[i]) for i in (0,2,4,6)) + (cols[8],)


def debt(text):
    text = nfkc(text)
    units = set(re.findall(r"単位\s*:\s*(百万円|千円)", text))
    if len(units) != 1:
        raise ValueError("debt unit missing or conflicting")
    scale = 1_000_000 if units == {"百万円"} else 1_000
    dates = [tuple(map(int, x)) for x in re.findall(r"(\d{4})年\s*(\d+)月\s*(\d+)日", text)]
    if dates != [(2026,3,31),(2026,9,30)]:
        raise ValueError("unexpected debt date columns")
    scope = None
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if line in ("流動負債", "固定負債"):
            scope = "current" if line == "流動負債" else "noncurrent"
            continue
        if line in ("負債合計", "純資産の部") or line.startswith(("負債合計 ", "流動負債合計 ", "固定負債合計 ")):
            scope = None
        if not scope:
            continue
        cols = re.sub(r"※\s*\d+", "", line).split()
        if not cols:
            continue
        if cols[0] == "リース債務":
            key = "current_lease" if scope == "current" else "long_lease"
        elif cols[0] in LABELS:
            key, required = LABELS[cols[0]]
            if scope != required:
                raise ValueError("debt line in wrong liability section")
        else:
            continue
        if key in result or len(cols) != 3 or not all(re.fullmatch(r"[0-9,]+", x) for x in cols[1:]):
            raise ValueError("duplicate or ambiguous debt line: " + key)
        result[key] = tuple(integer(x)*scale for x in cols[1:])
    return result


def check_pages(code, pages):
    template = FIXTURES[code]
    f, d = forecast(pages[0]), debt(pages[1])
    if f != template["forecast"] or d != template["debt"]:
        raise ValueError("published values do not match the source fixture")
    return {"code":code, "source_url":template["url"], "sha256":template["digest"],
            "forecast_page":1, "forecast_period":"2027-03-31",
            "forecast_million_yen_and_eps":dict(zip(("sales","operating_profit","ordinary_profit","parent_net_profit","eps_yen"), f)),
            "debt_page":8, "debt_periods":["2026-03-31","2026-09-30"], "visible_debt_components_yen":d,
            "latest_forecast_revision_chain_verified":False, "debt_completeness_verified":False,
            "official_pass":None}


def check_pdf(code, pdf):
    if len(pdf) > MAX_BYTES or sha256(pdf).hexdigest() != FIXTURES[code]["digest"]:
        raise ValueError("source PDF SHA-256 mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"source.pdf"
        path.write_bytes(pdf)
        pages = [subprocess.check_output(["pdftotext","-layout","-f",str(page),"-l",str(page),str(path),"-"],
                                         text=True, encoding="utf-8", timeout=15) for page in (1,8)]
    return check_pages(code, pages)


def audit(formal, fetch):
    rows = formal["rows"]
    review = {}
    for code, template in FIXTURES.items():
        matches = [x for x in rows if x.get("code") == code]
        if len(matches) != 1:
            raise ValueError("missing or duplicated formal receipt row: " + code)
        row = matches[0]
        result = check_pdf(code, fetch(template["url"]))
        result.update(formal_receipt_status=row.get("formal_status"),
                      formal_receipt_missing=row.get("missing", []))
        review[code] = result
    return dict(version="EP_SOURCE_SPOT_CHECK_V1", formal_receipt_asof=formal["asof"],
                quality="PARTIAL_ORIGINAL_SOURCE_EVIDENCE_ONLY",
                formal_receipt_rows=len(rows),
                missing_evidence_counts=dict(Counter(k for x in rows for k in x.get("missing", []))),
                official_pass_count=None, rows=review)


def download(url):
    with urlopen(url, timeout=20) as response:
        if response.url != url:
            raise ValueError("unexpected source redirect")
        return response.read(MAX_BYTES+1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--formal", type=Path, default=Path("data/ep_formal/latest.json"))
    p.add_argument("--local-pdf-dir", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.local_pdf_dir:
        files = {v["url"]: a.local_pdf_dir/(k+".pdf") for k,v in FIXTURES.items()}
        fetch = lambda url: files[url].read_bytes()
    else:
        fetch = download
    result = audit(json.loads(a.formal.read_text(encoding="utf-8")), fetch)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print("original-source spot checks:", len(result["rows"]),
          "| formal receipt:", result["formal_receipt_asof"],
          "| formal promotion: none")


if __name__ == "__main__":
    main()
