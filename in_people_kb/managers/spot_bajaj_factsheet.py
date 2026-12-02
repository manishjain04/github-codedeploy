#!/usr/bin/env python3 -I
"""Spot-check bajaj.json against raw PDF text. Usage: spot_bajaj_factsheet.py <pdf> <json>. Fails on empty input."""
import sys, json, re, pymupdf
doc = pymupdf.open(sys.argv[1]); d = json.load(open(sys.argv[2]))
ws = lambda s: re.sub(r'\s+', ' ', s)
S = d['schemes']; assert len(S) >= 20, 'too few schemes'
mism = []; checked = 0
perf = ws(' '.join(doc[i].get_text() for i in range(92, 102)))
for s in S:
    t = ws(doc[s['page']-1].get_text()); assert s['scheme'] in t
    assert s['managers'], s['scheme']
    ok = True
    blk = t[t.index('Name of Fund Managers'): t.index('Lumpsum')]
    for m in s['managers']:
        first = m['name'].split()[0]; last = m['name'].split()[-1]
        if m['name'] not in blk: ok = False; mism.append(f"{s['scheme']}: {m['name']} not in page block")
        if m['since']:
            y, mo, da = m['since'].split('-'); mon = ['January','February','March','April','May','June','July','August','September','October','November','December'][int(mo)-1]
            if f'{mon} {da}, {y}' not in blk.replace(', ', ', '): ok = False; mism.append(f"{s['scheme']}: date {m['since']} for {m['name']} not in block")
        else: ok = False; mism.append(f"{s['scheme']}: no since for {m['name']}")
        if m['name'] not in perf: ok = False; mism.append(f"{s['scheme']}: {m['name']} not in performance-page managers text")
    # no extra printed manager
    n_printed = len(re.findall(r'(?:Mr|Ms|Mrs)\.', blk)); 
    if n_printed != len(s['managers']): ok = False; mism.append(f"{s['scheme']}: printed {n_printed} managers, extracted {len(s['managers'])}")
    checked += 1
print('checked', checked, 'mismatches', len(mism)); print('\n'.join(mism))
sys.exit(1 if mism else 0)
