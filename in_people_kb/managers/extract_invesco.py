#!/usr/bin/env python3
"""Invesco MF factsheet -> managers json.
Usage: extract_invesco.py factsheet.pdf out.json [month YYYY-MM] [url] [as_on YYYY-MM-DD]
Scheme names come from the index on page 1 (titles on scheme pages are images);
managers from the 'Name of Fund Manager' block of the scheme's page (printed page == index page)."""
import sys, re, json
import pymupdf as fitz
pdf, out = sys.argv[1], sys.argv[2]
month = sys.argv[3] if len(sys.argv) > 3 else '2026-10'
url = sys.argv[4] if len(sys.argv) > 4 else ''
as_on = sys.argv[5] if len(sys.argv) > 5 else '2026-10-31'
d = fitz.open(pdf)
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
norm = lambda s: re.sub(r'\s+', ' ', s.replace('\x03', ' ')).strip()

# --- index (page 1)
toc = []
# layout since the November 2026 factsheet: the index is plain "name / page" lines after "Page No." with category
# heading lines in between; a long name wraps onto a second line before its page number
CAT = re.compile(r'(Equity|Hybrid|Debt|Index|Fund of|Exchange Traded|Solution Oriented|Other) Funds?( Funds?)?$')
lines = [l.strip() for l in d[0].get_text().split('\n') if l.strip()]
if 'Page No.' in lines: lines = lines[lines.index('Page No.') + 1:]
name = ''
for l in lines:
    if not name and CAT.match(l): continue      # heading; 'Fund of Fund' right after a name is its wrapped tail
    if re.fullmatch(r'\d{1,3}', l):
        if name.strip().startswith('Invesco') and int(l) <= len(d): toc.append([name.strip(), int(l)])
        name = ''
    elif l.startswith('Invesco') or name:
        name += ' ' + l
toc = [(norm(n), p) for n, p in toc]

ROW = re.compile(r'((?:Mr|Ms|Mrs|Dr)\.[^\n]*(?:\n[^\n]*?)?)\n\x03?\s*Total Experience:[^\n]*\n\s*Experience in managing this fund:\s*\n\s*Since\s+([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})')
schemes = []; notes = []
for name, pg in toc:
    t = d[pg-1].get_text()
    j = t.find('Name of Fund Manager')
    if j < 0:
        notes.append(f'{name}: no manager block on page {pg}'); schemes.append({'scheme': name, 'page': pg, 'managers': []}); continue
    seg = t[j:]
    ks = [k for k in (seg.find('NAV/Unit'), seg.find('Lumpsum Amount')) if k > 0]; seg = seg[:min(ks)] if ks else seg
    mgrs = []
    for m in ROW.finditer(seg):
        raw = norm(m.group(1)); role = None
        r = re.search(r'\(([^)]*)\)\s*#*$', raw)
        if r: role = r.group(1).strip(); raw = raw[:r.start()].strip()
        raw = raw.rstrip('#').strip()
        mgrs.append({'name': raw, 'since': f'{int(m.group(4)):04d}-{MON[m.group(2)]:02d}-{int(m.group(3)):02d}', 'role': role})
    n_expected = len(re.findall(r'Total Experience', seg))
    if len(mgrs) != n_expected or not mgrs:
        notes.append(f'{name} (p{pg}): parsed {len(mgrs)} of {n_expected} manager rows')
    footn = re.search(r'\n(#[^\n]*(?:\n(?!NAV)[^\n]*)*)', seg)
    if footn: notes.append(f'{name} (p{pg}) footnote: ' + norm(footn.group(1))[:300])
    schemes.append({'scheme': name, 'page': pg, 'managers': mgrs})

res = {'house': 'invesco', 'amc': 'Invesco Mutual Fund',
       'source': {'kind': 'factsheet', 'url': url, 'month': month, 'as_on': as_on, 'file': pdf},
       'extracted_on': '2026-12-16', 'blocked_hosts': [], 'schemes': schemes,
       'notes': ' | '.join(notes) if notes else '',
       'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes;', len({m['name'] for s in schemes for m in s['managers']}), 'managers')
