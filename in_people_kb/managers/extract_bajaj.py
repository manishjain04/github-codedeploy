#!/usr/bin/env python3 -I
"""Bajaj Finserv MF: factsheet PDF sits on media.bajajamc.com (blocked), so read scheme pages on www.bajajamc.com.
Usage: extract_bajaj.py <cache_dir> <out.json>   (fetches scheme pages listed on /mutual-funds and /mutual-funds/etf)"""
import re, sys, json, time, html, os, subprocess
cache, out = sys.argv[1], sys.argv[2]
os.makedirs(cache, exist_ok=True)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
def get(path, name):
    f = os.path.join(cache, name)
    if not os.path.exists(f) or os.path.getsize(f) < 1000:
        time.sleep(2)
        subprocess.run(['curl', '-s', '-m', '40', '-A', UA, '-o', f, 'https://www.bajajamc.com' + path], check=True)
    return open(f, errors='ignore').read()
urls = set()
for p, n in [('/mutual-funds', 'mutual-funds.html'), ('/mutual-funds/etf', 'etf.html')]:
    urls |= set(re.findall(r'https://www\.bajajamc\.com(/mutual-funds/(?:equity|debt|hybrid|index)-funds/bajaj-finserv-[a-z0-9-]+|/mutual-funds/etf/bajaj-finserv-[a-z0-9-]+)', get(p, n)))
urls = sorted(urls)
schemes, notes = [], []
for u in urls:
    t = get(u, u.strip('/').split('/')[-1] + '.html')
    m = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
    name = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else None
    a = t.find('Fund Managers <')
    if a < 0: a = t.find('Fund Managers')
    blk = t[a:a+3500] if a >= 0 else ''
    mg = []
    for nm, role in re.findall(r'mfpdp-manager-name">\s*([^<]+?)\s*<.*?mfpdp-manager-(?:role|designation)[^>]*>\s*([^<]+?)\s*<', blk, re.S): mg.append((nm, role))
    if not mg:
        txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', blk))
        for nm, role in re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+)+) (Chief Investment Officer|Head [–-] [A-Za-z ]+?|Senior Fund Manager[^M]*?|Fund Manager[^M]*?) More details', txt): mg.append((nm, role))
    schemes.append({'scheme': name, 'url': 'https://www.bajajamc.com' + u, 'page': None,
                    'managers': [{'name': n, 'since': None, 'role': None, 'designation': r} for n, r in mg]})
    if not mg: notes.append(f'{name}: no manager block parsed')
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers'); print(notes)
