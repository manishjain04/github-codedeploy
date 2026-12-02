#!/usr/bin/env python3
"""Zerodha CASE MF managers from the monthly factsheet PDF.
Usage: python3 -I extract_zerodha_factsheet.py <factsheet.pdf>
Writes ./zerodha.json (next to this script). Exits non-zero (and writes nothing) if the parse is empty,
the scheme count differs from the index page, a scheme has no manager, or the spot check fails.
Layout: page 2 = index (numbered, N schemes); one scheme page per scheme (has 'Type of Scheme:' and
'Name of Fund Managers'); each manager = 'Mr. <name> [(Co-Fund Manager)] Total Experience: N years Managing Since: Mon YYYY'.
A footnote 'Mr. X has been managing the fund since Mon DD, YYYY' (same/next page) refines the day.
Managers printed with an end date ('was managing the fund from inception till ...') are excluded and reported."""
import pymupdf, re, sys, json, os, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
MON = {m[:3]: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
MONFULL = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
norm = lambda s: re.sub(r"\s+", " ", s).strip()
pdf = sys.argv[1]
doc = pymupdf.open(pdf)
pages = [p.get_text() for p in doc]
blocks = [" ".join(b[4] for b in p.get_text("blocks")) for p in doc]  # independent extraction path for the spot check

# ---- as_on / month from the cover
m = re.search(r"Factsheet as on\s+([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", pages[0])
assert m, "cover date not found"
as_on = datetime.date(int(m.group(3)), MON[m.group(1)[:3]], int(m.group(2))).isoformat()
month = as_on[:7]

# ---- index count (digit-only lines 1..N on page 2)
nums = [int(l) for l in pages[1].split("\n") if re.fullmatch(r"\d{1,3}", l.strip())]
n = 0
for x in nums:
    if x == n + 1: n = x
index_n = n
index_flat = re.sub(r"\s+", "", pages[1])

schemes, ended = [], []
for pi, txt in enumerate(pages):
    if "Name of Fund" not in txt or "Type of Scheme:" not in txt: continue
    title = txt.split("\n")[1].strip()
    seg = re.search(r"Name of Fund\s*Managers?(.*?)Minimum Investment", txt, re.S)
    assert seg, f"page {pi+1}: no manager block"
    s = norm(seg.group(1))
    mgrs = []
    for mm in re.finditer(r"(?:Mr|Ms|Mrs|Dr)\.\s+([^(]+?)\s*(?:\(([^)]*)\))?\s*Total Experience:\s*(\d+)\s*years\s*Managing Since:\s*([A-Z][a-z]{2})\s+(\d{4})", s):
        name = norm(mm.group(1)); desig = norm(mm.group(2)) if mm.group(2) else None
        since = f"{mm.group(5)}-{MON[mm.group(4)]:02d}"
        mgrs.append({"name": name, "since": since, "role": None, **({"designation": desig} if desig else {}),
                     "printed": f"{mm.group(4)} {mm.group(5)}"})
    n_marks = len(re.findall(r"Managing Since", s))
    assert len(mgrs) == n_marks and mgrs, f"page {pi+1} {title}: parsed {len(mgrs)} managers vs {n_marks} 'Managing Since'"
    # footnote refinement + ended managers (this page and the next)
    foot = norm(txt + " " + (pages[pi + 1] if pi + 1 < len(pages) else ""))
    for g in mgrs:
        fm = re.search(r"Mr\.\s*" + re.escape(g["name"]).replace(r"\ ", r"\s+") + r"\s+has been managing the fund since\s+([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", foot)
        if fm and f"{fm.group(3)}-{MON[fm.group(1)[:3]]:02d}" == g["since"]:
            g["since"] = f"{fm.group(3)}-{MON[fm.group(1)[:3]]:02d}-{int(fm.group(2)):02d}"
            g["printed"] += f" (footnote: {fm.group(1)} {fm.group(2)}, {fm.group(3)})"
    for em in re.finditer(r"(?:Mr|Ms|Mrs|Dr)\.\s+([A-Z][A-Za-z ]+?)\s+was managing the fund from[^.]*?till\s+([A-Za-z]+ \d{1,2}, \d{4})", foot):
        ended.append((title, norm(em.group(1)), em.group(2)))
    assert re.sub(r"\s+", "", title) in index_flat, f"'{title}' not in index page"
    schemes.append({"scheme": title, "page": pi + 1, "managers": mgrs})

# ---- hard checks
assert schemes, "EMPTY PARSE"
titles = [s["scheme"] for s in schemes]
assert len(set(titles)) == len(titles), "duplicate scheme"
assert len(schemes) == index_n, f"scheme count {len(schemes)} != index {index_n}"

# ---- spot check (round trip against the blocks-based raw text of each scheme page)
mism, checked = [], 0
for s in schemes:
    raw = norm(blocks[s["page"] - 1])
    for g in s["managers"]:
        checked += 1
        first, last = g["name"].split()[0], g["name"].split()[-1]
        if not (first in raw and last in raw and ("Managing Since: " + g["printed"].split(" (")[0]) in raw):
            mism.append(f"{s['scheme']} / {g['name']}")
    checked_schemes = len(schemes)
for s in schemes:
    for g in s["managers"]: g.pop("printed")
assert checked >= 8, "spot check covered fewer than 8 entries"
assert not mism, mism

# ---- diff vs the old website file
old_p = os.path.join(HERE, "_website_zerodha.json.bak")
old = json.load(open(old_p)); old_names = {x["scheme"] for x in old["schemes"]}
new_names = set(titles)
only_old, only_new = sorted(old_names - new_names), sorted(new_names - old_names)
mg_diff = []
oldm = {x["scheme"]: [g["name"] for g in x["managers"]] for x in old["schemes"]}
for s in schemes:
    if s["scheme"] in oldm and sorted(oldm[s["scheme"]]) != sorted(g["name"] for g in s["managers"]):
        mg_diff.append(f"{s['scheme']}: website {oldm[s['scheme']]} vs factsheet {[g['name'] for g in s['managers']]}")
cur = os.path.join(HERE, "zerodha.json")
base = json.load(open(old_p))
notes = (f"Source: factsheet as on {as_on}, {len(doc)} pages; index page lists {index_n} schemes and {len(schemes)} scheme pages were parsed (match). "
         "Manager block per scheme page: 'Mr. <name> Total Experience Managing Since: Mon YYYY' so since is YYYY-MM, except where a footnote on the same/next page "
         "gives the exact day (then YYYY-MM-DD). 'Co-Fund Manager' is printed after a name on some pages; kept as 'designation' (not a portion role); no portion roles are printed, role is null everywhere. "
         "No amfi_name keys existed in the old website file, so none were carried over. "
         f"Excluded (printed with an end date): {'; '.join(f'{a} on {t} till {d}' for t, a, d in ended) or 'none'}. "
         f"Schemes in old website file but absent from factsheet: {only_old or 'none'}. Schemes in factsheet but absent from old website file: {only_new or 'none'}. "
         f"Manager-name differences vs website on common schemes: {mg_diff or 'none'}. "
         "The website file carried a 'designation' per manager (e.g. 'Fund Manager - Equity'); the factsheet prints no such title, so it is not carried. "
         "Per-scheme pages used (authoritative); the index page carries no managers so no summary-table conflicts exist.")
out = {"house": base["house"], "amc": base["amc"],
       "source": {"kind": "factsheet", "url": "https://www.zerodhacasefunds.com/", "month": month, "as_on": as_on,
                  "file": "supplied by the owner: zerodha_oct2026.pdf"},
       "extracted_on": "2026-12-01", "blocked_hosts": [], "schemes": schemes, "notes": notes,
       "spot_check": {"checked": checked, "matched": checked - len(mism), "mismatches": mism,
                      "note": f"every parsed manager/date re-found in an independent block-based text extraction of its scheme page ({checked_schemes} schemes)"}}
json.dump(out, open(cur, "w"), indent=1, ensure_ascii=False)
json.load(open(cur))
names = {g["name"] for s in schemes for g in s["managers"]}
print(f"schemes={len(schemes)} index={index_n} managers={len(names)} entries={sum(len(s['managers']) for s in schemes)} "
      f"with_since={sum(1 for s in schemes for g in s['managers'] if g['since'])} month={month} checked={checked} mism={len(mism)}")
print("only_old", only_old, "only_new", only_new, "ended", ended)
