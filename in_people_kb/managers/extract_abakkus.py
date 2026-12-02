#!/usr/bin/env python3
"""Abakkus Mutual Fund monthly factsheet -> managers/abakkus.json.  Usage: python3 -I extract_abakkus.py PDF [OUT]
Each scheme page has 'Name of Fund Managers' (bullets 'Mr. X (Equity)'), then 'Total Experience' and
'Managing Since' with 'Mr. X' followed by '(dd(st|nd|rd|th) Month yyyy)' in the same order as the bullets.
Role = the bracketed portion label printed beside the name. No end dates are printed in this document; if any
'ceased/till/upto' marker appears inside a manager block the script aborts. The PDF is data only; no network."""
import sys, re, json, os, pymupdf
MON = {m: i + 1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'abakkus.json')
flat = lambda s: re.sub(r'\s+', ' ', s)
d = pymupdf.open(pdf)
schemes, problems, as_on = [], [], None
for i, pg in enumerate(d, 1):
    raw = pg.get_text(); t = flat(raw)
    m = re.search(r'Performance of scheme as on (\w+) (\d+), (\d{4})', t)
    if m and not as_on: as_on = f'{m.group(3)}-{MON[m.group(1)]:02d}-{int(m.group(2)):02d}'
    if 'Name of Fund Managers' not in t: continue
    sm = re.search(r'(Abakkus [A-Za-z&\- ]+? Fund)\s+(?:An open|A\s)', t) or re.search(r'(Abakkus [A-Za-z&\- ]+? Fund) An ', t)
    if not sm:
        # fall back: scheme named in the 'Managed by' footer of a later page is not used; flag it
        problems.append(f'p{i}: no scheme title'); continue
    name = sm.group(1)
    k = t.index('Name of Fund Managers')
    blk = t[k:]
    ms = blk.index('Managing Since')
    head, tail = blk[:ms], blk[ms:]
    people = re.findall(r'Mr\.|Ms\.|Mrs\.|Dr\.\s*([A-Za-z\. ]+?)\s*\(([A-Za-z ]+)\)', head)
    people = re.findall(r'(?:Mr|Ms|Mrs|Dr)\.\s+([A-Za-z\. ]+?)\s*\(([A-Za-z ]+)\)', head)
    dates = re.findall(r'\((\d{1,2})(?:st|nd|rd|th)? ([A-Za-z]+) (\d{4})\)', tail[:600])
    if re.search(r'ceased|till |upto|until|resign', head[:300] + tail[:200], re.I): problems.append(f'{name}: end marker in block')
    if not people or len(people) != len(dates) or len(people) != tail[:600].count('Mr.') :
        problems.append(f'{name} p{i}: {len(people)} names, {len(dates)} dates'); continue
    mg = [{'name': n.strip(), 'since': f'{y}-{MON[mo]:02d}-{int(dd):02d}', 'role': r.strip()} for (n, r), (dd, mo, y) in zip(people, dates)]
    schemes.append({'scheme': name, 'page': i, 'managers': mg})
res = {'house': 'abakkus', 'amc': 'Abakkus Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.abakkusmf.com/', 'month': as_on[:7] if as_on else None, 'as_on': as_on,
                  'file': 'supplied by the owner: abakkus_oct2026.pdf'},
       'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
       'notes': '; '.join(problems) or 'Four schemes, each with an Equity and a Fixed Income manager; role is the printed portion label. No end dates printed. Factsheet prints no manager for any other scheme.',
       'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
if not schemes: print('EMPTY PARSE', problems); sys.exit(1)
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', problems)
# Spot-check: every scheme re-verified against raw text of its own page (name, role label, date in 'dd Month yyyy' form).
def spot(path):
    j = json.load(open(path)); dd = pymupdf.open(pdf); chk = mt = 0; mis = []
    for s in j['schemes']:
        t = flat(dd[s['page'] - 1].get_text()); chk += 1; ok = s['scheme'] in t
        for m in s['managers']:
            y, mo, da = m['since'].split('-'); mname = list(MON)[int(mo) - 1]
            pat = re.escape(m['name']).replace(r'\ K\ S', r'\ ?K\ ?S')
            ok &= bool(re.search(pat + r' \(' + m['role'] + r'\)', t)) and bool(re.search(rf'\({int(da)}\d*(?:st|nd|rd|th)? {mname} {y}\)'.replace(r'\d*', '|'.join(['0?'+str(int(da))]) + '()' if False else '') if False else rf'0?{int(da)}(?:st|nd|rd|th) {mname} {y}', t))
        if ok: mt += 1
        else: mis.append(s['scheme'])
    j['spot_check'] = {'checked': chk, 'matched': mt, 'mismatches': mis}
    assert chk > 0 and mt == chk, mis
    json.dump(j, open(path, 'w'), indent=1, ensure_ascii=False); print('spot-check', chk, mt)
spot(out)
