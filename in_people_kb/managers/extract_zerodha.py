#!/usr/bin/env python3
"""Zerodha CASE MF. www.zerodhafundhouse.com 301s to www.zerodhacasefunds.com (now allowed). The monthly factsheet
(assets.zerodhafundhouse.com/offer-documents/factsheet/Factsheet - <Mon> <YY>.pdf, linked from every scheme page's docs[]) is on
assets.zerodhafundhouse.com, which the proxy refuses -> fall back to scheme pages: pageProps.schemeData.fundManager (name, designation;
no since-date on the scheme, careerStartDate is career start so NOT used).
Scheme list: /resources/disclosures __NEXT_DATA__ pageProps.initialSchemes. Usage: extract_zerodha.py KBDIR"""
import sys, re, json, os, subprocess, time
kb = sys.argv[1]; d = f'{kb}/factsheets/zerodha/schemes'; os.makedirs(d, exist_ok=True)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
B = 'https://www.zerodhacasefunds.com'
def get(url, p):
    if not os.path.exists(p) or os.path.getsize(p) < 3000:
        time.sleep(2); subprocess.run(['curl','-sSL','-m','30','-A',UA,'-o',p,url])
    return open(p, errors='ignore').read()
nd = lambda t: json.loads(re.search(r'__NEXT_DATA__[^>]*>(.*?)</script>', t, re.S).group(1))['props']['pageProps']
lst = nd(get(B + '/resources/disclosures', f'{kb}/factsheets/zerodha/d.html'))['initialSchemes']
schemes = []; notes = []; allm = set(); fs_links = set()
for s in lst:
    code = s['schemeCode']; kind = 'etfs' if s.get('category') == 'ETF' else 'mutual-funds'
    url = f"{B}/{kind}/{s['slug']}-{code}"
    try: sd = nd(get(url, f'{d}/{code}.html'))['schemeData']
    except Exception as e: notes.append(f"{s['name']}: page failed ({e})"); schemes.append({'scheme': s['name'], 'page': None, 'source_url': url, 'managers': []}); continue
    fm = sd.get('fundManager') or {}
    mg = [{'name': fm['name'], 'since': None, 'role': None, 'designation': fm.get('designation')}] if fm.get('name') else []
    for m in mg: allm.add(m['name'])
    for x in sd.get('docs') or []:
        if x.get('name') == 'Factsheet': fs_links.add(x['link'])
    if not mg: notes.append(f"{s['name']}: no fundManager")
    schemes.append({'scheme': sd['name'], 'page': None, 'source_url': url, 'managers': mg, 'lastManagerChange': sd.get('lastManagerChange') or None})
res = {'house': 'zerodha', 'amc': 'Zerodha CASE Mutual Fund',
 'source': {'kind': 'website', 'url': B + '/mutual-funds', 'month': '2026-12', 'as_on': '2026-12-01', 'file': d + '/'},
 'extracted_on': '2026-12-01', 'blocked_hosts': ['assets.zerodhafundhouse.com'], 'schemes': schemes,
 'notes': 'Factsheet (' + ', '.join(sorted(fs_links)) + ') is hosted on assets.zerodhafundhouse.com which the proxy refuses (403), so it was NOT read. Names from scheme pages on www.zerodhacasefunds.com (schemeData.fundManager); the pages give no per-scheme start date (lastManagerChange is empty), so since=null; "designation" is the manager title on the site. ' + '; '.join(notes),
 'spot_check': {}}
json.dump(res, open(f'{kb}/managers/zerodha.json', 'w'), indent=1, ensure_ascii=False)
print(len(schemes), 'schemes', allm, notes)
