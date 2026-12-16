#!/usr/bin/env python3 -I
"""DSP factsheet manager extractor. usage: extract_dsp.py <factsheet.pdf> <month YYYY-MM> <as_on> <url> <out.json>"""
import sys, re, json, calendar
import pymupdf as fitz
pdf, month, as_on, url, out = sys.argv[1:6]
d = fitz.open(pdf)
MON = {m: i for i, m in enumerate(calendar.month_name) if m}
MON.update({m[:3]: i for i, m in enumerate(calendar.month_name) if m})
# index: pages 2-3, "NN\nName\nPage"
idx = d[1].get_text() + "\n" + d[2].get_text()  # index: PDF pages 2-3
lines = [l.strip() for l in idx.split("\n") if l.strip()]
entries = []
i = 0
while i < len(lines) - 2:
    if re.fullmatch(r"\d{2,3}", lines[i]) and not re.fullmatch(r"\d+", lines[i+1]):
        j = i + 1  # a long name can wrap over several lines before the page number
        while j < len(lines) and not re.fullmatch(r"\d{1,3}", lines[j]) and j - i <= 3: j += 1
        if j < len(lines) and re.fullmatch(r"\d{1,3}", lines[j]):
            entries.append((" ".join(lines[i+1:j]), int(lines[j]))); i = j + 1; continue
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
    if name.startswith(("Comparative", "SIP", "Income Dist", "Snapshot", "Potential Risk", "How To Read", "Summary")): continue
    # layout since the October 2026 "SEBI factsheet": table "Fund Manager Details" with rows
    # "<Mr./Ms. Name> [(role)] / <N Years> / <Mon-YYYY>", ending at "Minimum Investment"
    t = d[pg-1].get_text()
    j = t.find("Fund Manager Details")
    if j < 0: notes.append(f"{name}: no Fund Manager Details block p{pg}"); continue
    k = t.find("Minimum Investment", j)
    if k < 0: notes.append(f"{name} p{pg}: no end of manager block"); continue
    blk = [l.strip() for l in t[j:k].split("\n") if l.strip()]
    h = next((n for n, l in enumerate(blk) if l == "Since"), None)
    if h is None: notes.append(f"{name} p{pg}: manager table header not found"); continue
    blk = blk[h+1:]
    mgrs = []; cur = []
    n = 0
    while n < len(blk):
        l = blk[n]
        if re.fullmatch(r"(?:Over\s+)?\d+\+?\s*Years?", l, re.I) and n + 1 < len(blk) and cur:
            head = clean(" ".join(cur)); role = None
            r = re.search(r"\((.*)\)\s*$", head)
            if r: role = r.group(1).strip(); head = clean(head[:r.start()])
            head = re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s+", "", head)
            m = re.fullmatch(r"([A-Z][a-z]+)[-\s]+(\d{4})", blk[n+1])
            since = f"{m.group(2)}-{MON[m.group(1)]:02d}" if m and m.group(1) in MON else parse_since(blk[n+1])
            if since is None: notes.append(f"{name} p{pg}: bad since '{blk[n+1]}' for {head}")
            mgrs.append({"name": head, "since": since, "role": role}); cur = []; n += 2
        else:
            cur.append(l); n += 1
    if cur: notes.append(f"{name} p{pg}: unparsed tail: {' '.join(cur)[:100]}")
    if not mgrs: notes.append(f"{name} p{pg}: no managers parsed: {' '.join(blk)[:150]}")
    schemes.append({"scheme": clean(name), "page": pg, "managers": mgrs})
res = {"house": "dsp", "amc": "DSP Mutual Fund",
       "source": {"kind": "factsheet", "url": url, "month": month, "as_on": as_on, "file": pdf},
       "extracted_on": "2026-12-16", "blocked_hosts": [], "schemes": schemes,
       "notes": "; ".join(notes), "spot_check": {}}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(len(schemes), "schemes;", len({m['name'] for s in schemes for m in s['managers']}), "managers;", len(notes), "notes")
for n in notes: print(n)
