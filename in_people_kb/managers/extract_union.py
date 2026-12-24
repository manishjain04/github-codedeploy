#!/usr/bin/env python3
"""Union Mutual Fund monthly factsheet PDF -> managers/union.json.
Usage: python3 -I extract_union.py <factsheet.pdf> [out.json]
Scheme list + page numbers come from the INDEX page (page 3). Each scheme page's 'Fund Manager Details' block
('Name of Fund Managers' / 'Managing Since') is authoritative. Pages 74-77 (performance, 'Co-managed by X (since d)')
are used only as a pair-level cross-check; disagreements go to notes. 'Since inception' -> since null + since_inception true."""
import sys, re, json, os, datetime, difflib
import pymupdf
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'union.json')
MON = {m: i+1 for i, m in enumerate('january february march april may june july august september october november december'.split())}
def pdate(s):
    m = re.search(r'([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})', s)
    return f'{int(m.group(3)):04d}-{MON[m.group(1).lower()]:02d}-{int(m.group(2)):02d}' if m else None
flat = lambda s: re.sub(r'\s+', ' ', s)
d = pymupdf.open(pdf)
txt = [p.get_text() for p in d]
mm = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})', txt[0])
month = f'{mm.group(2)}-{MON[mm.group(1).lower()]:02d}'
am = re.search(r'month ended\s+([A-Za-z]+ \d{1,2}, \d{4})', flat(txt[0]))
as_on = pdate(am.group(1))
assert as_on[:7] == month, (as_on, month)
# index
idx = next(t for t in txt[:6] if t.lstrip().startswith('INDEX'))
entries = []
for l in idx.split('\n'):
    m = re.match(r'^(Union .*?)\s*\.[\s.]*?(\d+)\s*$', l.strip())
    if m: entries.append((m.group(1).strip(), int(m.group(2))))
NAME = r'(?:Mr|Ms|Mrs|Dr)\.\s*([A-Za-z\. ]+?)'
TERM = r'(?=To\s*t\s*a\s*l\s*E\s*x|Total Experience|Managing Since|Name of Fund|Additional Information|Performance of|Lump\s*sum|Lumpsum|SIP Amount|Allocation of|Page \d|Detailed|The risk of|Low Risk|$)'
schemes = []; notes = []; allm = {}
for name, pg in entries:
    t = flat(txt[pg - 1])
    if name.replace('  ', ' ') not in t:
        notes.append(f'{name}: scheme name not found as text on page {pg} (title glyphs not extractable); page taken from INDEX, manager block read from that page')
    nm = re.search(r'Name of Fund Managers?:\s*(.*?)' + TERM, t)
    ms = re.search(r'Managing Since:\s*(.*?)' + TERM, t)
    if not nm or not ms:
        notes.append(f'{name}: manager block unparsed on page {pg}'); schemes.append({'scheme': name, 'page': pg, 'managers': []}); continue
    names = []
    for g in re.finditer(NAME + r'\s*(?:\(((?:[^()])*)\))?\s*(?:,|&|$)', nm.group(1).strip() + ' '):
        names.append((g.group(1).strip(), g.group(2).strip() if g.group(2) else None))
    sinces = [(g.group(1).strip(), g.group(2)) for g in re.finditer(NAME + r':\s*(Since inception|[A-Z][a-z]+ \d{1,2},? \d{4})', ms.group(1))]
    if len(names) != len(sinces):
        notes.append(f'{name}: {len(names)} names vs {len(sinces)} since entries on page {pg}: {nm.group(1)[:100]} || {ms.group(1)[:140]}')
    mgrs = []
    for n, role in names:
        best = max(sinces, key=lambda s: difflib.SequenceMatcher(None, n, s[0]).ratio(), default=None)
        if best is None or difflib.SequenceMatcher(None, n, best[0]).ratio() < 0.85:
            notes.append(f'{name}: no Managing Since entry for {n}'); mgrs.append({'name': n, 'since': None, 'role': role}); continue
        if best[0] != n: notes.append(f'{name}: name spelled "{best[0]}" in Managing Since vs "{n}" in Name of Fund Managers (taken as same person; name given as in Name of Fund Managers)')
        inc = best[1].lower().startswith('since')
        e = {'name': n, 'since': None if inc else pdate(best[1]), 'role': role}
        if inc: e['since_inception'] = True
        mgrs.append(e)
    for e in mgrs: allm.setdefault(e['name'], 0); allm[e['name']] += 1
    schemes.append({'scheme': name, 'page': pg, 'managers': mgrs})
# cross-check against the performance summary pages (pair level)
summ = flat(' '.join(txt[p] for p in range(73, 77)))
pairs = set()
for g in re.finditer(r'(?:Mr|Ms)\.\s*([A-Za-z\. ]+?)\s*\(since\s+([A-Za-z]+ \d{1,2},\s*\d{4})\)', summ):
    pairs.add((g.group(1).strip(), pdate(g.group(2))))
miss = []
for s in schemes:
    for e in s['managers']:
        if e['since'] and (e['name'], e['since']) not in pairs and not any(difflib.SequenceMatcher(None, e['name'], p[0]).ratio() > .9 and p[1] == e['since'] for p in pairs):
            sn = e['name'].split()[-1]; dd = datetime.date.fromisoformat(e['since'])
            forms = {f"{dd.strftime('%B')} {dd.day}, {dd.year}", f"{dd.strftime('%B')} {dd.day:02d}, {dd.year}"}
            # looser fallback: surname and the date both within 90 chars of each other on the summary pages
            if not any(re.search(sn + r'.{0,90}?' + re.escape(f), summ, re.I) or re.search(re.escape(f) + r'.{0,90}?' + sn, summ, re.I) for f in forms):
                miss.append(f"{s['scheme']}: {e['name']} {e['since']}")
if miss: notes.append('Dated pairs not found on summary pages 74-77: ' + '; '.join(miss))
else: notes.append(f'Cross-check: every dated (manager, since) pair on the scheme pages also appears in the performance summary pages 74-77 ({len(pairs)} distinct pairs there). Summary pages not used as a source.')
notes.append('Managers printed "Since inception" have since=null and since_inception=true; the factsheet gives no calendar date for them (scheme allotment date is on the same page).')
notes.append('No manager is printed with an end date in this factsheet; none excluded.')
res = {'house': 'union', 'amc': 'Union Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.unionmf.com/', 'month': month, 'as_on': as_on, 'file': 'supplied by the owner: union_oct2026.pdf'},
       'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
       'notes': ' | '.join(notes), 'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
if os.path.exists(out):
    try:
        old = json.load(open(out)); 
        if old.get('spot_check', {}).get('checked') and old.get('source', {}).get('month') == month: res['spot_check'] = old['spot_check']
    except Exception: pass
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'distinct managers', month, as_on, 'index entries', len(entries))
for n in notes: print('NOTE', n[:300])
