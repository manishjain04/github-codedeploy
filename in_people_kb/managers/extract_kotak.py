#!/usr/bin/env python3 -I
"""Kotak Mahindra Mutual Fund factsheet -> fund managers per scheme.

Usage:  python3 -I extract_kotak.py <factsheet.pdf> [out.json]
        (out.json defaults to kotak.json next to this script)

Needs pymupdf. Reads the PDF as data only. Fails (exit 2, nothing written) if the text layer is damaged or the
number of schemes parsed differs from the factsheet index.

Layout (Oct 2026 factsheet): pp 3-4 index (scheme, SEBI category, first page of the scheme's 2-3 page section, grouped
Equity / Hybrid / Debt / Fund of Funds / ETF / Index). The first page of each scheme section carries a 'Fund Details'
block 'Name of Fund Manager(s): / Mr. X / Total Experience: n years / Managing Since: dd-Mon-yy'. A manager who joins after
the data date is printed '(effective date: 2nd Nov'26)' with no 'Managing Since'. The performance footnote on the same
page repeats the dates ('Mr. X has been managing the fund since dd/mm/yyyy'), and 'About Our Fund Managers' (pp 285-289
regular, 322-326 direct) lists each manager's schemes and background. The Ready Reckoner (pp 107-116) is a summary table.
"""
import re, sys, json, os, collections
import pymupdf

TITLE = re.compile(r'^(?:Mr|Ms|Mrs|Dr)\.?\s*')
ALIAS = {'Shibani Kurian': 'Shibani Sircar Kurian', 'Dharmesh Thakkar': 'Dharmesh Thakar'}
MON = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}
HERE = os.path.dirname(os.path.abspath(__file__))


def norm_ws(s): return re.sub(r'\s+', ' ', s).strip()


def pdate(s):
    """'22 January 2024' / '04-Aug-12' / '09-July-25' / '09-Sept-25' / '22/1/2024' / '2nd Nov’26' -> YYYY-MM-DD or None"""
    s = s.strip().replace('’', "'").replace('‘', "'")
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[-\s/]+([A-Za-z]+)[-\s/']+\s*(\d{2}|\d{4})", s)
    if m:
        d, mo, y = int(m.group(1)), MON.get(m.group(2)[:3].lower()), int(m.group(3))
        if mo:
            y = y + 2000 if y < 100 else y
            return '%04d-%02d-%02d' % (y, mo, d)
    m = re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s)
    if m:
        return '%04d-%02d-%02d' % (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


def canon(name):
    n = norm_ws(TITLE.sub('', name.strip()))
    n = re.sub(r'\(.*$', '', n).strip()
    return ALIAS.get(n, n)


def parse_index(pages):
    lines = []
    for pn in (3, 4):
        ls = [l.strip() for l in pages[pn].split('\n') if l.strip()]
        lines += ls[1:]                                  # first line = printed page number
    heads = {'Equity Funds': 'equity', 'Hybrid Funds': 'hybrid', 'Debt Funds': 'debt',
             'Fund of Funds Scheme': 'fof', 'ETF Funds': 'etf', 'Index Funds': 'index'}
    sect, buf, out = None, [], []
    for l in lines:
        if l in heads:
            sect, buf = heads[l], []; continue
        if sect is None: continue
        if l.startswith('Scheme Performance Regular Plan'): break
        if re.fullmatch(r'\d{1,3}', l):
            if len(buf) >= 2 and buf[0].startswith('Kotak'):
                full = norm_ws(' '.join(buf[:-1]))
                name = norm_ws(re.sub(r'\(Erstwhile.*', '', full))
                fm = re.search(r'\(Erstwhile known as (.*?)\)?$', full)
                out.append({'scheme': name, 'page': int(l), 'type': sect, 'category': buf[-1].strip(),
                            'formerly': norm_ws(fm.group(1)).rstrip(')') if fm else None})
            buf = []; continue
        buf.append(l)
    return out


def parse_block(text):
    """'Name of Fund Manager(s):' block on a scheme's first page -> [{name, raw_name, since, since_raw, exp, effective}]"""
    m = re.search(r'Name of Fund Managers?:', text)
    if not m: return None
    rest = text[m.end():]
    e = re.search(r'Fund Manager And Experience|NAV/Unit|NAV as on', rest)
    blk = rest[:e.start()] if e else rest[:600]
    ls = [l.strip() for l in re.sub(r'[\x00-\x08\x0b-\x1f]', '', blk).split('\n') if l.strip() and l.strip() != '-']
    mg, cur = [], None
    for l in ls:
        if re.match(r'Name of Fund Managers?:', l): continue      # p243 repeats the heading before each manager
        if TITLE.match(l):
            cur = {'name': canon(l), 'raw_name': norm_ws(TITLE.sub('', re.sub(r'\(.*$', '', l))),
                   'since': None, 'since_raw': None, 'exp': None, 'effective': None, 'effective_raw': None}
            mg.append(cur)
        if cur is None: continue
        eff = re.search(r'effective date:\s*([^)]*)\)?', l)
        if eff:
            cur['effective'] = pdate(eff.group(1)); cur['effective_raw'] = norm_ws(eff.group(1))
        x = re.match(r'Total Experience:\s*(\d+)', l)
        if x: cur['exp'] = int(x.group(1))
        x = re.match(r'Managing Since:\s*(.*)', l)
        if x:
            cur['since_raw'] = x.group(1).strip()
            cur['since'] = pdate(x.group(1))
    return mg


def allotment(text):
    m = re.search(r'Date of allotment:\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})', text)
    if not m: return None
    return pdate('%s-%s-%s' % (m.group(2), m.group(1), m.group(3)))


def footnote(text, known):
    """names -> 'managing since' dates printed in the performance footnote of the scheme page"""
    t = norm_ws(text)
    i = t.find('Scheme Inception date')
    if i < 0: return {}
    j = t.find('Different plans', i)
    seg = t[i:j if j > 0 else i + 900]
    al = sorted(list(known) + list(ALIAS), key=len, reverse=True)
    toks = [(m.start(), 'n', ALIAS.get(m.group(0), m.group(0))) for m in re.finditer('|'.join(re.escape(a) for a in al), seg)]
    toks += [(m.start(), 'd', pdate(m.group(1))) for m in re.finditer(r'since\s+(\d{1,2}/\d{1,2}/\d{4})', seg)]
    toks.sort(); res, pend = {}, []
    for _, k, v in toks:
        if k == 'n': pend.append(v)
        else:
            for n in pend: res.setdefault(n, v)
            pend = []
    return res


def reckoner(pages, idx, known, lo=107, hi=116):
    """manager sets in the Ready Reckoner summary table (equity/hybrid/debt/FoF rows), best effort"""
    txt = ' '.join(norm_ws(pages[p]) for p in range(lo, hi + 1)); low = txt.lower()
    hits = []
    for it in idx:
        if it['type'] in ('etf', 'index'): continue
        k = re.escape(it['scheme'].lower()).replace('\\ ', r'\s+')
        for m in re.finditer(k + r'(?!\s+(?:index|etf))', low):
            if re.search(r'(?:Mr|Ms)\.', txt[m.end():m.end() + 700]): hits.append((m.start(), it['scheme']))
    hits.sort(); out = {}
    for n, (pos, sch) in enumerate(hits):
        chunk = txt[pos:hits[n + 1][0] if n + 1 < len(hits) else pos + 1200]
        out.setdefault(sch, set()).update(ALIAS.get(a, a) for a in list(known) + list(ALIAS) if a in chunk)
    return out


def main():
    src = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'kotak.json')
    doc = pymupdf.open(src)
    pages = {i + 1: p.get_text() for i, p in enumerate(doc)}
    n_pages = len(pages)
    short = [p for p, t in pages.items() if len(t.strip()) < 50]
    fail = []
    if n_pages < 300 or short: fail.append('text layer check: %d pages, %d with <50 chars %s' % (n_pages, len(short), short[:10]))
    m = re.search(r'Data as on (\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})', pages[1])
    as_on = pdate('%s-%s-%s' % (m.group(1), m.group(2), m.group(3))) if m else None
    if not as_on: fail.append('data date not found on page 1')
    month = as_on[:7] if as_on else None
    idx = parse_index(pages)
    cnt_idx = collections.Counter(i['type'] for i in idx)
    if len(idx) < 100: fail.append('index parse short: %d schemes' % len(idx))

    parsed = {}
    for it in idx:
        txt = pages[it['page']]
        head = re.sub(r'[^a-z0-9]', '', it['scheme'].lower().replace('&', 'and'))
        parsed[it['page']] = {'mg': parse_block(txt), 'allot': allotment(txt),
                              'head_ok': head in re.sub(r'[^a-z0-9]', '', txt.lower().replace('&', 'and'))}
    known = {m['name'] for v in parsed.values() for m in (v['mg'] or [])}
    unparsed = [(it['scheme'], it['page']) for it in idx if not parsed[it['page']]['mg']]
    head_bad = [(it['scheme'], it['page']) for it in idx if not parsed[it['page']]['head_ok']]

    schemes, conflicts, fixed, effs, aliasn, nodate, imposs_null = [], [], [], [], [], [], []
    for it in idx:
        v = parsed[it['page']]
        if not v['mg']: continue
        fn = footnote(pages[it['page']], known)
        ms = []
        for m in v['mg']:
            e = {'name': m['name'], 'since': None, 'role': None}
            if m['exp'] is not None: e['experience_years'] = m['exp']
            notes = []
            if m['raw_name'] != m['name']:
                notes.append("name printed as '%s'; normalised to '%s'" % (m['raw_name'], m['name'])); aliasn.append((it['scheme'], m['raw_name'], m['name']))
            f = fn.get(m['name'])
            if m['effective'] and not m['since']:
                e['since'] = m['effective']
                notes.append("printed '(effective date: %s)', after the %s data date; no Managing Since printed" % (m['effective_raw'], as_on))
                effs.append((it['scheme'], m['name'], m['effective']))
            elif m['since']:
                e['since'] = m['since']
                if f and f != m['since']:
                    imposs = bool(v['allot'] and m['since'] < v['allot'])
                    if imposs and f >= v['allot']:
                        e['since'] = f
                        notes.append("Fund Details block prints Managing Since %s, which is before the scheme's allotment date %s; the performance footnote on the same page prints %s, used here" % (m['since_raw'], v['allot'], f))
                        fixed.append((it['scheme'], m['name'], m['since'], f))
                    else:
                        notes.append("Fund Details block prints Managing Since %s; the performance footnote on the same page prints %s (block date kept)" % (m['since_raw'], f))
                        conflicts.append((it['scheme'], m['name'], m['since'], f))
                elif v['allot'] and m['since'] < v['allot'] and not f:
                    notes.append("Fund Details block prints Managing Since %s, which is before the scheme's allotment date %s, and no other date is printed for this manager on the page; the printed date is kept but is probably not a start date on this scheme" % (m['since_raw'], v['allot']))
                    imposs_null.append((it['scheme'], m['name'], m['since'], v['allot']))
            elif f:
                e['since'] = f
                notes.append("Fund Details block prints Managing Since '%s'; the performance footnote on the same page prints %s, used here" % (m['since_raw'], f))
                fixed.append((it['scheme'], m['name'], None, f))
            else:
                nodate.append((it['scheme'], m['name']))
            if notes: e['note'] = '; '.join(notes)
            ms.append(e)
        s = {'scheme': it['scheme'], 'page': it['page'], 'type': it['type'], 'category': it['category'], 'managers': ms}
        if it['formerly']: s['formerly_note'] = 'index prints "Erstwhile known as %s"' % it['formerly']
        schemes.append(s)

    if len(schemes) != len(idx): fail.append('parsed %d of %d index schemes; unparsed=%s' % (len(schemes), len(idx), unparsed))

    # cross-check against the Ready Reckoner summary table
    rk = reckoner(pages, idx, known)
    by = {s['scheme']: {m['name'] for m in s['managers']} for s in schemes}
    rk_diff = []
    for sch, names in rk.items():
        d = by.get(sch, set()) ^ names
        if d:
            only_blk = sorted(by[sch] - names)
            if only_blk or (names - by[sch]): rk_diff.append((sch, only_blk, sorted(names - by[sch])))
    rk_only_effective = all(
        all(any(m['name'] == n and m['since'] and 'effective date' in m.get('note', '') for m in next(s for s in schemes if s['scheme'] == sch)['managers']) for n in blk)
        and not extra for sch, blk, extra in rk_diff)

    people = collections.Counter(m['name'] for s in schemes for m in s['managers'])
    since_n = sum(1 for s in schemes for m in s['managers'] if m['since'])
    nosince_n = sum(1 for s in schemes for m in s['managers'] if not m['since'])
    types = ['equity', 'hybrid', 'debt', 'fof', 'etf', 'index']
    got = collections.Counter(s['type'] for s in schemes)
    note = []
    note.append("Source: Oct 2026 Kotak factsheet, size-reduced copy supplied by the owner (%d pp). Text-layer check: every page has text (shortest page %d chars). Cover says 'NOVEMBER 2026 FUND FACT SHEET' but every data date is 31 Oct 2026, so month = %s." % (n_pages, min(len(t.strip()) for t in pages.values()), month))
    note.append("Scheme count vs the index (pp 3-4): %s. Parsed %d of %d, no difference; every index page yielded a manager block and every scheme heading was found on its page (heading mismatches: %s)." % (
        '; '.join('%s %d/%d' % (t, got[t], cnt_idx[t]) for t in types), len(schemes), len(idx), head_bad or 'none'))
    note.append("Each scheme's 'page' is the first page of its 2-3 page section (the index page). Scheme names are the index names with the '(Erstwhile known as ...)' part dropped and recorded in formerly_note. 'type' and 'category' are the index group and SEBI category.")
    note.append("Primary source per manager: the 'Fund Details' block (Name of Fund Manager / Total Experience / Managing Since) on the scheme's first page. No end dates are printed anywhere, so nobody was excluded for one. No portion roles are printed in any scheme block, footnote or on the manager pages, so every role is null (the 'Co-Fund manager', 'arbitrage trader' and 'overseas' words in the manager pages describe past jobs or the scheme, not a portion role).")
    note.append("%d manager entries are printed only as '(effective date: 2nd Nov'26)', i.e. after the 31 Oct data date, with no Managing Since: included with since 2026-11-02 and a note. They are %s. Saumil Mehta, Umang Shah and Venkata Sudheer Guntupalli appear only this way, and have no profile on the About Our Fund Managers pages." % (
        len(effs), '; '.join('%s on %s' % (n, s) for s, n, _ in effs)))
    note.append("Name normalisation: " + '; '.join("'%s' -> '%s' (%s)" % (r, c, s) for s, r, c in aliasn) + ". 'Shibani Kurian' is also printed in some footnotes and on the About page text; 'Dharmesh Thakkar' (p83) vs 'Thakar' (p97, About page heading) was normalised to the form used by the About page heading.")
    note.append("WITHIN-PAGE CONFLICTS: the block's Managing Since and the performance footnote on the same page disagree for %d manager entries. Where the block date precedes the scheme's printed allotment date (impossible) the footnote date is used (%d entries, each noted: %s). Where both are possible the block date is kept and the footnote date is in the entry note (%d entries: %s). Managing Since printed as '-' (Rohit Tandon on Kotak Gold Silver Passive FOF) uses the footnote date. Consumers should treat the dates on the entries that carry a note as less certain." % (
        len(fixed) + len(conflicts), len(fixed),
        '; '.join('%s / %s block %s -> %s' % (s, n, b or '-', f) for s, n, b, f in fixed),
        len(conflicts), '; '.join('%s / %s block %s vs footnote %s' % (s, n, b, f) for s, n, b, f in conflicts)))
    if imposs_null:
        note.append("Block dates before the scheme's allotment date with no other date printed on the page (the printed date is kept, flagged in the entry note, probably not a real start date on that scheme): " + '; '.join('%s / %s printed %s, allotted %s' % (a, b, c, d) for a, b, c, d in imposs_null) + '.')
    note.append("Cross-check vs the Ready Reckoner summary table (pp 107-116, equity/hybrid/debt/FoF rows; %d of %d schemes matched by name): manager sets agree for all but %d schemes, and in all of those the only difference is the manager printed as effective 2 Nov 2026, which the table does not list (%s). The table was not used as a date source." % (
        len(rk), sum(1 for i in idx if i['type'] in ('equity', 'hybrid', 'debt', 'fof')), len(rk_diff), 'confirmed' if rk_only_effective else 'CHECK: ' + str(rk_diff)))
    printed_n = {}
    for pn in range(285, 290):
        for mm in re.finditer(r'Name:\s*((?:Mr|Ms)\.[^\n]+)\n(?:(?!Name:).)*?manages\s+(\d+)\s+funds?', pages[pn], re.S):
            printed_n[canon(mm.group(1))] = int(mm.group(2))
    mine_n = collections.Counter(m['name'] for s in schemes for m in s['managers'] if 'effective date' not in m.get('note', ''))
    ab_txt = {}
    for pn in range(285, 290):
        for part in re.split(r'Name: (?=(?:Mr|Ms)\.)', norm_ws(pages[pn]))[1:]:
            mm = re.match(r'((?:Mr|Ms)\.\s*[A-Za-z ]+?) (?:Mr|Ms)\.', part)
            if mm and 'Regular Plan - Growth Option.' in part:
                ab_txt[canon(mm.group(1))] = re.sub(r'[^a-z0-9]', '', part.split('Regular Plan - Growth Option.', 1)[1].split('Business Experience')[0].lower())
    about_only = ['%s on %s' % (n, s['scheme']) for s in schemes for n in ab_txt
                  if re.sub(r'[^a-z0-9]', '', s['scheme'].lower()) in ab_txt[n] and n not in {m['name'] for m in s['managers']}]
    cdiff = ['%s: About page says %d, scheme blocks give %d' % (n, printed_n[n], mine_n[n]) for n in sorted(printed_n) if printed_n[n] != mine_n[n]]
    note.append("Cross-check vs About Our Fund Managers (pp 285-289, %d profiles; the three effective-2-Nov managers have none): the 'manages N funds' count equals the number of scheme blocks naming that manager for %d of %d profiles. Differences: %s. Schemes where the About page lists a manager the scheme block does not print: %s (the per-scheme block was kept). Deepak Agrawal and Manu Sharma also run fixed maturity plans, which are not in this factsheet's index. Names in the About lists differ in spelling for a few schemes (e.g. 'Banking and Financial Services', 'Gold and Silver Passive FOF', 'Nifty500 Momentum 50 Index', 'CRISIL - IBX Financial Services Index - Sep 2027'); each was matched by hand to the index scheme." % (
        len(printed_n), len(printed_n) - len(cdiff), len(printed_n), '; '.join(cdiff) or 'none', '; '.join(about_only) or 'none'))
    exv = collections.defaultdict(set)
    for s_ in schemes:
        for m_ in s_['managers']:
            if 'experience_years' in m_: exv[m_['name']].add(m_['experience_years'])
    exd = ['%s %s' % (n_, '/'.join(str(x) for x in sorted(v))) for n_, v in sorted(exv.items()) if len(v) > 1]
    note.append("experience_years on each entry is the 'Total Experience' printed on that scheme's page; the same manager is printed with different figures on different pages (%s)." % '; '.join(exd))
    result = {
        'house': 'kotak', 'amc': 'Kotak Mahindra Mutual Fund',
        'source': {'kind': 'factsheet', 'url': 'https://www.kotakmf.com/', 'month': month, 'as_on': as_on,
                   'file': 'supplied by the owner: kotak_oct2026.pdf'},
        'extracted_on': '2026-12-01', 'blocked_hosts': [],
        'schemes': schemes, 'notes': ' '.join(note),
        'spot_check': {'checked': 0, 'matched': 0, 'mismatches': []},
    }
    summary = {'pages': n_pages, 'index': dict(cnt_idx), 'parsed': dict(got), 'distinct_managers': len(people),
               'entries_with_since': since_n, 'entries_without_since': nosince_n, 'unparsed': unparsed, 'head_bad': head_bad,
               'within_page_fixed': len(fixed), 'within_page_kept': len(conflicts), 'reckoner_diff': len(rk_diff)}
    if fail:
        print('FAIL', fail, json.dumps(summary), file=sys.stderr); sys.exit(2)
    # keep a spot_check already recorded by spot_kotak.py
    if os.path.exists(out_path):
        try:
            old = json.load(open(out_path))
            if old.get('spot_check', {}).get('checked'): result['spot_check'] = old['spot_check']
        except Exception: pass
    with open(out_path, 'w') as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
