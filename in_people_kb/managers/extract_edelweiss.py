#!/usr/bin/env python3 -I
"""Edelweiss MF factsheet -> managers/edelweiss.json.  usage: extract_edelweiss.py <factsheet.pdf> [out.json]
Scheme list = INDEX pages (page numbers); per-scheme page 'Fund Manager Details' block is authoritative.
Cross-check against the 'Schemes managed by Fund Manager' summary table (pages after 'IDCW History')."""
import sys, re, json, datetime, collections
import pymupdf

pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else __file__.rsplit("/", 1)[0] + "/edelweiss.json"
d = pymupdf.open(pdf)
txt = [p.get_text() for p in d]

# as-on / month
m = re.search(r"Data as on ([A-Za-z]+) (\d+), (\d{4})", txt[1])
as_on = datetime.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y").date()

# index: name / page-number pairs on the first INDEX pages, until 'Other Details'
idx = []
for t in txt[1:3]:
    L = [l.strip() for l in t.split("\n") if l.strip()]
    for a, b in zip(L, L[1:]):
        if re.fullmatch(r"\d{1,3}", b) and not re.fullmatch(r"\d+", a) and (
                a.startswith(("Edelweiss", "BHARAT"))):
            idx.append((a, int(b)))
stop = [i for i, (n, p) in enumerate(idx) if p >= 280]
if stop: idx = idx[:stop[0]]

def parse_block(t):
    s = t.index("Fund Manager Details")
    e = min([x for x in (t.find(k, s) for k in ("Minimum Investment", "Load Structure", "Expense Ratio")) if x > 0] or [len(t)])
    L = [l.strip() for l in t[s:e].split("\n") if l.strip()][1:]
    mgrs, cur = [], None
    i = 0
    while i < len(L):
        l = L[i]
        mm = re.match(r"Name of Fund Manager:\s*(.*)$", l)
        if mm:
            nm = mm.group(1).strip()
            if not nm:
                i += 1; nm = L[i]
            cur = {"name": re.sub(r"^(Mr|Ms|Mrs|Dr)\.\s*", "", nm).strip(), "since": None, "role": None}
            mgrs.append(cur)
        elif l == "Managing Since:" and cur is not None:
            i += 1
            dm = re.fullmatch(r"(\d{1,2}) ([A-Za-z]+) (\d{4})", L[i])
            if dm:
                cur["since"] = datetime.datetime.strptime(" ".join(dm.groups()), "%d %B %Y").date().isoformat()
            else:
                cur["since"] = None; cur["_raw"] = L[i]
        i += 1
    return mgrs

schemes, problems = [], []
for name, pg in idx:
    t = txt[pg - 1]
    if "Name of Fund Manager" not in t:
        problems.append(f"{name}: no manager block on page {pg}")
        continue
    if name.lower() not in re.sub(r"\s+", " ", t).lower():
        problems.append(f"{name}: name not found in text of page {pg} (page text may print it differently)")
    mg = parse_block(t)
    for x in mg:
        if x.pop("_raw", None) or x["since"] is None:
            problems.append(f"{name}: manager {x['name']} has no parsable since date")
    schemes.append({"scheme": name, "page": pg, "managers": mg})

# pages carrying manager blocks but not in index
inidx = {p for _, p in idx}
extra = [i + 1 for i, t in enumerate(txt) if "Name of Fund Manager" in t and (i + 1) not in inidx]

# summary-table cross-check: header line 'Mr. A & Mr. B & Mr. C' then scheme lines '<name>-Regular|Direct Plan'
sumpages = [i for i, t in enumerate(txt) if "Disclosure on performance of other schemes managed" in t]
summ = collections.defaultdict(set)
for i in sumpages:
    cur = None
    for l in [x.strip() for x in txt[i].split("\n") if x.strip()]:
        if re.match(r"^(Mr|Ms|Mrs)\. ", l) and "Plan" not in l:
            cur = [re.sub(r"\s*\(contd\.\)", "", re.sub(r"^(Mr|Ms|Mrs)\.\s*", "", n.strip())) for n in re.split(r"&|,", l)]
        elif cur and re.search(r"-(Regular|Direct) Plan", l):
            sn = re.sub(r"\s*-\s*(Regular|Direct) Plan.*$", "", l).strip()
            for n in cur: summ[sn].add(n)
conf = []
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
sm = {norm(k): (k, v) for k, v in summ.items()}
for s in schemes:
    k = norm(s["scheme"])
    if k in sm:
        a = {x["name"] for x in s["managers"]}; b = sm[k][1]
        if a != b:
            conf.append(f"{s['scheme']}: scheme page {sorted(a)} vs summary table {sorted(b)}")
unmatched_summary = [v[0] for k, v in sm.items() if k not in {norm(s['scheme']) for s in schemes}]
in_summary = sum(1 for s in schemes if norm(s["scheme"]) in sm)

names = sorted({x["name"] for s in schemes for x in s["managers"]})
res = {"house": "edelweiss", "amc": "Edelweiss Mutual Fund",
       "source": {"kind": "factsheet", "url": "https://www.edelweissmf.com/", "month": as_on.strftime("%Y-%m"),
                  "as_on": as_on.isoformat(), "file": "supplied by the owner: edelweiss_nov2026.pdf"},
       "extracted_on": "2026-12-01", "blocked_hosts": [], "schemes": schemes,
       "notes": "", "spot_check": {"checked": 0, "matched": 0, "mismatches": []}}
import os
if os.path.exists(out):  # keep hand-written notes / spot-check record from the previous run
    try:
        old = json.load(open(out)); res["notes"] = old.get("notes", ""); res["spot_check"] = old.get("spot_check", res["spot_check"])
    except Exception: pass
diag = {"index_count": len(idx), "extracted": len(schemes), "problems": problems, "extra_pages": extra,
                "conflicts": conf, "summary_schemes": len(summ), "in_summary": in_summary,
                "summary_not_in_index": unmatched_summary, "distinct": len(names)}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(json.dumps(diag, indent=1, ensure_ascii=False))
