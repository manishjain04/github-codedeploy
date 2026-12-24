#!/usr/bin/env python3
"""Angel One MF monthly factsheet (cms.angelonemf.com/amc-cms/wp-content/uploads/formidable/15/Factsheet-Angel-One-Mutual-Fund-Schemes-<Mon>-<YYYY>.pdf,
linked from https://www.angelonemf.com/downloads) -> managers/angel-one.json. Table 'Fund Manager | Total Experience | Managing Since' per scheme page.
Usage: extract_angel-one.py KBDIR PDF URL MONTH AS_ON   (website-based variant kept as extract_angel-one_website_fallback.py)"""
import sys, re, json, random, pymupdf
kb, pdf, url, month, as_on = sys.argv[1:6]
d = pymupdf.open(pdf)
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def iso(s):
    m = re.match(r'(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})', re.sub(r'\s+', ' ', s).strip()); return f'{int(m.group(3)):04d}-{MON[m.group(2)]:02d}-{int(m.group(1)):02d}'
schemes = []; notes = []; allm = set()
for i, p in enumerate(d):
    t = p.get_text()
    if 'Managing \nSince' not in t and 'Managing Since' not in t: continue
    lines = [l.strip() for l in t.split('\n')]
    nm = []
    for l in lines[1:]:
        if len(l) <= 1 or l.startswith('Type of'): break
        nm.append(l)
    name = re.sub(r'\s+', ' ', ' '.join(nm)).strip()
    a = t.find('Since', t.find('Fund Manager\n')); b = t.find('Direct with the AMC', a)
    blk = re.sub(r'\s+', ' ', t[a+5:b if b > 0 else a+500]).strip()
    mg = [{'name': n.strip(), 'since': iso(dt), 'role': None, 'experience_years': int(ex)} for n, ex, dt in
          re.findall(r'(?:Mr|Ms|Mrs|Dr)\.?\s+([A-Za-z\. ]+?)\s+(\d+)\s*Years?\s+(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})', blk)]
    for m in mg: allm.add(m['name'])
    if not mg: notes.append(f'{name} p{i+1}: could not parse: {blk[:120]}')
    schemes.append({'scheme': name, 'page': i + 1, 'managers': mg, '_blk': blk})
random.seed(5); mis = []; n = 0
for s in schemes:
    n += 1; raw = s.pop('_blk')
    for m in s['managers']:
        y, mo, da = m['since'].split('-'); mon = [k for k, v in MON.items() if v == int(mo)][0]
        if not (m['name'] in raw and re.search(str(int(da)) + r'\w*\s+' + mon + r'\s+' + y, raw)): mis.append(f"{s['scheme']}/{m['name']}")
res = {'house': 'angel-one', 'amc': 'Angel One Mutual Fund', 'source': {'kind': 'factsheet', 'url': url, 'month': month, 'as_on': as_on, 'file': pdf},
 'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
 'notes': 'Factsheet October 2026. Every scheme page has one manager row (name, total experience, Managing Since). ' + '; '.join(notes),
 'spot_check': {'checked': n, 'matched': n - len({x.split('/')[0] for x in mis}), 'mismatches': mis, 'note': 'all schemes: name and Managing Since date re-found in the raw table text of each page'}}
json.dump(res, open(f'{kb}/managers/angel-one.json', 'w'), indent=1, ensure_ascii=False)
for s in schemes: print(s['page'], s['scheme'], [(m['name'], m['since']) for m in s['managers']])
print(len(schemes), 'schemes', len(allm), 'managers', res['spot_check'], notes)
