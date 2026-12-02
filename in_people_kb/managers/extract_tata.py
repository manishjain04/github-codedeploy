#!/usr/bin/env python3 -I
"""Tata factsheet extractor. The site's factsheet page (schemes-related/scheme-factsheet) embeds a JSON list of per-scheme PDFs.
usage: extract_tata.py <dir with list.json and pdf/> <month YYYY-MM> <as_on> <out.json>
Fallback for PDFs without a 'Fund Manager Details' block: <dir>/s_*.html scheme pages (fundManagersData)."""
import sys, re, json, glob, os, collections
import pymupdf
base, month, as_on, out = sys.argv[1:5]
lst = json.load(open(f"{base}/list.json"))
MON = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower().replace("&", "and"))
def pdate(s):
    s = re.sub(r"\s+", "", s)
    m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", s)
    return f"{m.group(3)}-{MON[m.group(2).title()]:02d}-{int(m.group(1)):02d}" if m else None
schemes = []; notes = []
for a in lst:
    fn = os.path.basename(a["document"]).replace("%20", "_").replace("%26", "and")
    f = f"{base}/pdf/{fn}"
    title = re.sub(r"\s+", " ", a["title"]).strip()
    d = pymupdf.open(f)
    t0 = d[0].get_text()
    # printed scheme name: most frequent line starting with 'tata' across the document
    cnt = collections.Counter()
    for p in d:
        for l in p.get_text().split("\n"):
            l = re.sub(r"\s+", " ", l).strip()
            if re.match(r"(?i)tata\b", l) and len(l) > 12 and not re.search(r"(?i)\b(ltd|limited|mutual fund)\b", l): cnt[l] += 1
    name = title
    if cnt:
        cand = cnt.most_common(1)[0][0]
        if not norm(title).startswith(norm(cand)) and not norm(cand).startswith(norm(title)):
            notes.append(f"{fn}: website title '{title}' differs from name printed in PDF '{cand}'; used PDF name")
            name = cand
    i = t0.find("Fund Manager Details"); j = t0.find("Minimum Investment", i)
    mgrs = []
    if i >= 0 and j > i:
        blk = t0[i:j]
        names = [re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s+", "", re.sub(r"\s+", " ", x)).strip() for x in re.findall(r"•\s*\n?\s*([^\n•]+)", blk)]
        m = re.search(r"Managing Since:?\s*(.*)", blk, re.S)
        dates = [pdate(x) for x in re.sub(r"\s+", " ", m.group(1)).replace("- ", "-").split("/")] if m else []
        if len(dates) != len(names): notes.append(f"{fn}: {len(names)} names vs {len(dates)} dates")
        for k, n in enumerate(names): mgrs.append({"name": n, "since": dates[k] if k < len(dates) else None, "role": None})
        src = "factsheet"
    else:
        # fallback: scheme web page saved as s_<slug>.html
        slug = a["id"]
        cands = glob.glob(f"{base}/s_{slug}*.html")
        src = "website"; name = title
        if cands:
            s = open(cands[0]).read()
            t = "".join(json.loads('"' + c + '"') for c in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', s, re.S))
            k = t.find('"fundManagersData":') + len('"fundManagersData":')
            arr, _ = json.JSONDecoder().raw_decode(t[k:])
            for x in arr:
                dd = re.fullmatch(r"(\d\d)-(\d\d)-(\d{4})", x["managing_since"])
                mgrs.append({"name": x["manager_name"], "since": f"{dd.group(3)}-{dd.group(2)}-{dd.group(1)}" if dd else None, "role": None})
        notes.append(f"{name}: factsheet PDF lacks manager block (it is an 'Additional Disclosure' page); managers taken from the scheme web page on tatamutualfund.com")
    schemes.append({"scheme": name, "page": 1, "source": src, "file": os.path.basename(f), "managers": mgrs})
res = {"house": "tata", "amc": "Tata Mutual Fund",
       "source": {"kind": "factsheet", "url": "https://www.tatamutualfund.com/schemes-related/scheme-factsheet", "month": month, "as_on": as_on, "file": f"{base}/pdf/"},
       "extracted_on": "2026-11-30", "blocked_hosts": [], "schemes": schemes, "notes": "; ".join(notes), "spot_check": {}}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
print(len(schemes), "schemes", len({m['name'] for s in schemes for m in s['managers']}), "managers")
for n in notes: print(n)
