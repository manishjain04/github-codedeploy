#!/usr/bin/env python3
"""JM Financial Mutual Fund monthly factsheet PDF -> managers/jm.json.
Usage: python3 -I extract_jm.py <factsheet.pdf> [out.json]
Scheme list comes from the INDEX page (names only; its printed page numbers are not PDF pages and one range is
mis-printed). Each scheme's PDF page is the one carrying both the scheme-name line and the 'Name of the Fund Managers /
Total Experience / Managing Since' table; that table is authoritative. The 'Scheme Summary' pages 2-4 (names, no dates)
are used only as a cross-check of the manager set; disagreements go to notes.
Managing Since is month-year only ('Apr 2025') -> 'YYYY-MM'. The bracket after a name is kept: role = bracket text unless
it is plain 'Co Fund Manager' (then role null, designation 'Co Fund Manager')."""
import sys, re, json, os
import pymupdf
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jm.json')
MON = {m[:3]: i+1 for i, m in enumerate('january february march april may june july august september october november december'.split())}
flat = lambda s: re.sub(r'\s+', ' ', s).strip()
d = pymupdf.open(pdf)
txt = [p.get_text() for p in d]
c = flat(txt[0])
mm = re.search(r'(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4}) \(Details as on ([A-Za-z]+) (\d{1,2}), (\d{4})\)', c)
month = f'{mm.group(2)}-{MON[mm.group(1)[:3].lower()]:02d}'
as_on = f'{int(mm.group(5)):04d}-{MON[mm.group(3)[:3].lower()]:02d}-{int(mm.group(4)):02d}'
# index
idx_i = next(i for i, t in enumerate(txt[:10]) if t.lstrip().startswith('INDEX') and 'Contents' in t)
sec = txt[idx_i].split('Equity Funds', 1)[1].split('Others', 1)[0]
names = [l.strip() for l in sec.split('\n') if l.strip().startswith('JM ')]
# scheme pages
schemes = []; notes = []; allm = set()
def pm(s):
    m = re.match(r'([A-Z][a-z]{2}) (\d{4})$', s.strip()); return f'{m.group(2)}-{MON[m.group(1).lower()]:02d}' if m else None
for name in names:
    pg = next((i for i, t in enumerate(txt) if i > idx_i and 'Name of the Fund' in t and name in [l.strip() for l in t.split('\n')]), None)
    if pg is None:
        notes.append(f'{name}: no page with the name line and a manager table'); schemes.append({'scheme': name, 'page': None, 'managers': []}); continue
    t = flat(txt[pg])
    blk = re.search(r'Name of the Fund Managers? Total Experience Managing Since (.*?) Fund Details', t)
    if not blk: notes.append(f'{name}: manager table unparsed on page {pg+1}'); schemes.append({'scheme': name, 'page': pg+1, 'managers': []}); continue
    mgrs = []
    rest = blk.group(1)
    ents = list(re.finditer(r'(?:Mr|Ms|Mrs)\.\s*([A-Za-z\. ]+?)\s*(?:\(([^)]*)\))?\s*(\d+)\s*[Yy]ears\s*([A-Z][a-z]{2} \d{4})', rest))
    if ''.join(e.group(0) for e in ents).replace(' ', '') != rest.replace(' ', ''):
        notes.append(f'{name}: manager table has text the parser did not consume: {rest[:200]}')
    for e in ents:
        br = flat(e.group(2)) if e.group(2) else None
        co = br is not None and re.fullmatch(r'Co[- ]Fund Manager', br, re.I) is not None
        g = {'name': e.group(1).strip(), 'since': pm(e.group(4)), 'role': None if (br is None or co) else br}
        if br: g['designation'] = br
        mgrs.append(g); allm.add(g['name'])
    schemes.append({'scheme': name, 'page': pg + 1, 'managers': mgrs})
# cross-check with summary pages 2-4: manager name sets
summ = flat(' '.join(txt[1:4]))
for s in schemes:
    base = re.sub(r' Fund$', '', s['scheme'])
    m = re.search(re.escape(base) + r' Fund\b.{0,90}?Fund Manager: (.*?) Category', summ)
    if not m: notes.append(f"{s['scheme']}: not located on summary pages 2-4 for cross-check"); continue
    sn = {re.sub(r'\.$', '', x.strip()) for x in re.findall(r'(?:Mr|Ms|Mrs)\.\s*([A-Za-z\. ]+?)\s*(?=\(|Co-Fund|Mr\.|Ms\.|$)', m.group(1) + ' ')}
    sn = {re.sub(r'\s+', ' ', x).strip(' .') for x in sn}
    pn = {x['name'] for x in s['managers']}
    sn2 = sn | {n for n in pn if n in m.group(1)}  # a name printed without Mr./Ms. (e.g. Multi Asset 'Asit Bhandarkar')
    if sn2 != pn: notes.append(f"{s['scheme']}: summary page names {sorted(sn2)} differ from scheme page names {sorted(pn)}; scheme page used")
if not any('differ from' in n or 'cross-check' in n for n in notes): notes.append('Cross-check: manager name sets on the Scheme Summary pages 2-4 equal those in each scheme-page table for all schemes (summary pages carry no dates).')
notes.append('Managing Since is printed as month and year only (e.g. "Apr 2025"), so since is YYYY-MM. No manager is printed with an end date; none excluded. "designation" is the bracket printed after the name; role is that text except for plain "Co Fund Manager" (role null).')
res = {'house': 'jm', 'amc': 'JM Financial Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.jmfinancialmf.com/', 'month': month, 'as_on': as_on, 'file': 'supplied by the owner: jm_nov2026.pdf'},
       'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
       'notes': ' | '.join(notes), 'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
if os.path.exists(out):
    try:
        old = json.load(open(out))
        if old.get('spot_check', {}).get('checked') and old.get('source', {}).get('month') == month: res['spot_check'] = old['spot_check']
    except Exception: pass
json.dump(res, open(out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'distinct managers', month, as_on, 'index', len(names))
for n in notes: print('NOTE', n[:400])
