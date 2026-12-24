#!/usr/bin/env python3 -I
"""PGIM India MF factsheet -> managers per scheme.  usage: python3 -I extract_pgim.py <pdf> [out.json]
Scheme list + pages come from the Index page; managers from each scheme page's
'Name of Fund Managers:' block (positional: each name is followed, lower on the page, by its
'Total Experience' / 'Managing Since' lines); cross-checked against the footnote sentence on the
same page and the Reckoner summary tables (scheme pages win)."""
import sys, re, json, datetime, pymupdf

pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else None
doc = pymupdf.open(pdf)
txt = [p.get_text() for p in doc]
MON = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}
MON.update({"Dec": 12})
DATE = r'([A-Z][a-z]+)\s+(\d{1,2}),\s*(\d{4})'

def iso(m, d, y):
    return f"{int(y):04d}-{MON[m]:02d}-{int(d):02d}"

def canon(n):
    n = re.sub(r'^(?:Fund Manager\s+|Manager\s+)', '', n.strip())
    n = re.sub(r'^(Mr|Ms|Mrs|Dr)\.?\s*', '', n.strip())
    n = re.sub(r'\s+', ' ', n)
    return {"Anandha Padmanabhan Anjenyan": "Anandha Padmanabhan Anjeneyan"}.get(n, n)

# ---- index page -> scheme names + pages
idx = next(i for i, t in enumerate(txt) if re.search(r'^Index\s*$', t, re.M) and 'Page No.' in t)
lines = [l.strip() for l in txt[idx].splitlines()]
schemes = []
for i, l in enumerate(lines):
    if re.match(r'^PGIM India .*(Fund|Fund of Fund)\s*$', l) and i + 1 < len(lines) and lines[i + 1].startswith('('):
        # page number: first bare integer line after this entry
        j = i + 1
        while j < len(lines) and not re.fullmatch(r'\d{1,3}', lines[j]):
            j += 1
        schemes.append((l, int(lines[j])))
index_count = len(schemes)

name_re = re.compile(r'^(?:(?:Mr|Ms|Mrs)\.?\s*)?([A-Z][A-Za-z\.]+(?:\s+[A-Z][A-Za-z\.]+){1,4})\s*(?:\(([^)]*)\))?\s*$')
def parse_block(page, pno):
    heads = page.search_for("Name of Fund Managers")
    if not heads:
        return None, ["no 'Name of Fund Managers' block"]
    y0 = heads[0].y0
    blocks = page.get_text('blocks')
    # right limit of the block: 'Lump sum Amount' / 'Minimum Investment' below y0
    ystop = min([b[1] for b in blocks if b[1] > y0 and ('Lump sum' in b[4] or 'Minimum Investment' in b[4])] or [y0 + 200])
    ystop = min(ystop, y0 + 200)
    items = []  # (y, kind, value)
    for b in blocks:
        if b[0] > 200 or not (y0 < b[1] < ystop):
            continue
        t = b[4].strip()
        # split into logical lines (names may wrap to a '(Equity Portion)' line)
        t = re.sub(r'\n(\(.*?\))', r' \1', t)
        t = re.sub(r'\(([^)\n]*)\n', r'(\1 ', t)
        for ln in t.split('\n'):
            ln = ln.strip().lstrip('•').strip()
            yy = b[1]
            m = re.match(r'Total Experience:\s*(.+)', ln)
            if m: items.append((yy, 'exp', m.group(1).strip())); continue
            m = re.match(r'Managing:?\s*Since:\s*' + DATE, ln)
            if m: items.append((yy, 'since', iso(*m.groups()))); continue
            if re.match(r'Managing', ln): items.append((yy, 'BAD', ln)); continue
            m = name_re.match(ln)
            # a manager line is 'Mr. X ...' or carries a '(... Portion|Market)' role; holdings/benchmark text has neither
            if m and not ln.startswith(('Regular', 'Direct', 'Benchmark', 'Date', 'Name of')) and (re.match(r'(Mr|Ms|Mrs)\.?\s*[A-Z]', ln) or re.search(r'\([^)]*(?:Portion|portion|Market)[^)]*\)', ln)):
                items.append((yy, 'name', (canon(m.group(1)), re.sub(r'\s+', ' ', (m.group(2) or '')).strip() or None, ln)))
    # intra-block order: names then their exp/since lines sit at increasing y; sort by y with kind stable
    items.sort(key=lambda x: x[0])
    names = [it for it in items if it[1] == 'name']
    res, probs = [], []
    for k, (ny, _, (nm, role, raw)) in enumerate(names):
        nxt = names[k + 1][0] if k + 1 < len(names) else 1e9
        sn = [v for (y, kd, v) in items if kd == 'since' and ny < y < nxt]
        ex = [v for (y, kd, v) in items if kd == 'exp' and ny < y < nxt]
        if len(sn) != 1: probs.append(f"{nm}: {len(sn)} since-dates in positional window")
        res.append({"name": nm, "since": sn[0] if len(sn) == 1 else None,
                    "role": role, "total_experience": ex[0] if len(ex) == 1 else None})
    nsince = sum(1 for i in items if i[1] == 'since')
    if nsince != len(res): probs.append(f"{nsince} since-lines vs {len(res)} names")
    return res, probs

# footnote cross-check ("X (Equity Portion) is managing ... from Month dd, yyyy")
fn_re = re.compile(r'([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){1,3})\s*(?:\([^)]*\)\s*)*(?:\([^)]*\)\s*)?(?:is\s+)?managing(?:\s+(?:this\s+)?(?:fund|scheme))?\s*(?:from|since)?\s*' + DATE)
def footnote(pno):
    t = re.sub(r'\s+', ' ', txt[pno - 1] + ' ' + (txt[pno] if pno < len(txt) else ''))  # footnote sits on the scheme's second page
    m = re.search(r'Date of Inception: Regular Plan:.*?(?:is|are)? ?managing.*', t)
    if not m: return None
    s = m.group(0)[:900]
    return {canon(a): iso(*b) for a, *b in [(x[0], x[1], x[2], x[3]) for x in fn_re.findall(s)]}

NOTES = ("{n} schemes parsed, index page lists {idx}: no difference. Managers read from each scheme page's 'Name of Fund Managers' block "
 "(name, 'Managing Since', printed portion role); scheme pages are authoritative over the Reckoner summary tables. "
 "No manager is printed with an end date, so none excluded. Cross-checks: footnote sentence under each equity/hybrid scheme and Reckoner tables (pp.7-9, 44-45); "
 "automatic conflicts: {conf}. "
 "Printed quirks, none changing a date: (1) the name 'Anandha Padmanabhan Anjeneyan' is spelled 'Anjenyan' on the Retirement, Emerging Markets FoF and Global Equity FoF pages, treated as the same person; "
 "(2) Retirement Fund block says Puneet Pal 'Debt Portion', footnote says 'REITs & InVITs Debt portion' (block role used); "
 "(3) Arbitrage Fund block says Puneet Pal 'Debt Portion', footnote says 'Debt Market'; "
 "(4) Multi Asset Allocation Reckoner cell for Vivek Sharma carries text 'Over 22 years of experience' instead of a start date (scheme page gives 2025-11-28; the same Multi Asset scheme page prints Vivek Sharma 'Total Experience: 22 years +' while his other 13 scheme pages print '15 years +'; 22 years + is Vinay Paharia's figure elsewhere; experience is not stored in this file); "
 "(5) Global Equity Opportunities FoF prints no portion role; (6) on several pages the experience/since bullets are out of reading order (debt pages especially), so each manager is paired to his dates by vertical position on the page. "
 "Index page shows 'Snapshot' tables and performance/IDCW pages are not schemes. Some blocks print 'Total Experience' (e.g. '17 years +') which is not stored here.")
records, notes_conf, unparsed, fn_hits = [], [], [], {}
for nm, pg in schemes:
    res, probs = parse_block(doc[pg - 1], pg)
    if not res or probs:
        unparsed.append((nm, pg, probs))
    fn = footnote(pg)
    fn_hits[nm] = len(fn) if fn else 0
    if fn:
        for m_ in res or []:
            f = fn.get(m_['name'])
            if f and f != m_['since']:
                notes_conf.append(f"{nm} p{pg}: {m_['name']} block {m_['since']} vs footnote {f} (block used)")
    if res is not None and fn is not None:
        for k_ in fn:
            if k_ not in [x['name'] for x in res]:
                notes_conf.append(f"{nm} p{pg}: footnote names {k_} who is not in the manager block")
    records.append({"scheme": nm, "page": pg,
                    "managers": [{"name": x['name'], "since": x['since'], "role": x['role']} for x in (res or [])],
                    "_exp": {x['name']: x['total_experience'] for x in (res or [])}})

# reckoner (summary table) cross-check: every (name, date) printed there must equal the scheme page's
summ = {}
rtxt = " ".join(re.sub(r'\s+', ' ', t) for i, t in enumerate(txt) if i + 1 in (7, 8, 9, 44, 45))
for a, *b in [(x[0], x[1], x[2], x[3]) for x in re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+){1,3}) (?:\([^)]*\) )?is managing from ' + DATE, rtxt)]:
    summ.setdefault(canon(a), set()).add(iso(*b))
allpairs = {(m['name'], m['since']) for r in records for m in r['managers']}
for n_, ds in summ.items():
    for d_ in ds:
        if (n_, d_) not in allpairs:
            notes_conf.append(f"reckoner table prints {n_} from {d_}, which matches no scheme-page entry for that manager")

m = re.search(r'Fund Details as on ([A-Z][a-z]+) (\d{1,2}), (\d{4})', rtxt)
as_on = iso(*m.groups()) if m else None
month = as_on[:7] if as_on else None

result = {"house": "pgim", "amc": "PGIM India Mutual Fund",
          "source": {"kind": "factsheet", "url": "https://www.pgimindia.com/mutual-funds", "month": month, "as_on": as_on,
                     "file": "supplied by the owner: pgim_oct2026.pdf"},
          "extracted_on": "2026-12-01", "blocked_hosts": [],
          "schemes": [{k: v for k, v in r.items() if not k.startswith('_')} for r in records],
          "notes": "", "spot_check": None}
aux = {"index_count": index_count, "unparsed": unparsed, "conflicts": notes_conf, "footnote_hits": fn_hits}
# empty / partial parse must not pass
if not records or index_count == 0 or len(records) != index_count or unparsed or any(not r['managers'] for r in records) \
        or any(m['since'] is None for r in records for m in r['managers']):
    sys.exit("PARSE FAILED: " + json.dumps(aux))
result["notes"] = NOTES.format(n=len(records), idx=index_count, conf=("; ".join(notes_conf) or "none found by the automatic cross-check"))
if out:
    json.dump(result, open(out, 'w'), indent=1, ensure_ascii=False)
    print(f"wrote {out}: {len(records)} schemes of {index_count} in index; conflicts: {len(notes_conf)}")
else:
    print(json.dumps(result, indent=1, ensure_ascii=False))
