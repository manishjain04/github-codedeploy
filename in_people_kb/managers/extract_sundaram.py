#!/usr/bin/env python3 -I
"""Extract (scheme, manager, since, role) from the Sundaram consolidated factsheet PDF.
Usage: python3 -I extract_sundaram.py <pdf> <out.json>   (writes raw schemes+notes; wrap with house metadata)"""
import pymupdf, re, json, sys, datetime
pdf, out = sys.argv[1], sys.argv[2]
ROM = {'I':1,'II':2,'III':3,'IV':4,'V':5,'VI':6}
d = pymupdf.open(pdf)
schemes, notes = [], []
def iso(s):
    s = s.replace('-', ' ')
    return datetime.datetime.strptime(re.sub(r'\s+', ' ', s), '%d %b %Y').strftime('%Y-%m-%d')
for i, p in enumerate(d):
    t = p.get_text()
    if 'Fund Manager Details' not in t: continue
    a = t.index('Fund Manager Details')
    b = t.index('Minimum Investment', a)
    blk = t[a+len('Fund Manager Details'):b]
    # scheme name: lines from the last 'Sundaram' line before 'Type Of Scheme'
    pre = t[:t.index('Type Of Scheme')].rstrip().split('\n')
    k = len(pre) - 1
    # renamed schemes wrap as "X Fund (Formerly" / "Sundaram Y Fund)": go up until the brackets balance
    while k >= 0 and not (pre[k].startswith('Sundaram') and ' '.join(pre[k:]).count('(') == ' '.join(pre[k:]).count(')')): k -= 1
    name = re.sub(r'\s+', ' ', ' '.join(pre[k:])).strip()
    m = re.search(r'Name of Fund Managers?:(.*?)Total Experience:(.*?)Managing Since:(.*)$', blk, re.S)
    if not m: notes.append(f'{name} p{i+1}: manager block not parsed'); schemes.append({'scheme':name,'page':i+1,'managers':[]}); continue
    names_txt = re.sub(r'\s+', ' ', m.group(1).replace('•', ' ')).strip()
    since_txt = re.sub(r'\s+', ' ', m.group(3)).strip()
    parts = re.split(r'(?:^|[\s;,])(VI|IV|V|III|II|I)\.\s*', names_txt)
    mg = {}
    for j in range(1, len(parts) - 1, 2):
        nm = parts[j+1].strip(' ;,')
        role = None
        r = re.search(r'\(([^)]*)\)', nm)
        if r: role = r.group(1); nm = nm.replace(r.group(0), '').strip()
        mg[ROM[parts[j]]] = {'name': nm, 'since': None, 'role': role}
    unassigned = []
    for g in re.finditer(r'\(([IVX, &]+)\)\s*(\d{1,2}[ -][A-Za-z]{3}[ -]\d{4})', since_txt):
        idx = [ROM[x] for x in re.findall(r'[IVX]+', g.group(1))]
        for n in idx:
            if n in mg: mg[n]['since'] = iso(g.group(2))
            else: unassigned.append((n, iso(g.group(2))))
    miss = [n for n in mg if mg[n]['since'] is None]
    if unassigned:
        if len(miss) == 1 and len(unassigned) == 1:
            mg[miss[0]]['since'] = unassigned[0][1]
            notes.append(f'{name} p{i+1}: document labels the date "({["","I","II","III","IV","V","VI"][unassigned[0][0]]})" which does not exist; assigned to the only manager without a date ({mg[miss[0]]["name"]}).')
        else: notes.append(f'{name} p{i+1}: unassigned dates {unassigned}')
    elif miss: notes.append(f'{name} p{i+1}: no date for {[mg[n]["name"] for n in miss]}')
    schemes.append({'scheme': name, 'page': i+1, 'managers': [mg[n] for n in sorted(mg)]})
json.dump({'schemes': schemes, 'notes': notes}, open(out, 'w'), indent=1)
print(len(schemes), 'schemes', len({m['name'] for s in schemes for m in s['managers']}), 'managers'); print(notes)
