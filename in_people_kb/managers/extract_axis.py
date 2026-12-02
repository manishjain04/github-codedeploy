#!/usr/bin/env python3
"""Axis MF factsheet -> managers json. Usage: extract_axis.py factsheet.pdf out.json month(YYYY-MM) url"""
import sys, re, json, datetime
import pymupdf as fitz
pdf, out = sys.argv[1], sys.argv[2]
month = sys.argv[3] if len(sys.argv) > 3 else '2026-10'
url = sys.argv[4] if len(sys.argv) > 4 else ''
d = fitz.open(pdf)
norm = lambda s: re.sub(r'\s+', ' ', s).strip()
# --- TOC: name + printed page, from pages whose text contains '.....'
toc = []
txt = ''
for i in range(2, 8):
    t = d[i].get_text()
    if 'I N D E X' in t or '......' in t or '……' in t:
        txt += '\n' + t
lines = [l.strip() for l in txt.split('\n') if l.strip()]
j = 0
while j < len(lines):
    l = lines[j]
    m = re.match(r'^(.*?)\s*[\.…]{3,}\s*(\d+)?\s*$', l)
    if m and m.group(1).strip():
        name = m.group(1).strip(); pg = m.group(2)
        if pg is None and j + 1 < len(lines) and re.fullmatch(r'\d+', lines[j+1]):
            pg = lines[j+1]; j += 1
        if pg: toc.append((name, int(pg)))
    j += 1
toc = [(n, p) for n, p in toc if not re.search(r'Outlook|Snapshot|Tax Reckoner', n, re.I)]
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def pdate(s):
    m = re.match(r'(\d+)(?:st|nd|rd|th)?\s+(\w+)\s+(\d{4})', s)
    return f'{int(m.group(3)):04d}-{MON[m.group(2)]:02d}-{int(m.group(1)):02d}'
def ddmmyy(s):
    a, b, c = s.split('.'); return f'20{c}-{b}-{a}'
ROW = re.compile(r'((?:Mr\.|Ms\.|Mrs\.|Dr\.)?\s*[A-Z][A-Za-z\.\' ]+?(?:\([^)]*\))?)\s+(\d{1,2})\s+Years?\s+(\d{2}\.\d{2}\.\d{2})')
schemes = []; notes = []
for k, (name, pg) in enumerate(toc):
    end = toc[k+1][1] if k+1 < len(toc) else len(d) + 1
    rng = range(pg - 1, min(end - 1, len(d)))
    table = None; tpage = None; prose = {}
    for i in rng:
        t = norm(d[i].get_text())
        if table is None:
            m = re.search(r'Managing Since (.*?) (?:Minimum Investment|Please refer)', t)
            if m:
                table = m.group(1); tpage = i + 1
        for m in re.finditer(r'([A-Z][A-Za-z\.\' ]+?) is managing the scheme since (\d+\w*\s+\w+\s+\d{4})', t):
            nm = re.sub(r'^.*?(?:Fund\.?|structure\.|[&\.])\s+(?=[A-Z])', '', m.group(1)).strip() if False else m.group(1).strip()
            nm = nm.split('&')[-1].strip()
            nm = re.sub(r'^.*structure\.\s*', '', nm).strip()
            prose.setdefault(nm, pdate(m.group(2)))
    mgrs = []
    if table:
        for m in ROW.finditer(table):
            raw = m.group(1).strip()
            role = None
            rm = re.search(r'\(([^)]*)\)', raw)
            if rm: role = rm.group(1); raw = raw.replace(rm.group(0), '')
            nm = re.sub(r'^(Mr\.|Ms\.|Mrs\.|Dr\.)\s*', '', raw).strip()
            since = ddmmyy(m.group(3))
            ps = prose.get(nm)
            if ps and ps != since: notes.append(f'{name}: {nm} table {since} vs prose {ps}')
            mgrs.append({'name': nm, 'since': ps or since, 'role': role})
    else:
        notes.append(f'{name}: no manager table found in pages {pg}-{end-1}')
    if table and not mgrs: notes.append(f'{name}: table text unparsed: {table[:120]}')
    schemes.append({'scheme': name, 'page': tpage or pg, 'managers': mgrs})
res = {'house': 'axis', 'amc': 'Axis Mutual Fund',
       'source': {'kind': 'factsheet', 'url': url, 'month': month, 'as_on': f'{month}-31', 'file': pdf},
       'extracted_on': '2026-11-30', 'blocked_hosts': [], 'schemes': schemes,
       'notes': '; '.join(notes), 'spot_check': {}}
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes;', sum(1 for s in schemes if not s['managers']), 'empty;', len({m['name'] for s in schemes for m in s['managers']}), 'managers')
print('\n'.join(notes))
