#!/usr/bin/env python3 -I
"""WhiteOak Capital factsheet -> managers/whiteoak.json.  Usage: python3 -I extract_whiteoak_factsheet.py <pdf>
Per-scheme page: 'Fund Manager Details' then bullets  '· Mr./Ms. <Name> (<role>) Experience N Years, Managing this Scheme from <date | its inception>'
(FoF/arbitrage/equity-savings pages use '• Mr. <Name> (<role>) Managing this Scheme from ... Total Work Experience-Over N Years').
'from its inception' is resolved to the scheme's printed Date of Inception/Allotment (since_basis='inception').
Pages 84-90 (performance tables) repeat the manager list per scheme in footnotes; used only as a cross-check."""
import sys, re, json, os, datetime
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'whiteoak.json')
BAK = os.path.join(HERE, '_website_whiteoak.json.bak')
MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']
MON = {m.lower(): i for i, m in enumerate(MONTHS, 1)}
MONRE = '|'.join(MONTHS)
D1 = re.compile(r'(\d{1,2})\s*(?:st|nd|rd|th)?\s+(%s)\s+(\d{4})' % MONRE, re.I)      # 11th august 2022
D2 = re.compile(r'(%s)\s+(\d{1,2})\s*,\s*(\d{4})' % MONRE, re.I)                      # January 6, 2025
END_RE = re.compile(r'\b(ceased|till|until|upto|up to|w\.e\.f|resigned|relieved)\b', re.I)

def norm(t): return re.sub(r'\s+', ' ', t).strip()

def parse_date(s):
    m = D2.search(s)
    if m: return datetime.date(int(m.group(3)), MON[m.group(1).lower()], int(m.group(2))).isoformat(), m.group(0)
    m = D1.search(s)
    if m: return datetime.date(int(m.group(3)), MON[m.group(2).lower()], int(m.group(1))).isoformat(), m.group(0)
    return None, None

def parse_index(doc):
    items, prev = [], None
    for t in (x.strip() for x in doc[1].get_text().split('\n')):
        if re.fullmatch(r'\d{1,3}', t) and prev and prev.startswith('WhiteOak Capital'):
            items.append((prev, int(t)))
        if t: prev = t
    return items

def inception(text):
    j = text.find('Allotment')
    w = norm(text[j:j + 120]) if j >= 0 else ''
    m = re.search(r'(\d(?: ?\d)?)\s+(%s)\s+(\d{4})' % MONRE, w)
    if not m: return None
    return datetime.date(int(m.group(3)), MON[m.group(2).lower()], int(m.group(1).replace(' ', ''))).isoformat()

BUL = re.compile(r'(?:Mr|Ms|Mrs|Dr)\.?\s+(?P<name>.+?)\s*(?:\((?P<role>[^)]*)\))?\s*(?:Experience\s*(?:over\s*)?\d+\s*Years,?\s*|Total Work Experience-Over \d+ Years\s*)?Managing this Scheme from\s+(?P<since>its inception|.+)$', re.S)

def managers_on(text, inc):
    i = text.find('Fund Manager Details')
    if i < 0: return [], ['no Fund Manager Details'], ''
    seg = norm(text[i + len('Fund Manager Details'):i + 1400])
    parts = re.split(r'\s*[·•]\s*', seg)[1:]
    res, warn, rawseg = [], [], []
    for k, p in enumerate(parts):
        # cut the bullet after its 'Managing this Scheme from <date|its inception>' (plus trailing 'Total Work Experience-Over N Years' is consumed earlier or ignored)
        mm = re.search(r'Managing this Scheme from\s+(its inception|(?:\d{1,2}\s*(?:st|nd|rd|th)?\s+(?:%s)\s+\d{4})|(?:(?:%s)\s+\d{1,2}\s*,\s*\d{4}))' % (MONRE, MONRE), p, re.I)
        if not mm:
            if re.match(r'(Mr|Ms|Mrs|Dr)\b', p): warn.append('bullet without parsable Managing-from: %r' % p[:80])
            continue
        head = p[:mm.start()]
        raw = p[:mm.end()]
        if END_RE.search(p[:mm.end() + 40]): warn.append('possible end-date wording in %r' % raw[:100])
        h = re.match(r'(?:Mr|Ms|Mrs|Dr)\.?\s+(?P<name>.+?)\s*(?:\((?P<role>[^)]*)\))?\s*(?:Experience.*|Total Work.*)?$', head)
        if not h: warn.append('cannot parse head %r' % head[:80]); continue
        # Experience may come between role and Managing (v1) or after Managing (v2); name stops before '(' or 'Experience'
        name = re.split(r'\s*(?:\(|Experience|Total Work)', h.group('name'))[0].strip()
        role = norm(h.group('role')) if h.group('role') else None
        s = mm.group(1)
        if s.lower() == 'its inception':
            since, basis = inc, 'inception'
            if not inc: warn.append('no inception date for %s' % name)
        else:
            since, _ = parse_date(s); basis = 'printed'
        res.append({'name': name, 'since': since, 'role': role, 'since_basis': basis, '_raw': raw})
    return res, warn, seg

def same(a, b):
    a, b = a.lower().split(), b.lower().split()
    return a == b or (a[0] == b[0] and a[-1][0] == b[-1][0] and a[-1][-3:] == b[-1][-3:])  # tolerates Agarwal/Agrawal spelling

def main(pdf):
    doc = pymupdf.open(pdf)
    texts = [p.get_text() for p in doc]
    idx = parse_index(doc)
    m = re.search(r'Data as on (\d{1,2}) ([A-Za-z]+) (\d{4})', '\n'.join(texts))
    as_on = datetime.date(int(m.group(3)), MON[m.group(2).lower()], int(m.group(1))).isoformat()
    old = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if old.get('source', {}).get('kind') != 'website':
        old = json.load(open(BAK)) if os.path.exists(BAK) else {}
    if not old: raise SystemExit('no website baseline file found')
    oldmap = {s['scheme'].lower(): s for s in old['schemes']}
    schemes, warns = [], {}
    for name, pg in idx:
        t = texts[pg - 1]
        w = []
        if name.lower() not in norm(t).lower(): w.append('scheme name not on page %d' % pg)
        inc = inception(t)
        mg, mw, seg = managers_on(t, inc)
        w += mw
        if not mg: w.append('no managers parsed')
        if len(re.findall('Managing this Scheme from', seg)) != len(mg): w.append('Managing-from count %d != managers %d' % (len(re.findall('Managing this Scheme from', seg)), len(mg)))
        if w: warns[name] = w
        schemes.append({'scheme': name, 'page': pg, 'inception': inc, 'managers': mg})
    # ---- cross-check with performance-table footnotes (pages 84-90)
    perf = '\n'.join(texts[83:90])
    hdr = [(m.start(), m.group(1)) for m in re.finditer(r'WhiteOak Capital ([A-Za-z&\- ]+?) - Managed by', perf)]
    conflicts, xchecked = [], 0
    for k, (pos, nm) in enumerate(hdr):
        blk = perf[pos:hdr[k + 1][0] if k + 1 < len(hdr) else len(perf)]
        sch = next((s for s in schemes if s['scheme'].lower() == ('WhiteOak Capital ' + nm).strip().lower()), None)
        if not sch: conflicts.append('perf header %r matches no scheme' % nm); continue
        sentence = norm(blk[:blk.find('(Data as on')]) if '(Data as on' in blk else norm(blk[:400])
        pn = {re.sub(r'[^A-Za-z ]', '', x).strip() for x in re.findall(r'(?:Mr|Ms)\.\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)', sentence)}
        dn = {m['name'] for m in sch['managers']}
        if not (pn and all(any(same(a, b) for b in dn) for a in pn) and all(any(same(a, b) for a in pn) for b in dn)):
            conflicts.append('%s: performance-page managers %s vs scheme-page %s' % (sch['scheme'], sorted(pn), sorted(dn)))
        b2 = re.sub(r'(?:Data )?as on\s+(?:[A-Za-z]+\s+\d{1,2}\s*,\s*\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4})', ' ', blk)
        b2 = re.sub(r'Inception/Allotment date:\s*\d{1,2}\s*(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}', ' ', b2)
        pd = {parse_date(x.group(0))[0] for x in list(D1.finditer(b2)) + list(D2.finditer(b2))}
        printed = {m['since'] for m in sch['managers'] if m['since_basis'] == 'printed'}
        if printed != pd:
            conflicts.append('%s (inception %s): dates only on scheme page %s; dates only in performance footnote %s' % (sch['scheme'].replace('WhiteOak Capital ', ''), sch['inception'], sorted(printed - pd) or 'none', sorted(pd - printed) or 'none'))
        xchecked += 1
    # ---- independent spot check on every scheme: parsed values must be present verbatim in the raw page text
    mism = []
    for s in schemes:
        rawn = norm(texts[s['page'] - 1])
        bad = []
        if not s['managers']: bad.append('empty')
        for m in s['managers']:
            if m['name'] not in rawn: bad.append('name %s not in page text' % m['name'])
            if m['_raw'] not in rawn: bad.append('bullet text not in page text: %s' % m['_raw'][:60])
            if m['since'] is None: bad.append('no since for %s' % m['name'])
            if m['since_basis'] == 'printed' and parse_date(m['_raw'])[0] != m['since']: bad.append('date mismatch %s' % m['name'])
        nraw = len(re.findall(r'Managing this Scheme from', rawn.split('Fund Manager Details')[1][:1400])) if 'Fund Manager Details' in rawn else 0
        if nraw != len(s['managers']): bad.append('raw has %d Managing-from, parsed %d' % (nraw, len(s['managers'])))
        if bad: mism.append({'scheme': s['scheme'], 'problems': bad})
    nchecked = len(schemes)
    early = []
    for s_ in schemes:
        for m in s_['managers']:
            if m['since_basis'] == 'printed' and s_['inception'] and m['since'] < s_['inception']:
                m['since_note'] = 'printed date precedes the scheme inception date (%s)' % s_['inception']
                early.append('%s/%s %s' % (s_['scheme'].replace('WhiteOak Capital ', ''), m['name'], m['since']))
    matched = nchecked - len(mism)
    for s in schemes:
        for m in s['managers']: m.pop('_raw')
    # ---- diff vs website file
    newn = {s['scheme'].lower() for s in schemes}
    only_web = [oldmap[k]['scheme'] for k in oldmap if k not in newn]
    only_fs = [s['scheme'] for s in schemes if s['scheme'].lower() not in oldmap]
    case_diff = [(oldmap[s['scheme'].lower()]['scheme'], s['scheme']) for s in schemes if s['scheme'].lower() in oldmap and oldmap[s['scheme'].lower()]['scheme'] != s['scheme']]
    carried = 0
    mdiff = []
    for s in schemes:
        o = oldmap.get(s['scheme'].lower())
        if not o: continue
        if o.get('amfi_name'): s['amfi_name'] = o['amfi_name']; carried += 1
        on = [m['name'] for m in o['managers']]; fn = [m['name'] for m in s['managers']]
        for n in fn:
            if not any(same(n, x) for x in on): mdiff.append('%s: %s only in factsheet' % (s['scheme'], n))
        for x in on:
            if not any(same(x, n) for n in fn): mdiff.append('%s: %s only in website' % (s['scheme'], x))
    names = sorted({m['name'] for s in schemes for m in s['managers']})
    nsince = sum(1 for s in schemes for m in s['managers'] if m['since'])
    ninc = sum(1 for s in schemes for m in s['managers'] if m['since_basis'] == 'inception')
    notes = (
        "Source: owner-supplied factsheet PDF (103 pages), cover 'OCTOBER 2026', every scheme page 'Data as on 31 October 2026' -> month 2026-10, as_on 2026-10-31. "
        "Scheme list = contents page (%d schemes, all parsed); each scheme's own page 'Fund Manager Details' block is the authority. Bullet format: 'Mr./Ms. <name> (<role>) ... Managing this Scheme from <date or its inception>'. "
        "role = the printed parenthetical verbatim (e.g. 'Equity', 'Debt', 'Assistant Fund Manager- Equity', 'For Arbitrage Transactions', 'Fund Manager'); null where none is printed (Liquid, Ultra Short Term, the FoF). The website file's 'Lead fund manager' labels are NOT in the factsheet and were dropped. "
        "since: %d manager entries print an explicit date; %d print 'Managing this Scheme from its inception' and carry the scheme's printed Date of Inception/Allotment instead (marked since_basis='inception'; the scheme-level 'inception' field repeats that date). since_basis='printed' means the date is written next to the manager. "
        "No manager is printed with an end date or 'ceased' wording, so no one was excluded. "
        "Spelling: the factsheet prints 'Trupti Agarwal' (the website file had 'Trupti Agrawal'); names are kept as printed. Page 71 (Equity Savings) prints 'Mr. Trupti Agarwal' (title typo for Ms.). "
        "The scheme name is printed 'WhiteOak Capital Diversified Equity Small Cap Active FOF' (website file: 'Active FoF'); other scheme names are identical to the website file apart from that. "
        "Schemes only in the website file: %s. Schemes only in the factsheet: %s. Manager-set differences vs website file: %s. "
        "Cross-check with the Fund Performance pages (84-90), which repeat each scheme's managers and 'Managing this Scheme from' dates in footnotes for the %d schemes with 6+ months of performance (Aggressive Hybrid, Dividend Yield and the Diversified Equity Small Cap Active FOF have no performance table): conflicts = %s. Per-scheme pages were used as authoritative in all cases. "
        "IMPORTANT QUIRK: on %d manager entries the date printed on the scheme page is EARLIER than that scheme's own inception/allotment date (so it cannot literally be a start on that scheme; the same three dates recur across schemes: 11 Aug 2022 Trupti Agarwal, 01 Apr 2024 Dheeresh Pathak, 6 Jan 2025 Ashish Agrawal). Those entries are kept as printed (per-scheme page is authoritative) and carry a 'since_note'; consumers should treat them as low-confidence start dates: %s. In the performance footnotes the same managers are described as managing 'since inception' or with the scheme's own inception date, which is how the conflicts above arise. "
        "amfi_name: the website file carried none (%d carried over). "
        "Spot check: all %d schemes re-verified against the raw page text (every parsed name and the verbatim bullet text must occur in the page text, a printed date must re-parse to the stored since, the count of 'Managing this Scheme from' strings in the raw block must equal the parsed manager count, and an empty scheme fails); the raw text of Flexi Cap, Aggressive Hybrid, Multi Asset Allocation, Balanced Advantage, Arbitrage, Equity Savings, Liquid and the Diversified Equity Small Cap Active FOF pages was also read by hand against the parsed output."
        % (len(idx), nsince - ninc, ninc, only_web or 'none', only_fs or 'none', '; '.join(mdiff) or 'none', xchecked, '; '.join(conflicts) or 'none', len(early), '; '.join(early) or 'none', carried, nchecked))
    data = {'house': old['house'], 'amc': old['amc'],
            'source': {'kind': 'factsheet', 'url': 'https://mf.whiteoakamc.com/', 'month': as_on[:7], 'as_on': as_on,
                       'file': 'supplied by the owner: whiteoak_oct2026.pdf'},
            'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes, 'notes': notes,
            'spot_check': {'checked': nchecked, 'matched': matched, 'mismatches': mism}}
    ok = (len(idx) > 0 and len(schemes) == len(idx) and not warns and nchecked >= 8 and matched == nchecked)
    if ok:
        json.dump(data, open(OUT, 'w'), indent=1, ensure_ascii=False)
        json.load(open(OUT))
    print('schemes', len(schemes), 'index', len(idx), 'managers', len(names), 'entries', sum(len(s['managers']) for s in schemes), 'with since', nsince, '(inception-derived %d)' % ninc,
          'as_on', as_on, 'spot', nchecked, matched, 'xchecked', xchecked, 'WROTE' if ok else 'NOT WRITTEN')
    print('warns', warns); print('mism', mism); print('conflicts', conflicts); print('mdiff', mdiff); print('only_web', only_web, 'only_fs', only_fs, 'case', case_diff); print(names)
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
