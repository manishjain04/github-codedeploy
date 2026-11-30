#!/usr/bin/env python3 -I
"""DSP factsheet manager extractor. usage: extract_dsp.py <factsheet.pdf> <month YYYY-MM> <as_on> <url> <out.json>"""
import sys, re, json, calendar
import pymupdf as fitz
pdf, month, as_on, url, out = sys.argv[1:6]
d = fitz.open(pdf)
MON = {m: i for i, m in enumerate(calendar.month_name) if m}
MON.update({m[:3]: i for i, m in enumerate(calendar.month_name) if m})
# index: pages 2-3, "NN\nName\nPage"
idx = d[1].get_text() + "\n" + d[2].get_text()
lines = [l.strip() for l in idx.split("\n") if l.strip()]
entries = []
i = 0
while i < len(lines) - 2:
    if re.fullmatch(r"\d{2,3}", lines[i]) and re.fullmatch(r"\d{1,3}", lines[i+2]) and not re.fullmatch(r"\d+", lines[i+1]):
        entries.append((lines[i+1], int(lines[i+2]))); i += 3
    else:
        i += 1
def clean(s): return re.sub(r"\s+", " ", s).strip()
def parse_since(s):
    s = clean(s)
    m = re.search(r"([A-Z][a-z]+)\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and m.group(1) in MON: return f"{m.group(3)}-{MON[m.group(1)]:02d}-{int(m.group(2)):02d}"
    m = re.search(r"([A-Z][a-z]+)\s+(\d{4})", s)
    if m and m.group(1) in MON: return f"{m.group(2)}-{MON[m.group(1)]:02d}"
    return None
schemes = []; notes = []
for name, pg in entries:
    if not (4 <= pg <= 92) or name.startswith(("Comparative", "SIP", "Income Dist", "Snapshot")): continue
    t = d[pg-1].get_text()
    j = t.find("FUND MANAGER")
    if j < 0: notes.append(f"{name}: no FUND MANAGER block p{pg}"); continue
    k = t.find("NAV AS ON", j)
    blk = t[j+len("FUND MANAGER"):k]
    if blk.startswith("S\n"): blk = blk[2:]
    blk = clean(blk)
    # split into entries: "<name [(role)]> Total work experience of N years. Managing ... since <date>."
    pat = re.compile(r"(.*?)Total work experience of\s+(?:over\s+|more than\s+)?\d+\+?\s*years?\.?\s*(?:Managing[^.]*?since)\s*((?:[A-Z][a-z]+\s+\d{1,2},?\s+\d{4})|(?:[A-Z][a-z]+\s+\d{4}))", re.S)
    mgrs = []; pos = 0
    for m in pat.finditer(blk):
        head = clean(m.group(1)).lstrip(". ;").strip(); role = None
        r = re.search(r"\(([^)]*)\)\s*$", head)
        if r: role = r.group(1).strip(); head = clean(head[:r.start()])
        mgrs.append({"name": head, "since": parse_since(m.group(2)), "role": role})
        pos = m.end()
    if clean(blk[pos:]) not in ("", "."): notes.append(f"{name} p{pg}: unparsed tail: {clean(blk[pos:])[:100]}")
    if not mgrs: notes.append(f"{name} p{pg}: no managers parsed: {blk[:150]}")
    schemes.append({"scheme": clean(name), "page": pg, "managers": mgrs})
res = {"house": "dsp", "amc": "DSP Mutual Fund",
       "source": {"kind": "factsheet", "url": url, "month": month, "as_on": as_on, "file": pdf},
       "extracted_on": "2026-11-30", "blocked_hosts": [], "schemes": schemes,
       "notes": "; ".join(notes), "spot_check": {}}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(len(schemes), "schemes;", len({m['name'] for s in schemes for m in s['managers']}), "managers;", len(notes), "notes")
for n in notes: print(n)
