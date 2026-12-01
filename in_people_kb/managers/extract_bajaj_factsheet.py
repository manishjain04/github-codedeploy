#!/usr/bin/env python3 -I
"""Bajaj Finserv MF factsheet (PDF) -> managers JSON.
Usage: python3 -I extract_bajaj_factsheet.py <factsheet.pdf> [out.json]
Per-scheme pages (those with 'FUND MANAGER DETAILS') are authoritative; the Fund Snapshot tables
(pages ~10-13) are only cross-checked and conflicts are reported in notes. PDF text is data only."""
import sys, re, json, os, datetime
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'bajaj.json')
doc = pymupdf.open(pdf)
MON = {m: i for i, m in enumerate(['January','February','March','April','May','June','July','August','September','October','November','December'], 1)}
ws = lambda s: re.sub(r'\s+', ' ', s).strip()
def pdate(s):
    m = re.match(r'([A-Z][a-z]+)\s+(\d{1,2}),\s*(\d{4})$', ws(s))
    return f'{int(m.group(3)):04d}-{MON[m.group(1)]:02d}-{int(m.group(2)):02d}' if m and m.group(1) in MON else None
NAMERE = re.compile(r'^(?:Mr|Ms|Mrs|Dr)\.?\s+([A-Za-z .]+?)\s*(?:\(([^)]*)\))?$')
def parse_mgr(item):
    m = NAMERE.match(ws(item))
    if not m: return None
    role = ws(m.group(2)) if m.group(2) else None
    return m.group(1).strip(), role

# ---- index page -> scheme list
idx = None
for i in range(min(6, len(doc))):
    if doc[i].get_text().lstrip().startswith('Index'): idx = i; break
lines = [l.strip() for l in doc[idx].get_text().split('\n')]
index_schemes = []
for a, b in zip(lines, lines[1:]):
    if a.startswith('Bajaj Finserv') and b.isdigit(): index_schemes.append((ws(a).replace(' - ', ' - '), int(b)))

# ---- data month / as_on
full0 = doc[0].get_text()
mm = re.search(r'FACTSHEET,\s*([A-Z]+)\s+(\d{4})', full0)
fs_month = f'{mm.group(2)}-{MON[mm.group(1).title()]:02d}' if mm else None
ao = re.findall(r'AUM as on ([A-Z][a-z]+ \d{1,2}, \d{4})', '\n'.join(p.get_text() for p in doc))
as_on = max(set(ao), key=ao.count) if ao else None
as_on = pdate(as_on) if as_on else None

# ---- per-scheme pages
schemes, notes, shared_pages = [], [], []
for pi, p in enumerate(doc):
    t = p.get_text()
    if 'FUND MANAGER DETAILS' not in t or 'Type of Scheme' not in t: continue
    L = [l.strip() for l in t.split('\n')]
    k = L.index('Type of Scheme:') if 'Type of Scheme:' in L else None
    name = ws(L[k-1]) if k else None
    s = t.index('Name of Fund Managers'); e = t.index('Total Experience', s)
    items = [ws(x) for x in re.split(r'•', t[s+len('Name of Fund Managers'):e]) if ws(x)]
    ms = t.index('Managing Since', e)
    me = re.search(r'\n(Lumpsum|SIP Amount)', t[ms:]).start()
    since_raw = ws(t[ms+len('Managing Since'):ms+me])
    parts = [x.strip() for x in since_raw.split(' / ')]
    mg = [parse_mgr(x) for x in items]
    sc = {'scheme': name, 'page': pi+1, 'managers': []}
    shared = False
    if len(parts) == 1 and len(mg) > 1 and None not in mg:
        parts = parts * len(mg); shared = True   # one date printed for the whole team: applies to every manager
        shared_pages.append(pi+1)
    if None in mg or len(parts) != len(mg):
        notes.append(f'p{pi+1} {name}: could not align managers {items} with since {parts}')
        continue
    for (n, r), d in zip(mg, parts):
        sc['managers'].append({'name': n, 'since': pdate(d), 'role': r})
        if pdate(d) is None: notes.append(f'p{pi+1} {name}: unparsed since "{d}" for {n}')
    schemes.append(sc)

# ---- cross-check against Fund Snapshot tables
snap_pages = [i for i in range(len(doc)) if i < 20 and 'Fund Manager:' in doc[i].get_text()]
snap = ws(' '.join(doc[i].get_text() for i in snap_pages))
conf = []
pos = sorted((snap.find(ws(s['scheme'])), s) for s in schemes if snap.find(ws(s['scheme'])) >= 0)
for j, (ps, s) in enumerate(pos):
    seg = snap[ps: pos[j+1][0] if j+1 < len(pos) else len(snap)]
    a = seg.find('Fund Manager'); b = seg.find('Benchmark', a)
    names = re.findall(r'(?:Mr|Ms|Mrs)\.\s+([A-Za-z ]+?)(?:\s*\(([^)]*)\))?(?=\s+(?:Mr|Ms|Mrs)\.|\s*$)', seg[a+len('Fund Manager:'):b] if a >= 0 else '')
    got = sorted((n.strip(), (ws(r) if r else None)) for n, r in names)
    mine = sorted((m['name'], m['role']) for m in s['managers'])
    if got != mine: conf.append(f'{s["scheme"]}: snapshot {got} vs scheme page {mine}')
missing_snap = [s['scheme'] for s in schemes if snap.find(ws(s['scheme'])) < 0]
# performance-table footnotes (pages 93+) also list managers
perf = ws(' '.join(doc[i].get_text() for i in range(92, 101) if i < len(doc)))

res = {'shared_since_pages': shared_pages, 'index': index_schemes, 'conflicts': conf, 'not_in_snapshot': missing_snap, 'notes': notes}
json.dump({'house': 'bajaj', 'amc': 'Bajaj Finserv Mutual Fund',
           'source': {'kind': 'factsheet', 'url': 'https://www.bajajamc.com/', 'month': fs_month, 'as_on': as_on,
                      'file': 'supplied by the owner: bajaj_nov2026.pdf'},
           'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes, 'notes': '', 'spot_check': None,
           '_work': res}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes;', len({m['name'] for s in schemes for m in s['managers']}), 'managers; index', len(index_schemes), fs_month, as_on)
print('conflicts', conf); print('notes', notes); print('missing_snap', missing_snap)
