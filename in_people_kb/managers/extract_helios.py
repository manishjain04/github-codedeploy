#!/usr/bin/env python3 -I
"""Helios MF digital factsheet (HTML pages on www.heliosmf.in). Usage: extract_helios.py <dir with the scheme *.html> <out.json>
Pages: https://www.heliosmf.in/digital-factsheet/<YYYY>/<month>/<Scheme-Name>.html (linked from .../<month>/ nav)."""
import re, sys, json, glob, html, datetime, os
d, out = sys.argv[1], sys.argv[2]
schemes, notes = [], []
def txt(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<(script|style).*?</\1>', '', t, flags=re.S))))
def pd(s):
    return datetime.datetime.strptime(re.sub(r'(\d)(st|nd|rd|th)', r'\1', s.replace(',', '')), '%B %d %Y').strftime('%Y-%m-%d')
for f in sorted(glob.glob(os.path.join(d, '*-Fund.html'))):
    x = txt(open(f, errors='ignore').read())
    name = re.search(r'^(.*?)\s+— Factsheet', x).group(1).strip()
    i = x.find('Fund Manager '); j = x.find('Style Box', i)
    blk = x[i+len('Fund Manager'):j]
    inc = re.search(r'Inception (\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]+ \d{4})', x)
    inception = datetime.datetime.strptime(re.sub(r'(\d)(st|nd|rd|th)', r'\1', inc.group(1)), '%d %B %Y').strftime('%Y-%m-%d') if inc else None
    mg = []
    for m in re.finditer(r'(?:Mr|Mrs|Ms)\.\s+(.+?)\s*(?:\(for ([^)]+)\)\s*)?\(Since ([^/]+?)\s*/\s*Overall', blk):
        nm, role, since = m.group(1).strip(), m.group(2), m.group(3).strip()
        if since == 'Inception':
            s = inception; notes.append(f'{name}: {nm} "Since Inception" -> inception date {inception} from the same page')
        else: s = pd(since)
        mg.append({'name': nm, 'since': s, 'role': ('for ' + role) if role else None})
    if not mg: notes.append(f'{name}: no managers parsed: {blk[:100]}')
    schemes.append({'scheme': name, 'page': None, 'file': os.path.basename(f), 'managers': mg})
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers')
