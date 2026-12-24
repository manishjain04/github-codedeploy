#!/usr/bin/env python3
"""Mahindra Manulife MF monthly 'Fund Facts' PDF -> managers/mahindra-manulife.json.
Usage: python3 -I extract_mahindra-manulife.py <factsheet.pdf> [out.json]
Primary source: each per-scheme page ('Name of Fund Manager:' / Total Experience / Managing Since: d-Mon-yy).
Roles (Equity / Debt / Debt portion) come from the 'Managed by ...' line on the scheme's performance page, where printed.
Cross-checks (disagreements are written to notes, never silently resolved):
  - 'Managed by' name set on the performance pages
  - 'is managing this scheme since <date>' footnote on the scheme's own page
  - front-of-book Scheme Snapshot tables ('Fund Manager' row), compared as name multisets per snapshot page"""
import sys, re, json, os, collections
import pymupdf
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mahindra-manulife.json')
MON = {m: i+1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
flat = lambda s: re.sub(r'[\s\x00-\x08\x0b-\x1f]+', ' ', s).strip()
def d_mon_yy(s):
    a, b, c = s.split('-'); return f'{2000+int(c):04d}-{MON[b.lower()[:3]]:02d}-{int(a):02d}'
def long_date(s):
    m = re.search(r'([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})', s)
    return f'{int(m.group(3)):04d}-{MON[m.group(1).lower()[:3]]:02d}-{int(m.group(2)):02d}'
d = pymupdf.open(pdf); txt = [p.get_text() for p in d]; F = [flat(t) for t in txt]
mm = re.search(r'Fund Facts \| (\w{3}) (\d{4})', '\n'.join(txt)); month = f'{mm.group(2)}-{MON[mm.group(1).lower()]:02d}'
c = collections.Counter(long_date(x) for x in re.findall(r'(?:AUM|NAV|Data) as on (?:the )?([A-Za-z]+ \d{1,2}, \d{4})', '\n'.join(txt)))
as_on = c.most_common(1)[0][0]
W = r'(?!Mrs?\b|Ms\b|Total\b)[A-Z][a-z]+'
NAME = r'(?:Mr|Ms|Mrs)\.?\s*(' + W + r'(?: ' + W + r')*)'
MG = re.compile(NAME + r'\s+Total Experience:\s*\d+\s*years?\s+Managing Since:\s*(\d{1,2}-[A-Za-z]{3}-\d{2})')
TITLE = re.compile(r'Mahindra Manulife (?!Mutual|Investment)[A-Za-z&\-\. ]+?(?:Fund|FOF)\b')
canon = lambda s: re.sub(r'\bREITs?\b', 'REIT', flat(s))
# per-scheme pages
schemes = []; notes = []
for i, t in enumerate(txt):
    if 'Fund Facts' not in t[:40] or 'Name of Fund Manager' not in t: continue
    head = F[i]
    ti = TITLE.search(head)
    if not ti: notes.append(f'p{i+1}: scheme title not found'); continue
    blk = head[head.find('Name of Fund Manager'):]
    blk = blk[:blk.find('Fund Manager Details')] if 'Fund Manager Details' in blk else blk
    mgrs = [{'name': g.group(1), 'since': d_mon_yy(g.group(2)), 'role': None} for g in MG.finditer(blk)]
    if not mgrs or blk.count('Total Experience') != len(mgrs): notes.append(f'p{i+1} {ti.group(0)}: manager block partly unparsed: {blk[:150]}')
    # same-page footnote 'X is managing this scheme since <date>'
    for g in re.finditer(NAME + r' is managing (?:this scheme|the scheme|this fund) since ([A-Za-z]+ \d{1,2},? \d{4})', head):
        fd = long_date(g.group(2)); h = next((m for m in mgrs if m['name'] == g.group(1)), None)
        if h is None: notes.append(f'{ti.group(0)}: footnote names {g.group(1)} not in manager block')
        elif h['since'] != fd: notes.append(f'CONFLICT {ti.group(0)} / {h["name"]}: block {h["since"]}, footnote {fd}')
    schemes.append({'scheme': ti.group(0).replace('  ', ' ').strip(), 'page': i + 1, 'managers': mgrs})
# performance pages: 'Managed by' lines (name set + roles)
mb = {}
for i, t in enumerate(txt):
    for g in re.finditer(r'(Mahindra Manulife [A-Za-z&\-\. ]+?(?:Fund|FOF))\s+Managed by (.*?)(?=\s+(?:CAGR|Simple Annualised|Regular Plan|Fund Performance|\())', F[i]) if False else re.finditer(r'(Mahindra Manulife [A-Za-z&\-\. ]+?(?:Fund|FOF)) Managed by (.*?)(?= CAGR Returns| Simple Annualised| Value of Investment| Fund Performance| NAV)', F[i]):
        mb[canon(g.group(1))] = (i + 1, g.group(2))
byname = {canon(s['scheme']): s for s in schemes}
for k, (pg, line) in mb.items():
    s = byname.get(k)
    if s is None: notes.append(f'p{pg}: "Managed by" scheme {k} has no scheme page'); continue
    names = []
    for g in re.finditer(NAME + r'\s*(?:\(([^)]*)\))?', line):
        names.append(g.group(1))
        if g.group(2):
            h = next((m for m in s['managers'] if m['name'] == g.group(1)), None)
            if h: h['role'] = g.group(2).strip()
    if sorted(names) != sorted(m['name'] for m in s['managers']):
        notes.append(f'CONFLICT {k}: scheme page managers {sorted(m["name"] for m in s["managers"])} vs performance-page "Managed by" {sorted(names)}')
for k in byname:
    if k not in mb: notes.append(f'{k}: no "Managed by" line found on a performance page')
# snapshot tables: per snapshot page compare name multiset
for i, t in enumerate(txt):
    if 'Scheme Snapshot' not in t or 'Fund Manager' not in t: continue
    f = F[i]
    if 'Scheme Name' not in f:  # debt snapshot: scheme names in a header row, managers as 'A & B' with no honorific, same column order
        head = f[f.find('Fund Characteristics'):f.find('About Fund')]
        order = [byname.get(canon(m.strip()) ) for m in re.findall(r'Mahindra Manulife [A-Za-z&\-\. ]+?(?:Fund|FOF)\b', head)]
        want = ' '.join(' & '.join(m['name'] for m in s_['managers']) for s_ in order if s_)
        got = f[f.find('Fund Manager') + len('Fund Manager'):f.find('Rating Profile')].strip()
        if want != got or len([o for o in order if o]) != len(re.findall(r'Mahindra Manulife', head)):
            notes.append(f'CONFLICT snapshot p{i+1}: snapshot "{got}" vs scheme pages "{want}"')
        continue
    sn = ' ' + flat(f[f.find('Scheme Name'):f.find('Category')].replace('Mahindra Manulife', '')) + ' '
    on_page = []
    for s_ in sorted(schemes, key=lambda x: -len(x['scheme'])):
        short = ' ' + re.sub(r'^Mahindra Manulife ', '', s_['scheme']) + ' '
        short = canon(short) if False else short
        if short in sn: sn = sn.replace(short, ' ', 1); on_page.append(s_)
    fm = f[f.find('Fund Manager', f.find('Benchmark')):]
    # names are not always contiguous in the text layer (one cell can be emitted after the chart labels), so take the rest of the page
    snap = sorted(g.group(1) for g in re.finditer(NAME, fm))
    mine = sorted(m['name'] for s in on_page for m in s['managers'])
    tag = f'snapshot p{i+1} ({len(on_page)} schemes)'
    if snap != mine: notes.append(f'CONFLICT {tag}: snapshot names {snap} vs scheme pages {mine}')
    else: notes.insert(0, f'{tag} cross-check OK') if False else None
allm = {m['name'] for s in schemes for m in s['managers']}
notes.insert(0, f'{len(schemes)} schemes from per-scheme Fund Facts pages (PDF page numbers). Role is set only where the performance page prints one, e.g. "Equity", "Debt", "Debt portion"; null = none printed. since is d-Mon-yy on the page (read as 20yy).')
doc = {'house': 'mahindra-manulife', 'amc': 'Mahindra Manulife Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.mahindramanulife.com', 'month': month, 'as_on': as_on,
                  'file': 'supplied by the owner: ' + os.path.basename(pdf)},
       'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes, 'notes': ' | '.join(notes),
       'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
json.dump(doc, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'managers', month, as_on)
for n in notes[1:]: print(' -', n[:400])
