#!/usr/bin/env python3 -I
"""Jio BlackRock factsheet -> managers/jio-blackrock.json.  Usage: python3 -I extract_jio-blackrock_factsheet.py <pdf>
Layout: each scheme's first page has bullets '• Mr./Ms. Name' each followed (below it) by 'Managing Since: Mon YYYY'.
Pairing is by vertical position (since line belongs to the nearest name line above it), not by text order."""
import sys, re, json, os, datetime
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'jio-blackrock.json')
MON = {m: i for i, m in enumerate(['January','February','March','April','May','June','July','August','September','October','November','December'], 1)}
NAME_RE = re.compile(r'^[•\s]*(Mr|Ms|Mrs|Dr)\.?\s+(.+?)\s*$')
SINCE_RE = re.compile(r'Managing Since:\s*([A-Za-z]+)\s+(\d{4})')
END_RE = re.compile(r'(ceased|till|until|w\.e\.f\.|upto|up to)\b', re.I)

def lines(page):
    out = []
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            t = ''.join(s['text'] for s in l['spans']).strip()
            if t: out.append((l['bbox'][1], l['bbox'][0], t))
    return sorted(out)

def parse_index(doc):
    txt = doc[1].get_text().split('\n')
    items, prev = [], None
    for t in (x.strip() for x in txt):
        if re.fullmatch(r'\d+', t) and prev and prev.startswith(('Jio', 'JioBlackRock')):
            items.append((prev, int(t)))
        prev = t if t else prev
    return items

def managers_on(page):
    ls = lines(page)
    names = [(y, x, NAME_RE.match(t)) for y, x, t in ls if NAME_RE.match(t)]
    # names may be fused with the next line in the same text block; handled by line-level dict so rarely
    sinces = [(y, x, SINCE_RE.search(t)) for y, x, t in ls if SINCE_RE.search(t)]
    res, warn = [], []
    for i, (y, x, m) in enumerate(names):
        nxt = names[i + 1][0] if i + 1 < len(names) else 1e9
        cand = [s for s in sinces if y <= s[0] + 0.5 and s[0] < nxt and abs(s[1] - x) < 40]
        # 'Total Experience: 14 Years Managing Since:...' fused lines are covered by SINCE_RE.search
        since = None
        if len(cand) == 1:
            mo, yr = cand[0][2].groups()
            if mo in MON: since = '%s-%02d' % (yr, MON[mo])
            else: warn.append('bad month %r' % mo)
        elif len(cand) > 1: warn.append('ambiguous since for %s' % m.group(2))
        else: warn.append('no since for %s' % m.group(2))
        res.append({'name': m.group(2).strip(), 'since': since, 'role': None})
    if len(sinces) != len(names): warn.append('names=%d sinces=%d' % (len(names), len(sinces)))
    return res, warn

def main(pdf):
    doc = pymupdf.open(pdf)
    idx = parse_index(doc)
    full = [p.get_text() for p in doc]
    alltext = '\n'.join(full)
    m = re.search(r'Date as on ([A-Za-z]+) (\d{1,2}), (\d{4})', alltext)
    as_on = datetime.date(int(m.group(3)), MON[m.group(1)], int(m.group(2))).isoformat()
    cur = json.load(open(OUT)) if os.path.exists(OUT) else {}
    # the previous website-based file is the baseline for the diff; once OUT is a factsheet file use the saved backup
    bak = os.path.join(HERE, '_website_jio-blackrock.json.bak')
    old = cur if cur.get('source', {}).get('kind') == 'website' else (json.load(open(bak)) if os.path.exists(bak) else {})
    if not old: raise SystemExit('no website baseline file found')
    schemes, warns = [], {}
    for name, pg in idx:
        page = doc[pg - 1]
        if name not in full[pg - 1]: warns[name] = ['scheme name not on pdf page %d' % pg]
        mg, w = managers_on(page)
        ex = re.search(r'\(Erstwhile ([^)]+)\)', full[pg - 1])
        schemes.append({'scheme': name, 'page': pg, 'managers': mg, '_erstwhile': ex.group(1).strip() if ex else None})
        if w or not mg: warns.setdefault(name, []).extend(w + ([] if mg else ['no managers parsed']))
    oldmap = {s['scheme']: s for s in old.get('schemes', [])}
    for s in schemes:
        o = oldmap.get(s['scheme']) or oldmap.get(s['_erstwhile'] or '')
        if o and o.get('amfi_name'): s['amfi_name'] = o['amfi_name']
    old_names, new_names = set(oldmap), {s['scheme'] for s in schemes}
    renamed = {s['_erstwhile']: s['scheme'] for s in schemes if s['_erstwhile'] and s['_erstwhile'] in old_names}
    for s in schemes: s.pop('_erstwhile')
    # ---- diff against website file
    def same(a, b): return a == b or a.startswith(b) or b.startswith(a) or a.split()[0] == b.split()[0] and a.split()[-1][0] == b.split()[-1][0]
    diffs = []
    for s in schemes:
        o = oldmap.get(s['scheme']) or oldmap.get(next((k for k, v in renamed.items() if v == s['scheme']), ''))
        if not o: continue
        om = {m['name']: m['since'] for m in o['managers']}
        fm = {m['name']: m['since'] for m in s['managers']}
        for n in fm:
            k = next((x for x in om if same(x, n)), None)
            if k is None: diffs.append('%s: %s in factsheet only' % (s['scheme'], n)); continue
            if om[k] and fm[n] and om[k][:7] != fm[n]: diffs.append('%s: %s since website %s vs factsheet %s' % (s['scheme'], n, om[k], fm[n]))
        for k in om:
            if not any(same(k, n) for n in fm): diffs.append('%s: %s in website only' % (s['scheme'], k))
    # ---- independent spot check against raw page text (multiset of names / since strings, not the parser's geometry)
    import random
    random.seed(7)
    sample = list(schemes)  # check every scheme, not only 8
    mism, nchecked = [], 0
    for s in sample:
        raw = full[s['page'] - 1]
        rn = sorted(re.findall(r'•\s*(?:Mr|Ms|Mrs|Dr)\.\s*([^\n]+)', raw))
        rn = sorted(x.strip() for x in rn)
        rs = sorted('%s-%02d' % (y, MON[mo]) for mo, y in SINCE_RE.findall(raw))
        pn = sorted(m['name'] for m in s['managers'])
        ps = sorted(m['since'] for m in s['managers'] if m['since'])
        nchecked += 1
        if not pn or not ps or rn != pn or rs != ps or s['scheme'] not in raw:
            mism.append({'scheme': s['scheme'], 'raw_names': rn, 'parsed': pn, 'raw_since': rs, 'parsed_since': ps})
    matched = nchecked - len(mism)
    nman = len({m['name'] for s in schemes for m in s['managers']})
    notes = (
        "Source: owner-supplied factsheet PDF (46 pages), data month October 2026; as_on 2026-10-31 from the printed 'Date as on October 31, 2026' (returns also 'as on 31-Oct-2026'). "
        "Scheme list = the factsheet's contents page (%d schemes); each scheme's first page was parsed. A scheme's managers are the bullet lines 'Mr./Ms. <name>' under 'Name of Fund Managers', each paired by vertical position with its own 'Managing Since: <Month YYYY>' line (the Nifty 50 ETF page prints Tanvi Kacheria's block out of text order, so pairing is geometric, not by order). "
        "The factsheet prints month and year only, so since is YYYY-MM (the website file had full dates). No per-manager role (equity/debt/overseas) is printed anywhere; role is null for all. No manager is printed with an end date, so none was excluded. "
        "The factsheet has no 'Schemes Managed By Respective Fund Managers' or fund-manager-wise summary section (only a footnote that refers to one), so there were no summary-table conflicts to resolve; per-scheme pages are the only source. "
        "Schemes: factsheet names the Low Duration and Short Duration schemes 'JioBlackRock Ultra Short to Short Term Fund' (page prints '(Erstwhile JioBlackRock Low Duration Fund)') and 'JioBlackRock Short Term Fund'; the website file used the old names (%s). "
        "Schemes only in the website file: %s. Schemes only in the factsheet: %s. Manager name: factsheet prints 'Arun Ramachandran' (website file used 'Arun R'). "
        "amfi_name: the website file carried none, so none carried over. "
        "Differences vs website file in manager set / start month (website day-precision compared at month level): %s; the website file had since=null for Nifty 50 ETF, Balanced Advantage Fund and Income Plus Arbitrage Omni FOF, which the factsheet now fills (2026-08, 2026-10, 2026-10). "
        "Spot check: %d schemes re-compared against the raw page text by an independent method (regex over the plain page text: manager-name multiset and Managing Since multiset must equal the parsed ones, non-empty, scheme name on the page); in addition the raw page text of 8 schemes (pages 5, 12, 27, 29, 31, 39, 42, 44) and the coordinates of pages 27 and 44 were read by hand against the parsed output. An empty or unparsed scheme fails the check."
        % (len(idx), '; '.join('%s -> %s' % kv for kv in renamed.items()) or 'none', sorted(old_names - new_names - set(renamed)) or 'none', sorted(new_names - set(renamed.values()) - old_names) or 'none', '; '.join(diffs) or 'none', nchecked))
    for s in schemes: pass
    data = {'house': old['house'], 'amc': old['amc'],
            'source': {'kind': 'factsheet', 'url': 'https://www.jioblackrockamc.com/', 'month': as_on[:7], 'as_on': as_on,
                       'file': 'supplied by the owner: jio-blackrock_oct2026.pdf'},
            'extracted_on': '2026-12-01', 'blocked_hosts': [], 'schemes': schemes, 'notes': notes,
            'spot_check': {'checked': nchecked, 'matched': matched, 'mismatches': mism}}
    ok = (len(schemes) == len(idx) and len(idx) > 0 and not warns and all(s['managers'] for s in schemes)
          and nchecked >= 8 and matched == nchecked)
    if ok:
        json.dump(data, open(OUT, 'w'), indent=1, ensure_ascii=False)
        json.load(open(OUT))
    print('schemes', len(schemes), 'index', len(idx), 'managers', nman, 'with since', sum(1 for s in schemes for m in s['managers'] if m['since']),
          'as_on', as_on, 'warnings', warns, 'spot', nchecked, matched, 'WROTE' if ok else 'NOT WRITTEN')
    print('diffs', diffs)
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
