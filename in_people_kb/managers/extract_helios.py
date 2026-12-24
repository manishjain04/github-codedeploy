#!/usr/bin/env python3 -I
"""Helios MF digital factsheet (HTML pages on www.heliosmf.in). Usage: extract_helios.py <dir with the scheme *.html | factsheet.pdf> <out.json>
Pages: https://www.heliosmf.in/digital-factsheet/<YYYY>/<month>/<Scheme-Name>.html (linked from .../<month>/ nav)."""
import re, sys, json, glob, html, datetime, os
d, out = sys.argv[1], sys.argv[2]
schemes, notes = [], []
def txt(t): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<(script|style).*?</\1>', '', t, flags=re.S))))
def pd(s):
    return datetime.datetime.strptime(re.sub(r'(\d)(st|nd|rd|th)', r'\1', s.replace(',', '')), '%B %d %Y').strftime('%Y-%m-%d')
def from_pdf(pdf):
    """Monthly factsheet PDF from https://www.heliosmf.in/downloads (used when the month's digital-factsheet pages are not up).
    Scheme page: line 1 = scheme name; 'Date of Inception/ Allotment:' ; 'Name of Fund Managers:' rows
    '<Mr. Name> [(for ...)] / Total Experience: N years / Managing Since: <Inception | Month DD, YYYY>'."""
    import pymupdf
    doc = pymupdf.open(pdf)
    for i, pg in enumerate(doc):
        t = pg.get_text()
        j = t.find('Name of Fund Managers:')
        if j < 0 or 'Fund Manager Details' not in t: continue
        name = t.split('\n')[0].strip()
        k = t.find('Minimum Investment', j)
        blk = re.sub(r'\s+', ' ', t[j + len('Name of Fund Managers:'):k if k > 0 else j + 800])
        inc = re.search(r'Date of Inception/\s*Allotment:\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Z][a-z]+)\s+(\d{4})', t)
        inception = datetime.datetime.strptime(f'{inc.group(1)} {inc.group(2)[:3]} {inc.group(3)}', '%d %b %Y').strftime('%Y-%m-%d') if inc else None
        mg = []; pos = 0
        for m in re.finditer(r'(?:Mr|Mrs|Ms)\.\s+([^()]+?)\s*(?:\(for ([^)]+)\)\s*)?Total Experience:\s*\d+\s*years?\s*Managing Since:\s*(Inception|[A-Z][a-z]+ \d{1,2}, \d{4})', blk):
            nm, role, since = m.group(1).strip(), m.group(2), m.group(3)
            if since == 'Inception':
                sv = inception; notes.append(f'{name}: {nm} "Since Inception" -> inception date {inception} from the same page')
            else: sv = pd(since)
            mg.append({'name': nm, 'since': sv, 'role': ('for ' + role) if role else None}); pos = m.end()
        if not mg or blk[pos:].strip(): notes.append(f'{name} p{i+1}: unparsed manager text: {blk[pos:][:100]}')
        schemes.append({'scheme': name, 'page': i + 1, 'file': os.path.basename(pdf), 'managers': mg})
if d.lower().endswith('.pdf'):
    from_pdf(d)
    json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
    print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers'); sys.exit(0)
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
