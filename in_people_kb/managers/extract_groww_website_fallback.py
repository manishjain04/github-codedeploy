#!/usr/bin/env python3
"""Groww MF: factsheet PDFs sit on assets-netstorage.growwmf.in (blocked), so read the scheme pages on growwmf.in
(Next.js __NEXT_DATA__ -> mfData.fundManagerDetailsList). Crawl from seed pages via searchId links.
Usage: extract_groww.py KBDIR"""
import sys, re, json, time, subprocess, os
kb = sys.argv[1]
d = f'{kb}/factsheets/groww/schemes'; os.makedirs(d, exist_ok=True)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
def get(slug):
    p = f'{d}/{slug}.html'
    if not os.path.exists(p) or os.path.getsize(p) < 5000:
        time.sleep(2)
        subprocess.run(['curl','-sL','-m','30','-A',UA,'-o',p,f'https://growwmf.in/mutual-funds/{slug}'])
    return open(p, errors='ignore').read()
seen = {}; queue = ['groww-large-cap-fund-direct-growth','groww-nifty-50-etf','groww-bse-power-etf','groww-aggressive-hybrid-fund-direct-growth']
# seeds: also every searchId on the home page (schemes not cross-linked from other scheme pages) and any slugs given on the command line
hp = f'{kb}/factsheets/groww/home.html'
if not os.path.exists(hp): subprocess.run(['curl','-sL','-m','30','-A',UA,'-o',hp,'https://growwmf.in/'])
queue += sorted(set(re.findall(r'"searchId":"([a-z0-9-]+)"', open(hp, errors='ignore').read()))) + sys.argv[2:]
bad = []
while queue:
    s = queue.pop(0).strip()
    if s in seen or not re.fullmatch(r'[a-z0-9-]+', s): continue
    t = get(s)
    m = re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', t, re.S)
    if not m: bad.append(s); seen[s] = None; continue
    mf = json.loads(m.group(1))['props']['pageProps'].get('mfData')
    if not mf: bad.append(s); seen[s] = None; continue
    seen[s] = mf
    for l in re.findall(r'/mutual-funds/([a-z0-9-]+)', t): queue.append(l)
    for f in mf.get('otherFundList') or []: queue.append(f.get('searchId'))
    for fm in mf.get('fundManagerDetailsList') or []:
        for f in fm.get('fundManagerOtherFunds') or []: queue.append(f.get('searchId'))
    queue = [q.strip() for q in queue if q and q.strip() not in seen]
PLAN = re.compile(r'\s*-?\s*\b(Direct|Regular)\b.*$', re.I)
groups = {}
for s, mf in seen.items():
    if not mf: continue
    base = re.sub(r'\s+', ' ', PLAN.sub('', mf['fundName'])).strip()
    ms = [(fm['fundManagerOrder'], fm['fundManagerName'], fm.get('fundManagerStartDate'), fm.get('fundManagerEndDate')) for fm in mf.get('fundManagerDetailsList') or []]
    g = groups.setdefault(base, {'slugs': [], 'mgrs': []})
    g['slugs'].append(s); g['mgrs'].append(sorted(ms, key=lambda x: int(x[0] or 0)))
schemes = []; notes = []; allm = set()
for base, g in sorted(groups.items()):
    ref = g['mgrs'][0]
    if any([(a[1],a[2]) for a in x] != [(a[1],a[2]) for a in ref] for x in g['mgrs']): notes.append(f'{base}: plans differ in manager list')
    mg = []
    for o, n, st, en in ref:
        if en and en != 'None': continue
        mg.append({'name': n, 'since': st, 'role': None}); allm.add(n)
    schemes.append({'scheme': base, 'page': None, 'source_url': f'https://growwmf.in/mutual-funds/{g["slugs"][0]}', 'plans_seen': g['slugs'], 'managers': mg})
    if not mg: notes.append(f'{base}: no current manager listed')
if bad: notes.append('pages without data: ' + ', '.join(bad))
res = {'house': 'groww', 'amc': 'Groww Mutual Fund',
 'source': {'kind': 'website', 'url': 'https://growwmf.in/mutual-funds/', 'month': '2026-12', 'as_on': '2026-12-01', 'file': f'{d}/'},
 'extracted_on': '2026-12-01', 'blocked_hosts': ['assets-netstorage.growwmf.in', 'cms-resources.growwmf.in'],
 'schemes': schemes, 'notes': 'Factsheet PDFs and all statutory-disclosure files are hosted on assets-netstorage.growwmf.in (blocked, 403); statutory-disclosure page lists no Factsheet folder. Data read from per-scheme pages on growwmf.in (fundManagerDetailsList: name + fundManagerStartDate, entries with an end date dropped). Plan variants (Direct/Regular, Growth/IDCW) merged under one scheme name with the plan suffix stripped; website names are "<Scheme> Direct Growth". ' + '; '.join(notes), 'spot_check': {}}
json.dump(res, open(f'{kb}/managers/groww.json', 'w'), indent=1, ensure_ascii=False)
print(len(seen), 'pages', len(schemes), 'schemes', len(allm), 'managers'); print('\n'.join(notes))
