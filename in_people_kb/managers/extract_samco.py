import sys, re, json, pymupdf
from datetime import datetime
pdf = sys.argv[1]; out = sys.argv[2]
meta = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
def dt(s):
    for f in ('%d-%b-%Y','%d-%b-%y','%B %d, %Y','%b %d, %Y'):
        try: return datetime.strptime(s.strip(), f).strftime('%Y-%m-%d')
        except: pass
    return None
d = pymupdf.open(pdf); schemes = {}; order = []
for i, p in enumerate(d):
    t = p.get_text(); L = [x.strip() for x in t.split('\n')]
    if 'Fund Manager Details' not in L: continue
    name = L[0]
    s = L.index('Fund Manager Details')
    e = next((j for j in range(s+1, len(L)) if L[j] in ('Load Structure',) or L[j].startswith('Lumpsum')), len(L))
    blk = L[s+1:e]; mgrs = []; cur = None
    for ln in blk:
        m = re.match(r'^((?:Mr|Ms|Mrs|Dr)\.?\s+[^,]+?)(?:,\s*(.*))?$', ln)
        if m:
            cur = {'name': re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s+','',m.group(1)).strip(), 'since': None, 'role': None, '_t': m.group(2)}
            mgrs.append(cur); continue
        m = re.match(r'Managing since\s*:\s*(.*)', ln)
        if m and cur:
            v = m.group(1)
            cur['since'] = dt(v)
            if cur['since'] is None: cur['_since_raw'] = v
            continue
    if name not in schemes:
        schemes[name] = {'scheme': name, 'page': i+1, 'managers': mgrs}; order.append(name)
res = {'house': meta.get('house'), 'amc': meta.get('amc'), 'source': meta.get('source'),
       'extracted_on': '2026-12-01', 'blocked_hosts': meta.get('blocked_hosts', []),
       'schemes': [schemes[n] for n in order], 'notes': meta.get('notes',''),
       'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []}}
for s in res['schemes']:
    for m in s['managers']:
        m.pop('_t', None)
json.dump(res, open(out, 'w'), indent=1)
for s in res['schemes']: print(s['page'], s['scheme'], [(m['name'], m['since'], m.get('_since_raw')) for m in s['managers']])
