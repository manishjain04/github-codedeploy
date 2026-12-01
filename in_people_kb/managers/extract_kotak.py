#!/usr/bin/env python3 -I
"""Kotak factsheet manager extractor. argv[1] = text file (connector text rendering, '[**Page N**]()' markers)
or PDF (needs pymupdf). Output: JSON to stdout (schemes list + index list + unparsed)."""
import re, sys, json, datetime
src = sys.argv[1]
if src.lower().endswith('.pdf'):
    import pymupdf
    doc = pymupdf.open(src)
    t = ''.join(f"\n[**Page {i+1}**]()\n" + p.get_text() for i, p in enumerate(doc))
else:
    t = open(src, encoding='utf-8').read()
parts = re.split(r'\[\*\*Page (\d+)\*\*\]\(\)', t)
pages = {int(parts[i]): parts[i+1] for i in range(1, len(parts), 2)}

# ---- index: "Kotak ... Fund \n\n Category \n\n page"
idx = pages.get(3, '') + pages.get(4, '')
lines = [l.strip() for l in idx.split('\n') if l.strip()]
index = []  # (name, page)
for i, l in enumerate(lines):
    if re.fullmatch(r'\d{1,3}', l) and i >= 2 and 5 <= int(l) <= 270:
        # walk back to the scheme name: nearest earlier line starting with Kotak
        j = i - 1
        while j >= 0 and not lines[j].startswith('Kotak'):
            j -= 1
        if j >= 0:
            name = re.sub(r'\s*\(Erstwhile.*', '', ' '.join(lines[j:i-1] if not lines[j+1:i-1] else [lines[j]]))
            index.append((name.strip(), int(l)))
index_names = {p: n for n, p in index}

def ndate(s):
    s = s.strip().replace("’", "'")
    for f in ('%d-%b-%y', '%d-%B-%y', '%d-%b-%Y', '%d %B %Y', '%d/%m/%Y', '%d/%m/%y'):
        try:
            return datetime.datetime.strptime(s, f).strftime('%Y-%m-%d')
        except ValueError:
            pass
    return None

def eff(s):
    m = re.search(r"effective date:\s*(\d+)(?:st|nd|rd|th)?\s+([A-Za-z]+)[’']\s*(\d\d)", s)
    if not m: return None
    return ndate(f"{m.group(1)} {m.group(2)} 20{m.group(3)}") or ndate(f"{m.group(1)}-{m.group(2)[:3]}-{m.group(3)}")

schemes, unparsed = [], []
for p in sorted(pages):
    b = pages[p]
    if 'Name of Fund Manager' not in b:
        continue
    i = b.find('Name of Fund Manager'); j = b.find('Fund Manager And Experience', i)
    blk = b[i:j if j > 0 else i+1500]
    head = re.search(r'\*\*(KOTAK [A-Z0-9 &\-\.:/]+)\*\*', b)
    name = index_names.get(p)
    if not name:
        unparsed.append((p, 'no index name')); continue
    # tokens: bold lines
    toks = [x.strip() for x in blk.split('\n') if x.strip()]
    mgrs, cur = [], None
    for tok in toks:
        m = re.search(r'\*\*((?:Mr|Ms|Mrs|Dr)\.?\s+[^*]+?)\*\*(.*)', tok)
        if m:
            cur = {'name': re.sub(r'\s+', ' ', m.group(1)).strip(), 'since': None, 'role': None}
            e = eff(m.group(2))
            if e: cur['since'] = e; cur['note'] = "effective date printed as %s (after the 31 Oct 2026 data date)" % e
            mgrs.append(cur); continue
        if cur is not None:
            e = eff(tok)
            if e: cur['since'] = e; cur['note'] = "effective date printed as %s (after the 31 Oct 2026 data date)" % e
            m = re.search(r'Managing Since:\*\*\s*(.+)', tok)
            if m: cur['since'] = ndate(m.group(1))
    if not mgrs:
        unparsed.append((p, name)); continue
    schemes.append({'scheme': name, 'page': p, 'managers': mgrs})
print(json.dumps({'schemes': schemes, 'index': index, 'unparsed': unparsed, 'last_page_in_text': max(pages)}, indent=1))
