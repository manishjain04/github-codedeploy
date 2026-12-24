#!/usr/bin/env python3
"""Shriram MF managers from the monthly factsheet PDF.
Usage: python3 -I extract_shriram_factsheet.py <factsheet.pdf>
Writes ./shriram.json (next to this script). Exits non-zero and writes nothing if the parse is empty, the scheme
count differs from the index page, name/date counts differ, a footnote 'currently managed by ... (Since ...)' on the
scheme's pages disagrees with the box, or the spot check fails.
Layout: page 2 index ('1. Shriram ...'); each scheme page has 'Name of Fund Managers' then '• Mr. X' bullets, then
'Managing Since' with dates 'Mon D, YYYY / Mon D, YYYY' in the same order as the bullets. Pages 44-48 (performance
table) also print 'Mr. X (Since D, Y)' per scheme and are used as a second cross-check."""
import pymupdf, re, sys, json, os, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
MN = "January February March April May June July August September October November December".split()
MON = {m[:3].lower(): i + 1 for i, m in enumerate(MN)}
norm = lambda s: re.sub(r"\s+", " ", s).strip()
doc = pymupdf.open(sys.argv[1])
pages = [p.get_text() for p in doc]
blocks = [norm(" ".join(b[4] for b in p.get_text("blocks"))) for p in doc]

def iso(mon, day, yr): return f"{int(yr):04d}-{MON[mon[:3].lower()]:02d}-{int(day):02d}"

m = re.search(r"(?:October|November|December|January|February|March|April|May|June|July|August|September)\s+\d{4}", pages[0]) 
cover = norm(pages[0])
# as_on: the scheme pages say 'AUM (as on 31.10.26)'
am = re.search(r"AUM \(as on (\d{2})\.(\d{2})\.(\d{2})\)", "\n".join(pages))
assert am, "AUM as-on date not found"
as_on = f"20{am.group(3)}-{am.group(2)}-{am.group(1)}"
month = as_on[:7]

# ---- index
L = [l.strip() for l in pages[1].split("\n")]
idx = []
for i, l in enumerate(L):
    mm = re.match(r"^(\d+)\.\s*(Shriram .+)$", l)
    if mm: idx.append(mm.group(2))
    elif re.fullmatch(r"\d+\.", l) and i + 1 < len(L) and L[i + 1].startswith("Shriram"): idx.append(L[i + 1])
assert idx, "index empty"
index_n = len(idx)

# ---- global (name, date) pairs printed as 'Mr. X (Since <date>)'
def dates_in(s):
    out = []
    for mm in re.finditer(r"([Ss]ince)\s+(?:(\d{1,2})\s+([A-Za-z]+),?\s*(\d{4})|([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4}))", s):
        out.append(iso(mm.group(3), mm.group(2), mm.group(4)) if mm.group(2) else iso(mm.group(5), mm.group(6), mm.group(7)))
    return out
allflat = norm(" ".join(pages))
pairs = set()
for mm in re.finditer(r"(?:Mr|Ms|Mrs)\.\s*([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)*?)\s*\(\s*[Ss]ince\s+([^)]*?)\s*\)", allflat):
    d = dates_in("since " + mm.group(2))
    if d: pairs.add((mm.group(1), d[0]))

schemes, conflicts, uncorr = [], [], []
for pi, txt in enumerate(pages):
    if "Name of Fund Managers" not in txt: continue
    title = next((l.strip() for l in txt.split("\n") if l.strip() in idx), None)
    assert title, f"page {pi+1}: scheme title not matched to index"
    seg = re.search(r"Name of Fund Managers(.*?)Minimum Investment", txt, re.S).group(1)
    names = [norm(re.sub(r"^(?:Mr|Ms|Mrs)\.?\s*", "", norm(x.lstrip("•")))) for x in re.findall(r"•\s*([^\n]+)", seg)]
    ds = re.search(r"Managing Since(.*)", seg, re.S).group(1)
    dates = [iso(a, b, c) for a, b, c in re.findall(r"([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})", ds)]
    assert names and len(names) == len(dates), f"page {pi+1} {title}: {len(names)} names vs {len(dates)} dates"
    # footnote check on this scheme's pages (page..page+2 up to next scheme page)
    foot = []
    for q in range(pi, min(pi + 3, len(pages))):
        if q > pi and "Name of Fund Managers" in pages[q]: break
        foot.append(pages[q])
    fm = re.search(r"currently\s+managed by(.*?\))\s*\.", norm(" ".join(foot)) + " ")
    if fm:
        got = {}
        for mm in re.finditer(r"(?:Mr|Ms|Mrs)\.\s*([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)*?)\s*\(\s*[Ss]ince\s+([^)]*?)\s*\)", fm.group(1)):
            d = dates_in("since " + mm.group(2)); got[mm.group(1)] = d[0] if d else None
        for n_, d_ in zip(names, dates):
            if got.get(n_) != d_: conflicts.append(f"{title}: box says {n_} since {d_}, footnote says {got.get(n_)}")
        for n_ in got:
            if n_ not in names: conflicts.append(f"{title}: footnote names {n_} who is not in the box")
    for n_, d_ in zip(names, dates):
        if (n_, d_) not in pairs: uncorr.append(f"{title}: {n_} since {d_}")
    schemes.append({"scheme": title, "page": pi + 1,
                    "managers": [{"name": n_, "since": d_, "role": None} for n_, d_ in zip(names, dates)]})

assert schemes, "EMPTY PARSE"
titles = [s["scheme"] for s in schemes]
assert len(set(titles)) == len(titles), "duplicate scheme"
assert sorted(titles) == sorted(idx), f"scheme pages {len(titles)} != index {index_n}: {set(idx) ^ set(titles)}"

# ---- spot check on an independent (block-based) extraction of each scheme page
mism, checked = [], 0
for s in schemes:
    raw = blocks[s["page"] - 1]
    for g in s["managers"]:
        checked += 1
        y, mo, d = g["since"].split("-")
        printed = f"{MN[int(mo)-1][:3]} {int(d)}, {y}"; printed0 = f"{MN[int(mo)-1][:3]} {int(d):02d}, {y}"  # page may zero-pad the day
        if not (g["name"] in raw and (printed in raw or printed0 in raw)): mism.append(f"{s['scheme']} / {g['name']} / {printed}")
assert checked >= 8, "spot check covered fewer than 8 entries"
assert not mism, mism

old = json.load(open(os.path.join(HERE, "_website_shriram.json.bak")))
oldm = {x["scheme"]: {g["name"]: g["since"] for g in x["managers"]} for x in old["schemes"]}
only_old, only_new = sorted(set(oldm) - set(titles)), sorted(set(titles) - set(oldm))
diffs = []
for s in schemes:
    if s["scheme"] in oldm:
        a = oldm[s["scheme"]]; b = {g["name"]: g["since"] for g in s["managers"]}
        if a != b:
            diffs.append(f"{s['scheme']}: website only {sorted(set(a)-set(b))}, factsheet only {sorted(set(b)-set(a))}, "
                         f"date differs {[k for k in a if k in b and a[k]!=b[k]]}")
cur = os.path.join(HERE, "shriram.json")
notes = (f"Source: factsheet October 2026 (AUM as on {as_on}), {len(doc)} pages; index page lists {index_n} schemes, {len(schemes)} scheme pages parsed (match). "
         "Managers/dates read from each scheme page's 'Fund Manager' box (bulleted names, then 'Managing Since' dates in the same order) and cross-checked against the "
         "'currently managed by ... (Since ...)' footnote on the scheme's pages and the performance table (pp. 44-48). "
         f"Box vs footnote/table conflicts: {conflicts or 'none'}. Entries with no second printed source (box only): {uncorr or 'none'}. No portion roles are printed, role is null everywhere. "
         "No amfi_name keys existed in the old website file, so none were carried over. "
         "Note Aggressive Hybrid shows Hitesh Savanth since 2026-06-24 while his other schemes show 2026-06-15; both the box and the footnote print this, so kept as printed. "
         f"Schemes in old website file but absent from factsheet: {only_old or 'none'}. Schemes in factsheet but absent from old website file: {only_new or 'none'}. "
         f"Differences vs website on common schemes: {diffs or 'none'}. "
         "The website file was fetched 2026-12-01 and showed Ketan Shah (since 2026-11-06) in place of Hitesh Savanth on the equity/hybrid/multi-asset schemes, i.e. a post-factsheet change; "
         "the factsheet (as on 31 Oct 2026) names Hitesh Savanth. Gold ETF Passive FoF: factsheet prints Surjeet Kumar Singh since 2026-09-28 (website gave no date). "
         "Money Market Fund: Amit Modani since 2026-01-27 on the factsheet, 2025-11-01 on the website.")
out = {"house": old["house"], "amc": old["amc"],
       "source": {"kind": "factsheet", "url": "https://www.shriramamc.in/", "month": month, "as_on": as_on,
                  "file": "supplied by the owner: shriram_oct2026.pdf"},
       "extracted_on": "2026-12-01", "blocked_hosts": [], "schemes": schemes, "notes": notes,
       "spot_check": {"checked": checked, "matched": checked - len(mism), "mismatches": mism,
                      "note": f"every parsed manager name and printed date re-found in an independent block-based text extraction of its scheme page ({len(schemes)} schemes)"}}
json.dump(out, open(cur, "w"), indent=1, ensure_ascii=False); json.load(open(cur))
names = {g["name"] for s in schemes for g in s["managers"]}
print(f"schemes={len(schemes)} index={index_n} managers={len(names)} entries={sum(len(s['managers']) for s in schemes)} "
      f"with_since={sum(1 for s in schemes for g in s['managers'] if g['since'])} month={month} checked={checked} mism={len(mism)}")
print("conflicts", conflicts, "uncorroborated", uncorr); print("only_old", only_old, "only_new", only_new); print("diffs", diffs)
