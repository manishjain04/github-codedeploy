#!/usr/bin/env python3
"""Mirae Asset MF factsheets (active + passive PDFs) -> managers json.
Usage: extract_mirae.py out.json month(YYYY-MM) as_on(YYYY-MM-DD) active.pdf active_url passive.pdf passive_url
Scheme pages = pages containing 'Fund Managers:'; names come from each page's title, spelled as in the index."""
import sys, re, json
import pymupdf as fitz
out, month, as_on, apdf, aurl, ppdf, purl = sys.argv[1:8]
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def pdate(s):
    m = re.match(r'(\d+)(?:st|nd|rd|th)?\s+(\w+?)\.?,?\s+(\d{4})', s.strip())
    mon = [v for k, v in MON.items() if k.lower().startswith(m.group(2).lower()[:3])][0]
    return f'{int(m.group(3)):04d}-{mon:02d}-{int(m.group(1)):02d}'
def clean(n):
    former = None
    m = re.search(r'\((Erstwhile|Formerly)[^)]*\)?', n)
    if m: former = m.group(0).strip('() '); n = n[:m.start()]
    n = re.sub(r'\(NSE Symbol.*?\)', '', n)
    return n.replace('*', '').strip(), former
SKIP = re.compile(r'Snapshot|Fund Facts|Performance|Riskometer', re.I)
MGR = re.compile(r'(Mr\.|Ms\.|Mrs\.)\s+([A-Za-z\. ]+?)\s*(?:\(([^)]*)\))?\s*Total Experience:\s*(\d+)\s*years?\s*Managing Since:\s*([A-Za-z0-9 ,\.]+?)(?=\s*(?:Mr\.|Ms\.|Mrs\.|Market Maker|Lump|Minimum|$))', re.S)
schemes = []; notes = []; allm = set()
for pdf, url in ((apdf, aurl), (ppdf, purl)):
    d = fitz.open(pdf)
    toc = '\n'.join(d[i].get_text() for i in range(2, 4) if 'INDEX' in d[i].get_text()[:20])
    names = [l.strip() for l in toc.split('\n') if l.startswith('Mirae Asset') and not SKIP.search(l)]
    pages = [i for i, p in enumerate(d) if 'Fund Managers:' in p.get_text()]
    if len(names) != len(pages):
        notes.append(f'{pdf}: index has {len(names)} schemes but {len(pages)} scheme pages; matched by order may be wrong')
    # name each page by its own printed title (large type at the top): page order need not follow index order
    key = lambda x: re.sub(r'[^a-z0-9]', '', x.lower().replace('&', 'and'))
    index = {key(clean(n)[0]): clean(n) for n in names}
    used = set()
    for i in pages:
        t = d[i].get_text()
        title = ' '.join(sp['text'] for b in d[i].get_text('dict')['blocks'] for l in b.get('lines', []) for sp in l['spans']
                         if sp['bbox'][1] < 60 and sp['size'] > 12)
        title = re.sub(r'\s+', ' ', title).strip()
        k = key(clean(title)[0])
        if k in index:
            name, former = index[k]; used.add(k)
        else:
            name, former = title, None
            notes.append(f'p{i+1} of {pdf.split("/")[-1]}: page title {title!r} not found in the index')
        m = re.search(r'Fund Managers:(.*?)(?:Lump sum|Market Maker|Minimum Investment)', t, re.S)
        blk = re.sub(r'\s+', ' ', m.group(1)) if m else ''
        ia = re.search(r'Allotment:\s*\n\s*(\d+\w*\s+\w+\.?,?\s+\d{4})', t)
        incep = pdate(ia.group(1)) if ia else None
        mgrs = []
        for g in MGR.finditer(blk):
            name_m = g.group(2).strip(); role = g.group(3)
            sn = g.group(5).strip()
            if sn.lower().startswith('inception'):
                since = incep; mg = {'name': name_m, 'since': since, 'role': role, 'since_text': 'Inception'}
            else:
                mg = {'name': name_m, 'since': pdate(sn), 'role': role}
            mgrs.append(mg); allm.add(name_m)
        if not mgrs or blk.count('Managing Since') != len(mgrs):
            notes.append(f'{name}: parsed {len(mgrs)} of {blk.count("Managing Since")} managers: {blk[:150]}')
        s = {'scheme': name, 'page': i + 1, 'source_file': pdf.split('/')[-1], 'managers': mgrs}
        if former: s['former_name_note'] = former
        schemes.append(s)
    for k in set(index) - used:
        notes.append(f'{pdf.split("/")[-1]}: in the index but no page title matched: {index[k][0]}')
res = {'house': 'mirae', 'amc': 'Mirae Asset Mutual Fund',
       'source': {'kind': 'factsheet', 'url': aurl, 'month': month, 'as_on': as_on, 'file': apdf,
                  'also': {'url': purl, 'file': ppdf}},
       'extracted_on': '2026-12-25', 'blocked_hosts': [], 'schemes': schemes,
       'notes': '; '.join(notes), 'spot_check': {}}
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes;', len(allm), 'managers;', sum(1 for s in schemes if not s['managers']), 'empty')
print('\n'.join(notes))
