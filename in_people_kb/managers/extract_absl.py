#!/usr/bin/env python3
"""ABSL factsheet extractor. usage: extract_absl.py [factsheet.pdf [out.json]]  (run with python3 -I -W ignore)"""
import pymupdf, re, json, sys, datetime, os
from datetime import datetime as DT
KB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = sys.argv[1] if len(sys.argv) > 1 else KB + "/factsheets/absl/absl-sebi-factsheet_november-2026.pdf"
doc = pymupdf.open(PDF)
# 1) index (pages 2-3): scheme name followed by a printed page number
idx = []
buf = []
for p in (1, 2):
    for ln in doc[p].get_text().split("\n"):
        ln = ln.strip()
        if re.fullmatch(r"\d{1,3}", ln):
            if buf:
                nm = re.sub(r"\s+", " ", " ".join(buf)).strip()
                if nm.upper().startswith("ADITYA BIRLA SUN LIFE"): idx.append((nm, int(ln)))
            buf = []
        elif ln.upper().startswith("ADITYA BIRLA SUN LIFE") or buf:
            if ln.upper().startswith("ADITYA BIRLA SUN LIFE"): buf = []
            buf.append(ln)
        else: buf = []
idx.sort(key=lambda x: x[1])
def title(s):
    return s
def parse_block(t):
    m = re.search(r"Name of Fund Managers?(.*?)(?=Minimum Additional|Minimum Application|Load Structure|Exit Load|Base Expense)", t, re.S)
    if not m: return None
    b = m.group(1)
    names = [re.sub(r"\s+", " ", x).strip() for x in re.findall(r"•\s*\n?\s*((?:M[rs]s?\.|Dr\.)[^\n]*(?:\n\([^\n]*\))?)", b)]
    ms = re.search(r"Managing\s+since(.*)", b, re.S)
    dates = []
    if ms:
        s = re.sub(r"\s+", " ", ms.group(1)).strip()
        parts = [x.strip() for x in s.split("/")]
        # re-join "August 06,2020 / October 16,2026" splits that are only the date
        dates = []
        for x in parts:
            x = re.sub(r"\s*,\s*", ", ", x)
            try: dates.append(DT.strptime(x, "%B %d, %Y").strftime("%Y-%m-%d"))
            except ValueError: dates.append(None)
    return names, dates, b
out, problems = [], []
for k, (nm, pg) in enumerate(idx):
    end = idx[k + 1][1] if k + 1 < len(idx) else len(doc) + 1
    res = None
    for p in range(pg, min(end, len(doc) + 1)):
        t = doc[p - 1].get_text()
        if re.search(r"Fund\s+Manager\s+Details", t):
            res = parse_block(t); fp = p; break
    if not res or not res[0]:
        problems.append(f"{nm} (p{pg}): manager block not parsed"); out.append({"scheme": nm, "page": pg, "managers": []}); continue
    names, dates, raw = res
    # scheme name as printed (mixed case) on the scheme pages: search the index name case-insensitively
    for q in range(pg, min(end, len(doc) + 1)):
        flat = re.sub(r"\s+", " ", doc[q - 1].get_text())
        mm = re.search(re.escape(re.sub(r"\s+", " ", nm)).replace("\\ ", " ").replace(" ", r"\s*"), flat, re.I)
        if mm and mm.group(0) != mm.group(0).upper(): nm = mm.group(0); break
    else: problems.append(f"{nm} (p{pg}): printed-case name not found, index name kept")
    role_extra = re.findall(r"\(([^)]*)\)", raw)
    if len(dates) != len(names): problems.append(f"{nm} (p{fp}): {len(names)} names vs {len(dates)} dates: {raw!r}")
    ms = []
    for i, n in enumerate(names):
        role = None
        mm = re.search(r"\(([^)]*)\)\s*$", n)
        if mm: role = mm.group(1); n = n[:mm.start()].strip()
        n = re.sub(r"^(Mr|Ms|Mrs|Dr)\.\s*", "", n)
        ms.append({"name": n, "since": dates[i] if i < len(dates) else None, "role": role})
    out.append({"scheme": nm, "page": fp, "managers": ms})
json.dump({"_idx": len(idx)}, open("/dev/null", "w"))
res = {"house": "absl", "amc": "Aditya Birla Sun Life Mutual Fund",
       "source": {"kind": "factsheet", "url": "https://mutualfund.adityabirlacapital.com/-/media/bsl/files/resources/factsheets/2026/absl-sebi-factsheet_november-2026.pdf",
                  "month": "2026-10", "as_on": "2026-10-31", "file": PDF},
       "extracted_on": str(datetime.date.today()), "blocked_hosts": [], "schemes": out,
       "notes": "Factsheet file is named november-2026 but data is as on 31 Oct 2026 (pdf created 9 Nov 2026). Scheme names taken from the index (upper-cased there) and page = PDF page of the 'Fund Manager Details' box. " + "; ".join(problems),
       "spot_check": {}}
json.dump(res, open(sys.argv[2] if len(sys.argv) > 2 else KB + "/managers/absl.json", "w"), indent=1, ensure_ascii=False)
print(len(idx), "index entries,", sum(1 for s in out if s["managers"]), "with managers,", len({m['name'] for s in out for m in s['managers']}), "distinct managers")
for p in problems: print(p)
