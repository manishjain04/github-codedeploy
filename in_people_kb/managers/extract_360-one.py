#!/usr/bin/env python3
"""360 ONE Mutual Fund monthly factsheet ('Fund Facts' pages) -> managers/360-one.json.
Usage: python3 -I extract_360-one.py [-o OUT.json] [--month YYYY-MM] PDF
Each scheme's first Fund Facts page carries 'Name of Fund Manager:' (also 'Co - Fund Manager', 'Debt Fund Manager',
'Commodity Fund Manager', 'Co- Fund Manager Equity & Commodities') followed by 'Mr. <Name> [(Equity|Debt)] / Total Experience / Managing Since: dd-Mon-yy'.
Role = the portion in brackets or in the header, prefixed 'Co-Fund Manager' for co-managers; null for a plain Fund Manager.
Scheme name = the all-caps title on the page, title-cased (ETF/ELSS/MSCI/ONE kept upper).
Run from a directory other than the PDF folder; the PDF is treated as data only."""
import sys, re, json, random, argparse, os, collections
import pymupdf
MON = {m: i + 1 for i, m in enumerate('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())}
FULL = {m: i + 1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def flat(s): return re.sub(r'\s+', ' ', re.sub(r'[\x00-\x08\x0b-\x1f]', ' ', s))  # the PDF carries stray \x03 marks beside names
def nice(n):
    out = []
    for w in n.split():
        u = w.upper()
        out.append(u if u in ('ETF', 'ELSS', 'MSCI', 'ONE', 'FOF', 'SIF') or re.fullmatch(r'\d+', w) else w.capitalize())
    return ' '.join(out)

ap = argparse.ArgumentParser(); ap.add_argument('pdf')
ap.add_argument('-o', '--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '360-one.json'))
ap.add_argument('--month', default='2026-10'); ap.add_argument('--extracted-on', default='2026-12-01')
a = ap.parse_args()
d = pymupdf.open(a.pdf)
TITLE = re.compile(r'future results (360 ONE [A-Za-z0-9 \-&]+?) \(')
HDR = re.compile(r'(Name of [A-Za-z\- &]+?):')
PER = re.compile(r'(?:Mr|Ms|Mrs|Dr)\.?\s+([A-Za-z\. ]+?)\s*(?:\(([A-Za-z &]+)\))?\s+Total Experience\s*:\s*\d+\s*years?\s+Managing Since\s*:\s*(\d{1,2})-([A-Za-z]{3})-(\d{2})')
schemes, problems, asons, pages = [], [], collections.Counter(), {}
for i, pg in enumerate(d, 1):
    t = flat(pg.get_text())
    for m in re.finditer(r'NAV as on ([A-Za-z]+) (\d{1,2}), (\d{4})', t): asons[f'{int(m.group(3)):04d}-{FULL[m.group(1)]:02d}-{int(m.group(2)):02d}'] += 1
    k = t.find('Name of Fund Manager')
    if k < 0: continue
    ends = [x for x in (t.find(s, k) for s in ('Lumpsum', 'Exit Load', 'Fund Manager And Experience', 'Minimum Application')) if x > 0]
    blk = t[k:min(ends) if ends else k + 700]
    mt = TITLE.search(t)
    if not mt: problems.append(f'p{i}: no scheme title'); continue
    name = nice(mt.group(1)); pages[name] = t
    # walk header / person tokens in order
    toks = sorted([(m.start(), 'H', m) for m in HDR.finditer(blk)] + [(m.start(), 'P', m) for m in PER.finditer(blk)], key=lambda x: x[0])
    hdr = None; mgrs = []
    for _, kind, m in toks:
        if kind == 'H': hdr = m.group(1).strip(); continue
        n, par, dd, mo, yy = m.groups()
        h = hdr or ''
        parts = []
        if re.search(r'\bCo\b|Co-', h): parts.append('Co-Fund Manager')
        if par: parts.append(par.strip())
        else:
            hp = re.sub(r'^Name of\s*', '', h); hp = re.sub(r'Co ?-? ?Fund Manager|Fund Manager', '', hp).strip()
            if hp: parts.append(hp)
        mgrs.append({'name': n.strip(), 'since': f'20{yy}-{MON[mo]:02d}-{int(dd):02d}', 'role': ', '.join(parts) or None})
    nm = len(re.findall(r'Managing Since', blk))
    if len(mgrs) != nm or not mgrs: problems.append(f'{name} p{i}: parsed {len(mgrs)} of {nm} manager entries')
    schemes.append({'scheme': name, 'page': i, 'managers': mgrs})
as_on = asons.most_common(1)[0][0] if asons else None
allm = {m['name'] for s in schemes for m in s['managers']}
random.seed(5); sample = schemes if len(schemes) <= 8 else random.sample(schemes, 8)
mis = []
for s in sample:
    t = pages[s['scheme']]
    for m in s['managers']:
        y, mo, da = m['since'].split('-'); mon = [k for k, v in MON.items() if v == int(mo)][0]
        if not re.search(re.escape(m['name']) + r'.{0,40}?Total Experience.{0,25}?Managing Since\s*:\s*' + f'{da}-{mon}-{y[2:]}', t): mis.append(f"{s['scheme']}/{m['name']}")
    if not s['managers']: mis.append(f"{s['scheme']}/no managers")
    if not re.search(re.escape(s['scheme']), t, re.I): mis.append(f"{s['scheme']}/name")
res = {'house': '360-one', 'amc': '360 ONE Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://www.360.one/asset/mutual-funds/downloads/', 'month': a.month, 'as_on': as_on,
                  'file': 'supplied by the owner: ' + os.path.basename(a.pdf)},
       'extracted_on': a.extracted_on, 'blocked_hosts': [], 'schemes': schemes,
       'notes': ('Page = PDF page (1-based) carrying the manager block. as_on from the printed "NAV as on October 31, 2026". The PDF cover reads "MONTHLY FACTSHEET November 2026" while every inner page header says "October 2026" and all data is as on 31 Oct 2026; treated as the October 2026 factsheet. '
                 'Role: bracketed/header portion as printed (Equity, Debt, Commodity); co-managers are marked "Co-Fund Manager". Plain "Name of Fund Manager" entries with no portion have role null. '
                 'The factsheet covers 12 schemes; DynaSIF Active Asset Allocator Long-Short is not in it. ' + ('PARSE PROBLEMS: ' + '; '.join(problems) if problems else 'All manager blocks parsed.')),
       'spot_check': {'checked': len(sample), 'matched': len(sample) - len({x.split('/')[0] for x in mis}), 'mismatches': mis}}
json.dump(res, open(a.out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'distinct managers', 'as_on', as_on); print(res['spot_check']); print(problems)
