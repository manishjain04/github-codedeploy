#!/usr/bin/env python3
"""Navi Mutual Fund monthly factsheets (separate Active and Passive PDFs) -> managers/navi.json.
Usage: python3 -I extract_navi.py [-o OUT.json] [--month YYYY-MM] PDF [PDF ...]
Each scheme has one page with a 'Fund Manager And Experience' block:
   Mr. <Name> / Total Experience : N Years / Managing Since : <Month d, yyyy> [till <Month d, yyyy>]
A manager with a 'till' date has LEFT the scheme and is not a current manager: he is left out of `managers` and
listed in `notes`. Scheme name = most frequent 'Navi ... Fund/FoF/FOF' phrase on the page.
Run from a directory other than the PDF folder; the PDFs are treated as data only."""
import sys, re, json, random, argparse, os, collections
import pymupdf

MON = {m: i + 1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
DATE = r'([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})'
def iso(mon, d, y): return f'{int(y):04d}-{MON[mon]:02d}-{int(d):02d}'
def flat(s): return re.sub(r'\s+', ' ', s)

ap = argparse.ArgumentParser()
ap.add_argument('pdfs', nargs='+')
ap.add_argument('-o', '--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'navi.json'))
ap.add_argument('--month', default='2026-10')
ap.add_argument('--extracted-on', default='2026-12-01')
a = ap.parse_args()

NAME = re.compile(r'Navi [A-Za-z0-9&:\.\- ]+?(?:Fund|FoF|FOF)\b')
MGR = re.compile(r'(?:Mr|Ms|Mrs|Dr)\.?\s+(.+?)\s+Total Experience\s*:\s*([\d\.]+)\s*Years?\s+Managing Since\s*:\s*' + DATE + r'(?:\s*\.?\s*till\s+' + DATE + r')?')
schemes, ended, problems, asons, allfiles = [], [], [], collections.Counter(), []
raw_pages = {}
for pdf in a.pdfs:
    d = pymupdf.open(pdf); tag = os.path.basename(pdf); allfiles.append(tag)
    for i, pg in enumerate(d, 1):
        t = flat(pg.get_text())
        for m in re.finditer(r'As of ' + DATE, t): asons[iso(*m.groups())] += 1
        k = t.find('Name of Fund Managers') if 'Name of Fund Managers' in t else t.find('Name Of Fund Managers')
        if k < 0: continue
        raw_pages[(tag, i)] = t
        names = collections.Counter(m.group(0).strip() for m in NAME.finditer(t))
        name = names.most_common(1)[0][0] if names else None
        e = t.find('Minimum Investment', k); blk = t[k:e if e > 0 else k + 900]
        nm = len(re.findall(r'Managing Since', blk)); ms = MGR.findall(blk)
        if not name or len(ms) != nm or not ms: problems.append(f'{tag} p{i}: name={name!r} parsed {len(ms)} of {nm} manager entries')
        cur = []
        for n, ex, m1, d1, y1, m2, d2, y2 in ms:
            if m2: ended.append((n.strip(), iso(m1, d1, y1), iso(m2, d2, y2), name)); continue
            cur.append({'name': n.strip(), 'since': iso(m1, d1, y1), 'role': None})
        schemes.append({'scheme': name, 'page': i, 'doc': tag, 'managers': cur})
as_on = asons.most_common(1)[0][0] if asons else None
allm = {m['name'] for s in schemes for m in s['managers']}

# spot check: 8 random schemes (all if fewer): re-read name + date straight from the raw page text
random.seed(11); sample = schemes if len(schemes) <= 8 else random.sample(schemes, 8)
mis = []
for s in sample:
    t = raw_pages[(s['doc'], s['page'])]
    for m in s['managers']:
        y, mo, da = m['since'].split('-'); mon = [k for k, v in MON.items() if v == int(mo)][0]
        if not re.search(re.escape(m['name']) + r'\s+Total Experience.{0,40}?Managing Since\s*:\s*' + mon + r'\s+0?' + str(int(da)) + r',?\s+' + y + r'(?!\s*\.?\s*till)', t):
            mis.append(f"{s['scheme']}/{m['name']}")
    if not s['managers']: mis.append(f"{s['scheme']}/no current manager")
    if s['scheme'] not in t: mis.append(f"{s['scheme']}/name")
res = {'house': 'navi', 'amc': 'Navi Mutual Fund',
       'source': {'kind': 'factsheet', 'url': 'https://navi.com/mutual-fund/downloads', 'month': a.month, 'as_on': as_on,
                  'file': 'supplied by the owner: ' + ' + '.join(allfiles)},
       'extracted_on': a.extracted_on, 'blocked_hosts': [], 'schemes': schemes,
       'notes': ('Page = PDF page (1-based) of the file named in `doc`. as_on from the printed "Data: As of ..." line (NAVs are as on 30-Oct-2026 / 31-Oct-2026). '
                 'Only CURRENT managers are listed: factsheet entries carrying a "till <date>" end date are former managers and are excluded (' + str(len(ended)) + ' entries): ' + '; '.join(f'{n} since {a_} till {b_} on {sum(1 for e in ended if e[:3] == (n, a_, b_))} scheme(s)' for n, a_, b_ in sorted({e[:3] for e in ended})) + '. '
                 'Because of that, Navi Aggressive Hybrid Fund shows one current manager although the page prints three names. '
                 'No portion-specific roles are printed, so role is null throughout. ' + ('PARSE PROBLEMS: ' + '; '.join(problems) if problems else 'All manager blocks parsed.')),
       'spot_check': {'checked': len(sample), 'matched': len(sample) - len({x.split('/')[0] for x in mis}), 'mismatches': mis}}
json.dump(res, open(a.out, 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', len(allm), 'distinct current managers', 'as_on', as_on); print(res['spot_check']); print(problems)
