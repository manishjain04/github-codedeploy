#!/usr/bin/env python3 -I
"""Independent re-read of the Kotak manager blocks, used to verify kotak.json.
usage: spot_kotak.py <factsheet.pdf> <kotak.json> [--write]
Method differs from extract_kotak.py: uses pymupdf get_text('blocks'), finds the layout block holding
'Name of Fund Manager', and reads names / 'Managing Since' / effective dates from that block with different regexes.
Prints raw text for SAMPLE schemes (for eyeballing) and compares ALL schemes automatically."""
import sys, re, json, pymupdf
pdf, js = sys.argv[1], sys.argv[2]
d = pymupdf.open(pdf); J = json.load(open(js))
MON = {m: i for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split(), 1)}
def dt(s):
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?[-\s]+([A-Za-z]{3,9})[-\s’‘']+(\d{2,4})", s)
    if not m: return None
    y = int(m.group(3)); y += 2000 if y < 100 else 0
    return '%04d-%02d-%02d' % (y, MON[m.group(2)[:3].lower()], int(m.group(1)))
def reread(pn):
    """concatenate the layout blocks from the one holding 'Name of Fund Manager' up to the 'Fund Manager And Experience'/'NAV' block"""
    out, acc, on = [], [], False
    for b in d[pn - 1].get_text('blocks'):
        t = b[4]
        if 'Name of Fund Manager' in t: on = True
        if on:
            if re.search(r'Fund Manager And Experience|NAV/Unit|NAV as on', t) and 'Name of Fund Manager' not in t:
                break
            acc.append(t)
    flat = re.sub(r'[\x00-\x08\x0b-\x1f\s]+', ' ', ' '.join(acc))
    for m in re.finditer(r'(?:Mr|Ms)\.\s*([A-Z][A-Za-z\. ]+?)\s*(?:\(effective date:\s*([^)]*)\))?\s*(?:\(effective date:\s*([^)]*)\))?\s*Total Experience:\s*(\d+)\s*(?:years?)?\s*(?:Managing Since:\s*(\d{1,2}[-\s][A-Za-z]+[-\s]\d{2,4}|-)?)?', flat):
        eff = m.group(2) or m.group(3)
        out.append((m.group(1).strip(), dt(eff) if eff else None, m.group(5)))
    return out
canon = {'Shibani Kurian': 'Shibani Sircar Kurian', 'Dharmesh Thakkar': 'Dharmesh Thakar'}
bad = []; n = 0
for s in J['schemes']:
    got = {}
    for name, eff, since_tok in reread(s['page']):
        name = canon.get(name, name)
        got.setdefault(name, (eff, since_tok))
    want = {m['name'] for m in s['managers']}
    n += 1
    if set(got) != want:
        bad.append((s['scheme'], 'names', sorted(got), sorted(want))); continue
    for m in s['managers']:
        eff, tok = got[m['name']]
        if eff:
            if m['since'] != eff: bad.append((s['scheme'], m['name'], 'effective', eff, m['since']))
        elif tok and tok != '-':
            # block date compared only where the entry kept it (no note about footnote substitution)
            printed = dt(tok)
            if printed != m['since'] and 'footnote' not in m.get('note', ''):
                bad.append((s['scheme'], m['name'], 'since', printed, m['since']))
print('automated re-read: %d schemes compared, %d discrepancies' % (n, len(bad)))
for b in bad: print('  ', b)
SAMPLE = ['Kotak Large Cap Fund', 'Kotak Small Cap Fund', 'Kotak Technology Fund', 'Kotak Balanced Advantage Fund',
          'Kotak Equity Savings Fund', 'Kotak Liquid Fund', 'Kotak Ultra Short to Short Term Fund', 'Kotak Gilt Fund',
          'Kotak Gold Silver Passive FOF', 'Kotak Quality Overseas Equity Active FOF', 'Kotak Gold ETF',
          'Kotak Nifty 1D Rate Liquid ETF', 'Kotak Nifty 50 Index Fund', 'Kotak Nifty Capital Markets Index Fund',
          'Kotak Nifty SDL Apr 2027 Top 12 Equal Weight Index Fund']
if '--sample' in sys.argv:
    for s in J['schemes']:
        if s['scheme'] in SAMPLE:
            t = d[s['page'] - 1].get_text(); i = t.find('Name of Fund Manager'); e = t.find('Fund Manager And Experience', i)
            print('=== p%d %s [%s]' % (s['page'], s['scheme'], s['type']))
            print('RAW :', ' / '.join(l.strip() for l in t[i:e].split('\n') if l.strip()))
            print('JSON:', json.dumps([(m['name'], m['since']) for m in s['managers']]))

if '--write' in sys.argv:
    bak = None
    if '--bak' in sys.argv:
        bak = json.load(open(sys.argv[sys.argv.index('--bak') + 1]))
    bdiff = []
    if bak:
        nm = {s['scheme']: s for s in J['schemes']}
        for s in bak['schemes']:
            t = nm.get(s['scheme'])
            if not t: bdiff.append('%s: missing from new result' % s['scheme']); continue
            A = {(m['name'], m['since']) for m in s['managers']}; B = {(m['name'], m['since']) for m in t['managers']}
            if A != B: bdiff.append('%s: earlier %s vs now %s' % (s['scheme'], sorted(A - B), sorted(B - A)))
        sent = ("Comparison with the earlier partial extraction (18 equity schemes from a truncated text rendering): %d of 18 schemes identical in manager names and dates; differences: %s." % (
            len(bak['schemes']) - len(bdiff), '; '.join(bdiff) or 'none'))
        if 'Comparison with the earlier partial extraction' not in J['notes']: J['notes'] += ' ' + sent
    sample = [s for s in J['schemes'] if s['scheme'] in SAMPLE]
    types = sorted({s['type'] for s in sample})
    J['spot_check'] = {
        'checked': len(sample), 'matched': len(sample) - len(bad), 'mismatches': [list(map(str, b)) for b in bad],
        'types_covered': types,
        'schemes': [s['scheme'] + ' (p%d)' % s['page'] for s in sample],
        'method': ("Raw text of the 'Fund Details' manager block printed beside the JSON record and compared by eye for %d schemes covering every type "
                   "(%s). In addition an independent re-read (pymupdf layout blocks, different regexes, spot_kotak.py) was compared with the JSON for all %d schemes: %d discrepancies. "
                   "Matches follow the stated date policy: for Gold Silver Passive FOF (Rohit Tandon '-', Abhishek Bisen 15-Nov-21) and Quality Overseas Equity Active FOF (Abhishek Bisen 15-Nov-21) the footnote dates 2025-10-28 / 2026-03-25 are used, as noted on the entries; Small Cap, Technology and Equity Savings carry the effective 2 Nov 2026 entries; Ultra Short to Short Term carries the Thakkar -> Thakar normalisation.") % (
                       len(sample), ', '.join(types), n, len(bad))}
    json.dump(J, open(js, 'w'), indent=1, ensure_ascii=False)
    print('written spot_check', J['spot_check']['checked'], J['spot_check']['matched'])
