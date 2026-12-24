#!/usr/bin/env python3 -I
"""Quantum MF all-funds factsheet: (scheme, manager, since). Usage: extract_quantum.py <pdf> <out.json> [hand.json]
Some pages or words are drawn as outlines with no text layer (Nov 2026). hand.json = [{scheme, page, managers}]
read by eye from the rendered pages; an entry replaces or adds that page's scheme and is listed in notes."""
import pymupdf, re, json, sys, datetime
pdf, out = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf)
norm = lambda l: l.strip().replace('\ufb01', 'fi').replace('\ufb02', 'fl')
idx = [norm(l) for l in d[2].get_text().split('\n')]
names = []
for l in idx:
    if l == 'SIP Performance': break
    if l.startswith('Quantum'): names.append(l)
schemes, notes = [], []
for i, p in enumerate(d):
    L = [norm(l) for l in p.get_text().split('\n') if l.strip()]
    if 'Fund Manager Details' not in L: continue
    a = L.index('Fund Manager Details')
    b = next(k for k in range(a, len(L)) if L[k].startswith('Minimum Investment') or L[k].startswith('Load'))
    blk = L[a+1:b]
    cand = [n for n in names if n in L]
    # prefer the name on the line directly before "Fund Details", else the unique standalone index name on the page
    f = L.index('Fund Details')
    name = L[f-1] if L[f-1] in names or L[f-1].startswith('Quantum ') else (cand[0] if len(cand) == 1 else None)
    if name is None: notes.append(f'p{i+1}: scheme name ambiguous {cand}'); name = f'UNKNOWN p{i+1}'
    t = next(k for k, l in enumerate(blk) if l.startswith('Total Experience'))
    nm = blk[1:t]
    mgrs = []
    for l in nm:
        if l == '•': mgrs.append({'name': None, 'since': None, 'role': None}); continue
        if l.startswith('(') and mgrs: mgrs[-1]['role'] = l.strip('()'); continue
        if mgrs and mgrs[-1]['name'] is None: mgrs[-1]['name'] = re.sub(r'^(Mrs|Mr|Ms|Dr)\.?\s*', '', l).strip()
    s = next(k for k, l in enumerate(blk) if l.startswith('Managing Since'))
    txt = ' '.join(blk[s:]).replace('/', ' ')
    ds = re.findall(r'([A-Z][a-z]+)\s+(\d{1,2}),?\s*(\d{4})', txt)
    dates = [datetime.datetime.strptime(f'{m} {dd} {y}', '%B %d %Y').strftime('%Y-%m-%d') for m, dd, y in ds]
    if len(dates) != len(mgrs): notes.append(f'{name}: {len(mgrs)} managers but {len(dates)} dates'); dates += [None]*len(mgrs)
    for m, dt in zip(mgrs, dates): m['since'] = dt
    schemes.append({'scheme': name, 'page': i+1, 'managers': mgrs})
if len(sys.argv) > 3:
    hand = json.load(open(sys.argv[3]))
    pages = {h['page'] for h in hand}
    schemes = sorted([x for x in schemes if x['page'] not in pages] + hand, key=lambda x: x['page'])
    notes = [n for n in notes if not any(x['scheme'] in n for x in hand)]
    notes.append(f'read by eye from rendered pages {sorted(pages)}')
missing = [n for n in names if n not in {s['scheme'] for s in schemes}]
if missing: notes.append(f'index schemes with no manager block: {missing}')
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers'); print(notes)
