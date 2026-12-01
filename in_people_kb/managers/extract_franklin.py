#!/usr/bin/env python3 -I
"""Franklin Templeton MF factsheet -> managers json. Usage: extract_franklin.py <factsheet.pdf> [out.json]
Scheme list + pages come from the Contents page; manager block = text after 'Name of Fund Managers;' on each scheme's first pages."""
import pymupdf, re, json, sys, datetime
pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else None
d = pymupdf.open(pdf)
MON = {m: i for i, m in enumerate(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'], 1)}

def pdate(s):
    s = s.replace('\n', ' ')
    m = re.search(r'([A-Za-z]{3})[a-z]*\.?\s*(\d{1,2})\s*,\s*(\d{4})', s)
    if not m: return None
    return f"{int(m.group(3)):04d}-{MON[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"

# ---- contents: scheme -> page
ct = re.sub(r'\s+', ' ', ' '.join(d[i].get_text() for i in range(1, 4) if 'Contents' in d[i].get_text()))
ct = re.sub(r'(?:\. ?){3,}', '|', ct)
items = []
for m in re.finditer(r'((?:Franklin|Templeton)[A-Za-z0-9 &.\-\(\)]*?)\s*(?:\([A-Z]{3,8}\))?[^|]*?\|\s*(\d+)', ct):
    pass
# simpler: split on page markers
parts = re.split(r'\|\s*(\d+)', ct)
for k in range(0, len(parts) - 1, 2):
    txt, pg = parts[k], int(parts[k + 1])
    mm = re.findall(r'((?:Franklin|Templeton)\s[^()]*?)\s*(?=\(?[A-Z]{3,8}\))', txt)
    # name = text before the ticker "(FIXXF)" ; take the last such candidate after any category label
    t2 = re.sub(r'\s+', ' ', txt)
    m = re.search(r'((?:Franklin|Templeton)[^()]*?(?:\([^)]*?\)[^()]*?)?)\s*\(([A-Z]{3,8})\)', t2)
    if m and 'Erstwhile' not in m.group(1):
        name = m.group(1).strip()
    else:
        mm = re.findall(r'((?:Franklin|Templeton)[^()]*?)\s*\(([A-Z]{3,8})\)', t2)
        name = mm[-1][0].strip() if mm else None
    if name: items.append((name, pg))
# the contents regex can pick up category prefix text; clean known prefixes
CLEAN = re.compile(r'^.*?((?:Franklin|Templeton) (?:India|U\.S\.|Asian|Build)[^|]*)$')
res = []
for name, pg in items:
    # keep only the final 'Franklin ...' / 'Templeton ...' occurrence
    pos = [m.start() for m in re.finditer(r'(?:Franklin|Templeton) ', name)]
    name = name[pos[-1]:] if pos else name
    res.append((name.strip(' ,'), pg))

def block(t):
    j = t.find('Name of Fund Managers')
    seg = t[j + len('Name of Fund Managers'):]
    seg = re.split(r'Lump sum Amount|Minimum Investment|SIP Amount', seg)[0]
    return seg

def parse(seg):
    seg = seg.lstrip(';: \n')
    notes = re.findall(r'\*([A-Za-z][^\n]*(?:\n[^\n•]*)?was the Fund Manager[^\n]*)', seg)
    section = None
    mgrs = []
    # split into pieces by bullet
    pieces = re.split(r'•', seg)
    pre = pieces[0]
    for pc in pieces[1:]:
        flat = re.sub(r'\s+', ' ', pc).strip()
        # section headers (FoF page)
        sm = re.search(r'FUND MANAGER\(S\) \(FOR ([^)]*\)?[^)]*)\)\s*$', flat)
        m = re.match(r'(.*?)\(\s*(?:(\d+)\s*(?:Years?|Yrs)\s*\|\s*Since\s*([^)]*)|w\.e\.f\.?\s*([^)]*))\)?(.*)$', flat)
        if not m:
            if re.fullmatch(r"[A-Z][A-Za-z.' -]+", flat) and 'FOR FRANKLIN US' in seg:
                mgrs.append({'name': flat, 'since': None, 'role': 'underlying Franklin US Opportunities Fund (no date given)'}); continue
            mgrs.append({'raw': flat}); continue
        head, _, since1, since2, tail = m.groups()
        since = pdate(since1 or since2 or '')
        head = head.strip()
        role = None
        star = head.endswith('*')
        head = head.rstrip('*').strip()
        rm = re.match(r'(.*?)\s*[–-]\s*(.*)$', head)
        if rm and not re.search(r'dedicated', head):
            head, role = rm.group(1).strip(), rm.group(2).strip()
        dm = re.match(r'(.*?)\s*\(dedicated for making\s*investments for Foreign Securities\)\s*$', head, re.S)
        if re.search(r'dedicated for making', head):
            head = re.split(r'\(dedicated', head)[0].strip()
            role = 'dedicated for making investments for Foreign Securities'
        name = re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s*', '', head).strip()
        if name == 'Sandeep Manam' and role and 'Foreign' in role: pass
        if role and role.lower().startswith('foreign sec'):
            role = 'Foreign Securities'
        mgrs.append({'name': name, 'since': since, 'role': role, '_tail': tail.strip(), '_flat': flat})
    return mgrs, notes

cmap = {pg: name for name, pg in res}
schemes = []
for q in range(1, len(d) + 1):
    t = d[q - 1].get_text()
    if 'Name of Fund Managers' not in t: continue
    lines = [l.strip() for l in t.split('\n')]
    title = lines[1] if len(lines) > 1 else ''
    name = title if re.match(r'(Franklin|Templeton) ', title) else cmap.get(q)
    seg = block(t)
    mg, notes = parse(seg)
    schemes.append({'scheme': name, 'page': q, 'managers': mg, 'footnotes': notes, '_seg': seg})
if out:
    json.dump(schemes, open(out, 'w'), indent=1)
else:
    for s in schemes:
        print(s['page'], s['scheme'])
        for m in s['managers']: print('    ', {k: v for k, v in m.items() if not k.startswith('_')})
