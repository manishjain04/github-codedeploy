#!/usr/bin/env python3
"""NJ Mutual Fund monthly factsheet -> managers json.
Factsheet list: https://www.njmutualfund.com/njmutualfundws/api/documents/20 (category 'Factsheet'; first item = latest).
Usage: extract_nj.py KBDIR [pdf_path]   (downloads latest if pdf not given)"""
import sys, re, json, os, subprocess, time
import pymupdf
kb = sys.argv[1]; d = f'{kb}/factsheets/nj'
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
lst = json.loads(subprocess.run(['curl','-s','-m','30','-A',UA,'https://www.njmutualfund.com/njmutualfundws/api/documents/20'],capture_output=True,text=True).stdout)['Factsheet'][0]
pdf = sys.argv[2] if len(sys.argv) > 2 else f"{d}/{lst['filePath']}"
if not os.path.exists(pdf): time.sleep(2); subprocess.run(['curl','-s','-m','90','-A',UA,'-o',pdf,lst['downloadUrl']])
doc = pymupdf.open(pdf)
MON = {m: i+1 for i, m in enumerate('January February March April May June July August September October November December'.split())}
DATE = r'((?:%s)[a-z]*\.?\s+\d{1,2},?\s+\d{4})' % '|'.join(m[:3] for m in MON)
def iso(s):
    m = re.match(r'([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})', s.strip()); mon = [v for k, v in MON.items() if k.lower().startswith(m.group(1).lower()[:3])][0]
    return f'{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}'
text0 = doc[0].get_text(); mm = re.search(r'FACTSHEET\s*\n\s*([A-Za-z]+)\s+(\d{4})', text0)
month = f'{mm.group(2)}-{MON[mm.group(1)]:02d}' if mm else None
schemes = []; notes = []; allm = set()
for i, p in enumerate(doc):
    t = p.get_text()
    if 'Name of the Fund Managers' not in t: continue
    h = re.search(r'\n(NJ [A-Z][A-Z \-&]+)\n', t); name = re.sub(r'\s+', ' ', h.group(1)).title().replace('Elss', 'ELSS').replace('Nj', 'NJ') if h else None
    ia = re.search(r'Date of Inception/Allotment:\s*\n([A-Za-z]+\s+\d+,\s+\d{4})', t); inc = iso(ia.group(1)) if ia else None
    blk = t[t.find('Name of the Fund Managers'):]
    names = re.findall(r'^[^\w\n]*((?:Mr|Ms|Mrs)\.\s+[A-Za-z ]+?)\s*$', blk[:blk.find('Total Work')], re.M)
    ms = re.sub(r'\s+', ' ', blk[blk.find('Managing Since:'):])
    ms = ms[:ms.find('*Please') if '*Please' in ms else (ms.find('QUANTITATIVE') if 'QUANTITATIVE' in ms else (ms.find('1. Portfolio') if '1. Portfolio' in ms else len(ms)))]
    out = {}; last = 0
    for m in re.finditer(r'since inception|(?:since|from)\s+(?:since\s+)?' + DATE, ms):
        seg = ms[last:m.start()]; last = m.end()
        val = inc if m.group(0) == 'since inception' else iso(m.group(1))
        for n in names:
            if n in seg and n not in out: out[n] = val
    mg = []
    for n in names:
        if n in out: mg.append({'name': re.sub(r'^M[rs]+\.\s+', '', n), 'since': out[n], 'role': None}); allm.add(mg[-1]['name'])
        else: notes.append(f'{name}: no start parsed for {n}: {ms[:200]}')
    schemes.append({'scheme': name, 'page': i + 1, 'managers': mg, 'inception': inc})
res = {'house': 'nj', 'amc': 'NJ Mutual Fund', 'source': {'kind': 'factsheet', 'url': lst['downloadUrl'], 'month': month, 'as_on': '2026-10-30', 'file': pdf},
 'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes,
 'notes': 'Factsheet title: ' + lst['title'] + ' (uploaded ' + lst['uploadDate'] + '). "since inception" resolved to the scheme Date of Inception/Allotment printed on the same page. ' + '; '.join(notes), 'spot_check': {}}
json.dump(res, open(f'{kb}/managers/nj.json', 'w'), indent=1, ensure_ascii=False)
for s in schemes: print(s['scheme'], s['page'], [(m['name'], m['since']) for m in s['managers']])
print(len(schemes), 'schemes', len(allm), 'managers', notes)
