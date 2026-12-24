#!/usr/bin/env python3 -I
"""Extract (scheme, manager, since) from the quant MF factsheet PDF. Usage: extract_quant.py <pdf> <out.json>"""
import pymupdf, re, json, sys, datetime
pdf, out = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf)
schemes, notes = [], []
for i, p in enumerate(d):
    t = p.get_text()
    if 'Fund Details' not in t or 'Fund Manager Details' not in t:
        continue
    lines = [l.strip() for l in t.split('\n') if l.strip()]
    name = lines[0]
    a = lines.index('Fund Manager Details')
    b = next((k for k in range(a, len(lines)) if lines[k].startswith('Minimum Investment')), len(lines))
    blk = lines[a+1:b]
    mgrs, cur = [], None
    j = 0
    while j < len(blk):
        l = blk[j]
        if l.startswith('Name of Fund Manager'):
            cur = {'name': None, 'since': None, 'role': None}; mgrs.append(cur)
            j += 1
            nm = []
            while j < len(blk) and not blk[j].startswith('Total Experience'):
                nm.append(blk[j]); j += 1
            full = ' '.join(nm)
            m = re.match(r'^(.*?)\s*\((.*)\)\s*$', full)
            if m: full, cur['role'] = m.group(1).strip(), m.group(2).strip()
            cur['name'] = full
            continue
        if l.startswith('Managing Since') and cur is not None:
            v = blk[j+1] if j+1 < len(blk) else ''
            try: cur['since'] = datetime.datetime.strptime(v, '%d %B %Y').strftime('%Y-%m-%d')
            except ValueError: notes.append(f'{name}: unparsed date {v!r}')
            j += 2; continue
        j += 1
    if not mgrs: notes.append(f'{name} (p{i+1}): Fund Manager Details block is empty in the document')
    schemes.append({'scheme': name, 'page': i+1, 'managers': mgrs})
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers'); print(notes)
