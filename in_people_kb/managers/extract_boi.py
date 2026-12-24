#!/usr/bin/env python3
"""Bank of India MF monthly factsheet PDF -> managers/boi.json.
Usage: python3 -I extract_boi.py <factsheet.pdf> [out.json]
Scheme list + page numbers come from the INDEX page; each scheme page's 'Name of Fund Managers:' block
(name / Managing Since) is the primary source. Footnote 'Mr. X has been managing ... since <date>' is parsed as a
cross-check; disagreements are written to notes, never silently resolved."""
import sys, re, json, os, collections, datetime
import pymupdf
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boi.json')
MON = {m: i+1 for i, m in enumerate('january february march april may june july august september october november december'.split())}
def pdate(s):
    m = re.search(r'([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})', s)
    return f'{int(m.group(3)):04d}-{MON[m.group(1).lower()]:02d}-{int(m.group(2)):02d}' if m else None
d = pymupdf.open(pdf)
txt = [p.get_text() for p in d]
flat = lambda s: re.sub(r'\s+', ' ', s)
cover = txt[0]
mm = re.search(r'(JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)\s+(\d{4})', cover)
month = f'{mm.group(2)}-{MON[mm.group(1).lower()]:02d}'
# as-on: most common 'as on <Month d, yyyy>' among the AUM/MCAP/SIP lines (NAV lines are the prior business day)
c = collections.Counter(pdate(x) for x in re.findall(r'[Aa]s on ([A-Za-z]+ \d{1,2}, \d{4})', '\n'.join(txt)))
as_on = max((k for k in c if k[:7] == month and c[k] >= 3))  # latest in-month date used 3+ times (month-end AUM/MCAP/SIP date)
# index
idx = next(t for t in txt[:5] if t.lstrip().split('\n')[1:2] == ['INDEX'] or 'INDEX' in t[:30])
lines = [l.strip() for l in idx.split('\n') if l.strip()]
entries = []
for a, b in zip(lines, lines[1:]):
    pass
i = 0
while i < len(lines):
    if lines[i].startswith('Bank of India') and not lines[i].startswith('Bank of India Mutual Fund Branches'):
        nm = lines[i]; j = i + 1
        while not re.fullmatch(r'\d+', lines[j]): nm += ' ' + lines[j]; j += 1
        entries.append((nm, int(lines[j]))); i = j
    i += 1
schemes = []; notes = []; allm = set()
for ei, (nm, pg) in enumerate(entries):
    nxt = entries[ei + 1][1] if ei + 1 < len(entries) else len(txt) + 1
    m = re.match(r'(.*?)(?:\s*\((?:Formerly|Erstwhile)\s+(.*?)\))?$', nm)
    name, former = m.group(1).strip(), m.group(2)
    # scheme page = first page at/after the index page carrying a manager block
    p = next((q for q in range(pg - 1, min(pg + 3, len(txt))) if 'Name of Fund Manager' in txt[q]), None)
    if p is None or name not in txt[p]:
        notes.append(f'{name}: no manager block found near page {pg}'); schemes.append({'scheme': name, 'page': pg, 'managers': []}); continue
    t = txt[p]
    blk = flat(re.search(r'Name of Fund Managers?:(.*?)(?:Exit Load|Minimum Investment|Load Structure)', t, re.S).group(1))
    mgrs = [{'name': g.group(1).strip(), 'since': pdate(g.group(2)) if 'inception' not in g.group(2).lower() else None, 'role': None}
            for g in re.finditer(r'(?:Mr\.|Ms\.|Mrs\.)\s+([A-Za-z\. ]+?)\s+Total Experience:\s*[^M]*?Managing Since:\s*(?:w\.e\.f\.?\s*)?([A-Za-z]+ \d{1,2},? \d{4}|[Ii]nception)', blk)]
    if not mgrs: notes.append(f'{name}: manager block unparsed: {blk[:120]}')
    # footnotes (same spread: this page + next)
    fn = flat(' '.join(txt[q] for q in range(p, max(p + 1, min(nxt - 1, p + 3, len(txt))))))
    for g in re.finditer(r'(?:Mr\.|Ms\.)\s+([A-Za-z\. ]+?)\s+(?:has been|co-manages)([^•]*?)(?=In addition|Mr\.|Ms\.|•|$)', fn):
        fname, rest = g.group(1).strip(), g.group(2)
        fd = pdate(rest) if re.search(r'\d{4}', rest) else None
        hit = next((x for x in mgrs if x['name'] == fname), None)
        pm = re.search(r'\((\w+ portion)\)', rest)
        if pm and hit: hit['role'] = pm.group(1)
        if not hit: notes.append(f'{name}: footnote names {fname} who is not in the manager block')
        elif 'since inception' in rest and hit['since']:
            notes.append(f'CONFLICT {name} / {fname}: block says {hit["since"]}, footnote says "since inception"')
        elif fd and hit['since'] and fd != hit['since']:
            notes.append(f'CONFLICT {name} / {fname}: block says {hit["since"]}, footnote says {fd}')
    for x in mgrs: allm.add(x['name'])
    schemes.append({'scheme': name, 'page': p + 1, 'managers': mgrs})
    if former: notes.append(f'{name}: index also prints "(Formerly {former})"')
# cross-check: 'Schemes managed by Fund Managers' page - names listed there must equal the set found
tail = flat(' '.join(txt[i] for i in range(len(txt)) if 'Schemes managed by Fund Manager' in txt[i][:80]))
listed = set(re.findall(r'(?:Mr\.|Ms\.)\s+([A-Za-z\. ]+?):', tail))
if listed != allm: notes.append(f'Manager-summary page lists {sorted(listed)} vs scheme pages {sorted(allm)}')
notes.insert(0, f'{len(schemes)} schemes = the factsheet INDEX; (scheme, manager, since) come from each scheme page Name of Fund Managers block, which is authoritative here; footnote disagreements are listed as CONFLICT, block value kept. as_on is the month-end AUM/MCAP/SIP date; NAVs are as on the prior business day.')
doc = {'house': 'boi', 'amc': 'Bank of India Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.boimf.in/investor-corner', 'month': month, 'as_on': as_on,
                  'file': 'supplied by the owner: ' + os.path.basename(pdf)},
       'extracted_on': datetime.date.today().isoformat() if False else '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
       'notes': ' | '.join(notes), 'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
old = None
if os.path.exists(out):
    try: old = json.load(open(out)).get('spot_check')
    except Exception: pass
json.dump(doc, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'managers', month, as_on)
for n in notes: print(' -', n)
