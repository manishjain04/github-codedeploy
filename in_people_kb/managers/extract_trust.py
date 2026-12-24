#!/usr/bin/env python3 -I
"""TRUST MF monthly factsheet PDF -> (scheme, manager, since). Usage: extract_trust.py <pdf> <out.json>
The PDF URL comes from POST https://www.trustmf.com/api/api/Trust/GetData (tagName GetDownloadableByType, replaceValue pdf-factsheets);
fetch it via www.trustmf.com (the bare trustmf.com host in fileurl is proxy-blocked)."""
import pymupdf, re, json, sys, datetime
pdf, out = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf)
def pdate(s):
    s = s.strip()
    if re.fullmatch(r'\d\d-\d\d-\d{4}', s): return datetime.datetime.strptime(s, '%d-%m-%Y').strftime('%Y-%m-%d')
    s = re.sub(r'(\d)(st|nd|rd|th)', r'\1', re.sub(r'\s+', ' ', s))
    s = re.sub(r'([A-Za-z]+)(\d{4})', r'\1 \2', s)
    for fmt in ('%d %B %Y', '%d %b %Y', '%B %d, %Y', '%B %d %Y'):
        try: return datetime.datetime.strptime(s, fmt).strftime('%Y-%m-%d')
        except ValueError: pass
    raise ValueError(s)
schemes, notes = [], []
for i, p in enumerate(d):
    t = p.get_text()
    if 'Name of Fund Managers' not in t: continue
    L = [l.strip() for l in t.split('\n') if l.strip()]
    nm = next((l for l in L if re.fullmatch(r'TRUSTMF [A-Z &-]+ FUND&?', l)), None)
    if not nm: notes.append(f'p{i+1}: no scheme title'); continue
    name = 'TRUSTMF ' + nm[len('TRUSTMF '):].rstrip('&').title()  # stray '&' after FUND on the Short Term page is a print artefact
    a = L.index('Name of Fund Managers')
    blk = ' '.join(L[a+1:a+1+25])
    blk = re.split(r'Lump sum Amount|Top 10 Holdings|Minimum Investment', blk)[0]
    inc = None
    j = ' '.join(L)
    m = re.search(r'Date of Inception.{0,20}?Allotment\s*:?\s*(\d{1,2}(?:st|nd|rd|th)?\s+[A-Z][a-z]+\s*\d{4})', j)
    if m: inc = pdate(m.group(1))
    else: notes.append(f'{name}: inception date not parsed')
    mg = []
    for m in re.finditer(r'((?:Mr|Ms|Mrs)\.?\s*)?([A-Z][A-Za-z.]+(?: [A-Z][A-Za-z.]+)+?)\s+Total Experience:\s*\d+\s*Years\s+Managing Since:\s*\(([^)]*)\)', blk):
        since = m.group(3).strip()
        if 'inception' in since.lower():
            s = inc; notes.append(f'{name}: {m.group(2)} "since inception" -> inception date {inc}')
        else: s = pdate(since)
        mg.append({'name': m.group(2).strip(), 'since': s, 'role': None})
    if not mg: notes.append(f'{name}: no managers parsed: {blk[:120]}')
    schemes.append({'scheme': name, 'page': i+1, 'managers': mg})
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers')
