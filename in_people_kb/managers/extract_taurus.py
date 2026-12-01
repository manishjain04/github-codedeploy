import sys, re, json, pymupdf
from datetime import datetime
pdf, out = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf)
# canonical scheme names from the Product Labelling pages
labels = []
for p in d:
    t = p.get_text()
    if 'PRODUCT LABELING' in t:
        for n in re.findall(r'\n\s*(Taurus [A-Za-z0-9 &]+?Fund)\s*\n', t):
            n = re.sub(r'\s+',' ',n).strip()
            if n not in labels: labels.append(n)
norm = lambda s: re.sub(r'[^a-z0-9]','',s.lower().replace('&','and'))
lab = {norm(n): n for n in labels}
pat = re.compile(r'^(?:Mr|Ms|Mrs|Dr)\.\s+(.+?)\s*\(w\.e\.f\.?\s*([A-Za-z]+ \d{1,2}, \d{4})\)', re.M)
res = {}
for i, p in enumerate(d):
    t = p.get_text()
    ms = pat.findall(t)
    if not ms or 'Total work experience' not in t: continue
    title = next((lab[norm(l)] for l in t.split('\n') if norm(l) in lab and len(l) < 60), None)
    if not title: continue
    mg = []
    for n, dt_ in ms:
        role = None
        if re.search(r'appointed as the Co-Fund Manager', t) and re.search(re.escape(n) + r' has been appointed as the Co-Fund Manager', t): role = 'Co-Fund Manager'
        mg.append({'name': n.strip(), 'since': datetime.strptime(dt_, '%B %d, %Y').strftime('%Y-%m-%d'), 'role': role})
    res[title] = {'scheme': title, 'page': i+1, 'managers': mg}
schemes = [res[n] for n in labels if n in res]
missing = [n for n in labels if n not in res]
j = json.load(open(out)) if len(sys.argv) > 3 else {}
j.update({'schemes': schemes}); json.dump(j, open(out,'w'), indent=1)
print(labels, 'missing', missing)
for s in schemes: print(s['page'], s['scheme'], [(m['name'], m['since'], m['role']) for m in s['managers']])
