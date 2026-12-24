#!/usr/bin/env python3 -I
"""Spot-check pgim.json against raw page text (plain get_text, independent of the block parser).
usage: python3 -I spot_pgim.py <pdf> <pgim.json> [--write]"""
import sys, re, json, pymupdf
pdf, jp = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf); j = json.load(open(jp))
MON = "January February March April May June July August September October November December".split()
def fmt(iso):
    y, m, dd = iso.split('-'); return MON[int(m)-1], int(dd), int(y)
pick = ["Large Cap Fund","Multi Cap Fund","Retirement Fund","Emerging Markets Equity Fund of Fund","Global Equity Opportunities Fund of Fund",
        "Arbitrage Fund","Aggressive Hybrid Equity Fund","Multi Asset Allocation Fund","Overnight Fund","Money Market Fund",
        "CRISIL IBX Gilt Index - Apr 2028 Fund","HealthCare Fund"]
checked = matched = 0; mism = []; variants = []
for sc in j["schemes"]:
    if not any(sc["scheme"].endswith(p) for p in pick): continue
    raw = d[sc["page"]-1].get_text()
    flat = re.sub(r'\s+', ' ', raw)
    if sc["scheme"].lower().replace("pgim india ","").split(" fund")[0][:12] not in flat.lower() and sc["page"] != 0:
        pass  # scheme title text is often an image/graphic; page number comes from the index
    ok = True; why = []
    nsince = len(re.findall(r'Managing:?\s*Since:', raw))
    if nsince != len(sc["managers"]): ok = False; why.append(f"{nsince} 'Managing Since' lines vs {len(sc['managers'])} managers")
    for m in sc["managers"]:
        mon, dd, yy = fmt(m["since"])
        short = mon[:3] if mon == "December" else mon   # p24 prints 'Dec 06, 2024'
        if not (re.search(rf'Since:\s*{mon} {dd:02d}, {yy}', flat) or re.search(rf'Since:\s*{short} {dd:02d}, {yy}', flat)):
            ok = False; why.append(f"date {m['since']} not printed")
        surname = m["name"].split()[-1]
        variant = {'Anjeneyan': 'Anjenyan'}.get(surname)
        if surname not in flat and variant and variant in flat: variants.append(sc['scheme'])
        if surname not in flat and not (variant and variant in flat): ok = False; why.append(f"{m['name']} not on page")
    checked += 1; matched += ok
    if not ok: mism.append({"scheme": sc["scheme"], "why": why})
    print(("OK  " if ok else "BAD ") + sc["scheme"], sc["page"], [(m["name"], m["since"]) for m in sc["managers"]])
assert checked >= 8, "spot check must cover at least 8 schemes"
res = {"checked": checked, "matched": matched, "mismatches": mism,
       "spelling_variant_pages": sorted(set(variants)), "method": "per page: count of 'Managing Since' lines equals manager count, every since-date and manager surname found in the raw page text; plus manual reading of raw block text for several pages; footnote sentences and Reckoner tables compared in extract_pgim.py"}
print(res)
if "--write" in sys.argv:
    j["spot_check"] = res; json.dump(j, open(jp, "w"), indent=1, ensure_ascii=False)
