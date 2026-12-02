#!/usr/bin/env python3
"""Canara Robeco fund managers from the AMC's own scheme pages (www.canararobeco.com only).
No scheme-level factsheet PDF exists on the site (the 'Monthly Factbook' is market commentary only).
Steps: fetch home page -> node extract_canara-robeco.js (renders each fund-details page) -> parse -> write JSON.
Usage: python3 extract_canara-robeco.py [extracted_on YYYY-MM-DD]"""
import json, re, subprocess, sys, os, datetime, html as H
K = "/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
home = f"{K}/factsheets/canara-robeco/page.html"; raw = f"{K}/factsheets/canara-robeco/raw_scheme_pages.json"
subprocess.run(["curl", "-sL", "-m", "60", "-A", UA, "-o", home, "https://www.canararobeco.com/"], check=True)
env = dict(os.environ, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())
subprocess.run(["node", f"{K}/managers/extract_canara-robeco.js", home, raw], check=True, env=env)
MON = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
schemes, bad = [], []
for r in json.load(open(raw)):
    lines = [l.strip() for l in (r["block"] or "").split("\n")[1:] if l.strip()]
    mgrs, k = [], 0
    while k < len(lines):
        d = re.match(r"(\d{1,2}) (\w{3}),? (\d{4}) - (Present|\d.*)", lines[k + 1]) if k + 1 < len(lines) else None
        if d and d.group(4) == "Present":
            nm = re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s*", "", lines[k]); rl = re.search(r"\(([^)]*)\)\s*$", nm)
            nm = re.sub(r"\s*\([^)]*\)\s*$", "", nm).strip()
            mgrs.append({"name": nm, "since": f"{d.group(3)}-{MON[d.group(2)]:02d}-{int(d.group(1)):02d}", "role": rl.group(1) if rl else None}); k += 2
        else:
            bad.append((r["listed_name"], lines[k:k + 3])); k += 1
    schemes.append({"scheme": H.unescape(r["listed_name"]), "page": None, "url": "https://www.canararobeco.com" + r["href"], "managers": mgrs})
ext = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
doc = {"house": "canara-robeco", "amc": "Canara Robeco Mutual Fund",
       "source": {"kind": "website", "url": "https://www.canararobeco.com/mutual-funds/ (per-scheme fund-details pages, 'Fund Managers' block)", "month": "2026-10", "as_on": "2026-10-31", "file": raw},
       "extracted_on": ext, "blocked_hosts": [], "schemes": schemes,
       "notes": "", "spot_check": {"checked": 0, "matched": 0, "mismatches": []}}
json.dump(doc, open(f"{K}/managers/canara-robeco.json.new", "w"), indent=1)
print(len(schemes), "schemes;", len(bad), "unparsed lines", bad)
