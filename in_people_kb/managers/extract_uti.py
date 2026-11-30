#!/usr/bin/env python3
"""UTI MF managers: website APIs on www.utimf.com (factsheet PDFs live on cloudfront, blocked).
Sources: /api/get_investor_scheme_fund (scheme list + fund_manager_info names),
         /api/scheme-wise-disclaimers ("Managed by X since Month YYYY" per scheme, month precision)."""
import json, re, html, subprocess, time, datetime, os
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uti.json")
def get(p):
    r = subprocess.run(["curl", "-s", "-m", "60", "-A", UA, "https://www.utimf.com/api/" + p], capture_output=True, text=True)
    time.sleep(2); return json.loads(r.stdout)
schemes = get("get_investor_scheme_fund")["data"]
disc = {d["dofa_schcode"]: d for d in get("scheme-wise-disclaimers")}
MON = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
norm = lambda s: re.sub(r"[^a-z]", "", re.sub(r"\b(mr|ms|mrs|dr)\b\.?", "", s.lower()))
def parse(text):
    t = html.unescape(re.sub(r"<[^>]+>", " ", text)); t = re.sub(r"\s+", " ", t)
    m = re.search(r"managed by (.*?)(?:\.\s*Period for|\.\s*$|\.(?=[A-Z]))", t, re.I)
    if not m: return []
    return [(n.strip(), f"{y}-{MON[mo]:02d}") for n, mo, y in re.findall(r"(?:Mr\.|Ms\.|Mrs\.|Dr\.)?\s*([A-Z][A-Za-z.\s]+?) since (\w+) (\d{4})", m.group(1))]
def clean(n): return re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s+", "", n.strip())
res, notes = [], []
for s in schemes:
    names = [x["field_manager_name"].strip() for x in s.get("fund_manager_info") or [] if x.get("field_manager_name")]
    d = disc.get(s["field_dofa_schcode"]); since = {}
    if d:
        for n, dt in parse(d["disclaimer"]): since[norm(clean(n))] = (clean(n), dt)
    ms = []
    if not names and since:  # scheme list has no manager name: fall back to disclaimer
        names = [v[0] for v in since.values()]; notes.append(s["field_fund_name"] + ": names taken from disclaimer only")
    for n in names:
        k = norm(n); hit = since.get(k)
        if not hit:  # tolerate initials ("V Srivatsa" vs "V. Srivatsa")
            hit = next((v for kk, v in since.items() if kk == k or kk.endswith(k[-8:]) and k.endswith(kk[-8:])), None)
        ms.append({"name": n, "since": hit[1] if hit else None, "role": None})
    miss = [m["name"] for m in ms if not m["since"]]
    extra = [v[0] for kk, v in since.items() if kk not in {norm(m["name"]) for m in ms}
             and not any(kk.endswith(norm(m["name"])[-8:]) for m in ms)]
    if miss or extra or not names:
        notes.append(f'{s["field_fund_name"]}: no-since={miss} disclaimer-only={extra} names={names}')
    res.append({"scheme": html.unescape(s["field_fund_name"]).strip(), "page": None, "managers": ms})
out = {"house": "uti", "amc": "UTI Mutual Fund",
       "source": {"kind": "website", "url": "https://www.utimf.com/api/get_investor_scheme_fund + /api/scheme-wise-disclaimers", "month": "2026-11",
                  "as_on": "2026-11-27", "file": None},
       "extracted_on": str(datetime.date.today()), "blocked_hosts": ["d3ce1o48hc5oli.cloudfront.net"],
       "schemes": res, "notes": "Factsheet PDFs (UTI Factsheet Active/Passive Nov 2026, Fund Watch Oct 2026) are hosted on d3ce1o48hc5oli.cloudfront.net which the proxy blocks. Data is from the website's own JSON: manager names from scheme list (fund_manager_info), start dates from each scheme's performance disclaimer 'Managed by X since Month YYYY' (month precision only, so since=YYYY-MM). Schemes with no disclaimer have since=null. Schemes with issues: " + " || ".join(notes),
       "spot_check": {}}
json.dump(out, open(OUT, "w"), indent=1, ensure_ascii=False)
print(len(res), "schemes;", len({m["name"] for r in res for m in r["managers"]}), "managers;", len(notes), "issues")
for n in notes: print(n)
