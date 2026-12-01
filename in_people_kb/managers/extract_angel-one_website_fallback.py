#!/usr/bin/env python3
"""Angel One MF: factsheet PDFs are on cms.angelonemf.com (blocked). Fallback: product-details page on www.angelonemf.com embeds
every scheme record in its Next.js flight data (Scheme_Name, Fund_Manager_Details_2 = manager bio, no start date).
Usage: extract_angel-one.py KBDIR"""
import sys, re, json, os, subprocess, time
kb = sys.argv[1]; d = f'{kb}/factsheets/angel-one'
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
p = f'{d}/p1.html'
if not os.path.exists(p):
    subprocess.run(['curl','-sL','-m','30','-A',UA,'-o',p,'https://www.angelonemf.com/product-details/angel-one-nifty-50-etf']); time.sleep(2)
t = open(p, errors='ignore').read()
s = ''.join(json.loads('"' + x + '"') for x in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', t, re.S))
dec = json.JSONDecoder(); recs = {}
for m in re.finditer(r'"Scheme_Name":"([^"]*)"', s):
    name = m.group(1); pos = m.start()
    for b in range(pos, max(0, pos - 12000), -1):
        if s[b] == '{':
            try: o, e = dec.raw_decode(s, b)
            except Exception: continue
            if isinstance(o, dict) and o.get('Scheme_Name') == name and e > pos: recs[name] = o; break
schemes = []; allm = set(); notes = []
for name, o in sorted(recs.items()):
    mgrs = []
    for k, v in sorted(o.items()):
        if k.startswith('Fund_Manager_Details'):
            mm = re.match(r'((?:Mr|Ms|Mrs|Dr)\.?\s+[A-Z][A-Za-z\.]*(?:\s+[A-Z][A-Za-z\.]*){0,3}?)\s+(?:has|is|have|holds|was)\b', v)
            if mm: mgrs.append({'name': re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s+', '', mm.group(1)), 'since': None, 'role': None}); allm.add(mgrs[-1]['name'])
            else: notes.append(f'{name}: could not parse {k}: {v[:80]}')
    if not mgrs: notes.append(f'{name}: no manager found')
    schemes.append({'scheme': name, 'page': None, 'managers': mgrs})
res = {'house': 'angel-one', 'amc': 'Angel One Mutual Fund',
 'source': {'kind': 'website', 'url': 'https://www.angelonemf.com/product-details/angel-one-nifty-50-etf', 'month': '2026-12', 'as_on': '2026-12-01', 'file': p},
 'extracted_on': '2026-12-01', 'blocked_hosts': ['cms.angelonemf.com'], 'schemes': schemes,
 'notes': 'Factsheets (latest Factsheet-Angel-One-Mutual-Fund-Schemes-Oct-2026.pdf) are hosted on cms.angelonemf.com, which the proxy refuses (403), so the factsheet was NOT read. Scheme and manager names come from the product pages on www.angelonemf.com; they give a manager bio only, no start date, so since=null for all. Only the 11 products listed on the site (ETFs, index funds, FoFs) are covered; the factsheet may list more.' + (' ' + '; '.join(notes) if notes else ''),
 'spot_check': {}}
json.dump(res, open(f'{kb}/managers/angel-one.json', 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'managers', allm); print(notes)
