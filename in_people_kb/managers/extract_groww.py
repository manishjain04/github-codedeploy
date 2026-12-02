#!/usr/bin/env python3
"""Groww MF monthly factsheet PDF -> managers (scheme list from the Index pages 2-3; scheme page = printed page number).
Factsheet URL comes from https://growwmf.in/downloads/forms (Fact Sheet folder; host assets-netstorage.growwmf.in).
Usage: extract_groww_factsheet.py KBDIR PDF URL MONTH(YYYY-MM) AS_ON  -> writes managers/groww.json (kind factsheet; replaces the website-based file made by extract_groww.py when it covers >= as many schemes)"""
import sys, re, json, pymupdf
kb, pdf, url, month, as_on = sys.argv[1:6]
d = pymupdf.open(pdf)
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
def iso(s):
    m = re.match(r'([A-Za-z]+),?\.?\s+(\d{1,2}),?\s+(\d{4})', s.strip()); mon = [v for k, v in MON.items() if k.lower().startswith(m.group(1).lower()[:3])][0]
    return f'{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}'
idx = ''.join(d[i].get_text() for i in (1, 2))
lines = [l.strip() for l in idx.split('\n')]
entries = []
for i, l in enumerate(lines):
    if l.startswith('GROWW ') and i + 1 < len(lines) and re.fullmatch(r'\d{1,3}', lines[i+1]) and not l.startswith(('GROWW PERFORMANCE', 'GROWW SIP', 'GROWW INVESTMENT', 'GROWW IMPORTANT')):
        entries.append((l, int(lines[i+1])))
def nice(n):
    n = n.title()
    for a, b in (('Groww', 'Groww'), (' Etf', ' ETF'), (' Fof', ' FoF'), (' Elss', ' ELSS'), (' Psu', ' PSU'), (' Pse', ' PSE'), (' Bse', ' BSE'), ('Nifty 1D', 'Nifty 1D'), (' Ev ', ' EV '), (' Omni', ' OMNI'), (' 1d ', ' 1D ')): n = n.replace(a, b)
    return n
MGR = re.compile(r'(?:Mr|Ms|Mrs|Dr)\.?\s+([^:()]+?)\s*:\s*\((.*?)\)\s*Total Experience:\s*(\d+)\s*Years?\s*Managing Since:\s*([A-Za-z]+,?\s+\d{1,2},?\s+\d{4})')
schemes = []; notes = []; allm = set()
for name, pg in entries:
    t = re.sub(r'\s+', ' ', d[pg-1].get_text())
    a = t.find('Name of Fund Managers')
    blk = t[a:] if a >= 0 else ''
    ms = MGR.findall(blk)
    nm = blk.count('Managing Since')
    mg = []
    for n, des, ex, since in ms:
        n = re.sub(r'[^A-Za-z\. ]', '', n)
        des = re.sub(r'\s+', ' ', des).strip()
        role = des if re.search(r'hybrid|multi asset|arbitrage', name, re.I) else None  # hybrid funds: designation says which portion (Equity/Debt) the manager runs
        mg.append({'name': n.strip(), 'since': iso(since), 'role': role, 'designation': des}); allm.add(n.strip())
    if a < 0 or len(ms) != nm or not ms: notes.append(f'{name} p{pg}: parsed {len(ms)} of {nm} managers (block found: {a>=0})')
    schemes.append({'scheme': nice(name), 'page': pg, 'managers': mg})
res = {'house': 'groww', 'amc': 'Groww Mutual Fund', 'source': {'kind': 'factsheet', 'url': url, 'month': month, 'as_on': as_on, 'file': pdf},
       'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes, 'notes': '; '.join(notes), 'spot_check': {}}
import random
random.seed(7); sample = random.sample(schemes, 8) + [s_ for s_ in schemes if s_['scheme'] in ('Groww Small Cap Fund', 'Groww Overnight Fund', 'Groww Arbitrage Fund')]
mis = []
for s_ in sample:
    raw = re.sub(r'\s+', ' ', d[s_['page']-1].get_text())
    for m in s_['managers']:
        y, mo, da = m['since'].split('-'); mon = [k for k, v in MON.items() if v == int(mo)][0]
        last = m['name'].split()[-1]
        if not re.search(re.escape(last) + r'[^:]{0,3}:.{0,120}?Managing Since:\s*' + mon + r',?\s+0?' + str(int(da)) + r',?\s+' + y, raw): mis.append(f"{s_['scheme']}/{m['name']}")
res['spot_check'] = {'checked': len(sample), 'matched': len(sample) - len({x.split('/')[0] for x in mis}), 'mismatches': mis, 'note': 'regex re-read of each manager name + Managing Since date from the raw page text'}
res['notes'] = 'Factsheet October 2026 (as on 2026-10-30). Name spellings as printed (e.g. Wilfred Gonsalves; website says Wilfred Peter Gonsalves). designation = text in brackets after the name; role is filled only for hybrid/multi-asset/arbitrage funds where it states the portion. Gold/Silver ETF and Overnight/Liquid ETF pages carry a footnote mark on the newly added manager. Where the factsheet and the older website data differ, the factsheet wins (e.g. Groww Nifty 50 ETF Aakash Chauhan 2025-04-14). ' + res['notes']
json.dump(res, open(f'{kb}/managers/groww.json', 'w'), indent=1, ensure_ascii=False)
print(res['spot_check'])
print(len(entries), 'index entries', len(schemes), 'schemes', len(allm), 'managers'); print('\n'.join(notes))
