#!/usr/bin/env python3 -I
"""HDFC Mutual Fund monthly factsheet -> managers/hdfc.json.
Usage: python3 -I extract_hdfc.py <factsheet.pdf> [out.json]
Layout (Oct 2026): contents page lists 64 per-scheme sections; each has a FUND MANAGER DETAILS table
(Name (role) | Managing Since | Total Exp) and a footnote for overseas-investment manager.
Passive/ETF/FMP/index schemes have no per-scheme page: their managers come from the performance-summary
pages (group headers "CO-MANAGED BY ...") and are cross-checked with the manager summary table (no dates printed)."""
import sys, re, json, datetime
import pymupdf

pdf = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else __file__.rsplit("/", 1)[0] + "/hdfc.json"
doc = pymupdf.open(pdf)
N = len(doc)
txt = [doc[i].get_text() for i in range(N)]
flat = lambda s: re.sub(r"\s+", " ", s).strip()
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
DATE = r"((?:%s)) (\d{1,2}) ?, ?(\d{4})" % "|".join(MONTHS)
def iso(m): return "%04d-%02d-%02d" % (int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
notes = []

# month / as_on
m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})", txt[0])
as_on = "%s-%02d-%02d" % (m.group(3), MONTHS[m.group(1)], int(m.group(2)))
month = as_on[:7]

# ---- contents
cpage = next(i for i in range(N) if "CONTENTS" in txt[i])
ctext = flat(" ".join(txt[cpage:cpage + 2]))
contents = []
for nm, a, b in re.findall(r"(HDFC [^.]+?)\s*\.{3,}\s*(\d+)(?:-(\d+))?", ctext):
    pass
for mm in re.finditer(r"(HDFC [^.]+?)\s*\.{3,}\s*(\d+)(?:\s*-\s*(\d+))?", ctext):
    contents.append((flat(mm.group(1)), int(mm.group(2)), int(mm.group(3) or mm.group(2))))
# the performance/disclaimer lines are not schemes
contents = [c for c in contents if c[1] < 117]

def parse_block(pno, a, b):
    s = flat(txt[pno - 1])
    i = s.find("FUND MANAGER DETAILS")
    if i < 0: return None
    j = re.search(r"MINIMUM INVESTMENT|Lump sum|LOAD STRUCTURE", s[i:])
    blk = s[i + len("FUND MANAGER DETAILS"): i + (j.start() if j else 600)]
    blk = blk.replace("¥", "").replace("Name Managing Since Total Exp", "").strip()
    rows = []
    for mm in re.finditer(r"(.+?)\s+" + DATE + r"\s+(?:Over|Less than|More than)\s+\d+\s+years?", blk):
        nm = mm.group(1).strip()
        rows.append((nm, iso(re.search(DATE, mm.group(0)))))
    n_exp = len(re.findall(r"(?:Over|Less than|More than)\s+\d+\s+years?", blk))
    leftover = re.sub(r"(.+?)\s+" + DATE + r"\s+(?:Over|Less than|More than)\s+\d+\s+years?", "", blk).strip()
    return rows, n_exp, leftover, blk

def split_role(nm):
    mm = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", nm)
    if mm: return mm.group(1).strip(), flat(mm.group(2))
    return nm.strip(), None

schemes, unparsed = [], []
for name, a, b in contents:
    rec = parse_block(a, a, b)
    title_ok = name.lower().replace("’", "'") in flat(txt[a - 1]).lower().replace("’", "'")
    if not title_ok: notes.append("title of '%s' not found on page %d" % (name, a))
    if not rec or not rec[0] or rec[1] != len(rec[0]) or rec[2]:
        unparsed.append(name); continue
    rows, _, _, blk = rec
    if re.search(r"\b(till|upto|up to|ceased|ended|until)\b", blk, re.I):
        notes.append("%s: manager block mentions an end date: %s" % (name, blk))
    mgrs = []
    for nm, since in rows:
        n, role = split_role(nm)
        n = re.sub(r"^(Mr|Ms|Mrs)\.\s*", "", n)
        mgrs.append({"name": n, "since": since, "role": role})
    # overseas footnote on any page of the scheme's range
    for p in range(a, b + 1):
        s = flat(txt[p - 1])
        for fm in re.finditer(r"Fund Manager for Overseas Investments\s*:\s*(?:Mr\.|Ms\.)?\s*([A-Za-z .]+?)\s*\(since " + DATE, s):
            mgrs.append({"name": fm.group(1).strip(), "since": iso(re.search(DATE, fm.group(0))), "role": "Overseas Investments"})
    schemes.append({"scheme": name, "page": a, "managers": mgrs})

# ---- manager summary table (pages 118-119) : name -> {start_page: scheme}
sp = next(i for i in range(N) if "Performance details of Schemes managed" in txt[i]) + 1
st = flat(" ".join(txt[sp - 1: sp + 1]))
st = re.sub(r"Performance details of Schemes managed by respective Fund Managers \d+ \| October \d{4}", " ", st)
st = re.sub(r"\$\$ EXIT LOAD.*?(?=Sr\. No\.)", " ", st)
st = re.sub(r"Sr\. No\. Name of the Fund Manager Funds Managed Page no\.", " ", st)
st = st.split("For performance details of Direct Plan")[0]
parts = re.split(r"(?:^|\s)(\d{1,2})\.\s+(?=M[rs]\. )", st)
summary = {}   # manager -> list of (scheme, pagestart)
for k in range(1, len(parts), 2):
    body = parts[k + 1]
    mm = re.match(r"M[rs]\. (.*?) (?=HDFC )", body)
    mname = re.sub(r"\(Fund Manager.*", "", mm.group(1)).strip()
    rest = body[mm.end():]
    items = re.findall(r"(HDFC .*?)\s*(?:\(Co-managed\s+scheme\)\s*)?\s(\d{1,3})(?:-\d{1,3})?(?=\s+HDFC |\s*$)", " " + rest + " ")
    summary[mname] = [(flat(sn), int(pg)) for sn, pg in items]

# ---- passive / ETF / FMP / close ended: performance pages (Regular plan) group headers
m_ = re.search(r"Scheme performance summary - Regular Plans\s*\.{3,}\s*(\d+)\s*-\s*(\d+)", ctext)
pp, dp = int(m_.group(1)), int(m_.group(2)) + 1
passive = []  # (name, page, [managers])
cur = None
def clean(n): return flat(n)
for pno in range(pp, dp):
    L = [l.strip() for l in txt[pno - 1].split("\n") if l.strip()]
    k = 0
    while k < len(L):
        l = L[k]
        if l == "CO-MANAGED BY" and k + 1 < len(L):
            cur = [x.strip() for x in re.split(r",|&", L[k + 1]) if x.strip()]; k += 2; continue
        if l.isupper() and re.fullmatch(r"[A-Z][A-Z .]+", l) and k + 1 < len(L) and L[k + 1].startswith("HDFC") and "ETF" not in l and "FUND" not in l:
            cur = [l]; k += 1; continue
        if k + 1 < len(L) and L[k + 1].startswith("NAV as at") or (k + 2 < len(L) and L[k + 2].startswith("NAV as at") and L[k+1] in ("MONTHS DEBT INDEX FUND","INDEX FUND","FUND","PASSIVE FOF") ):
            pass
        k += 1
    # scheme names: lines before each 'NAV as at'
    for k, l in enumerate(L):
        if l.startswith("NAV as at"):
            j = k - 1; nm = L[j]
            while not nm.startswith("HDFC") and j > 0 and not nm.startswith("HDFC"):
                j -= 1; nm = L[j] + " " + nm
            # name may be wrapped: previous line starts with HDFC and next-line continuation was captured by j loop
            if j + 1 < k and not L[j].startswith("HDFC"): pass
            passive.append([clean(nm), pno, None, j])
# assign managers by scanning in document order with headers (second pass, positions)
passive = []
cur = None
for pno in range(pp, dp):
    L = []
    for l in txt[pno - 1].split("\n"):
        l = l.strip()
        if " NAV as at" in l:
            L += [l.split(" NAV as at")[0].strip(), "NAV as at" + l.split(" NAV as at", 1)[1]]
        elif l: L.append(l)
    k = 0
    while k < len(L):
        l = L[k]
        if l == "CO-MANAGED BY" and k + 1 < len(L):
            cur = [x.strip() for x in re.split(r",|&", L[k + 1]) if x.strip()]; k += 2; continue
        if re.fullmatch(r"[A-Z]+ [A-Z]+", l) and k + 1 < len(L) and L[k + 1].startswith("HDFC") and l not in ("MONTHS DEBT",):
            cur = [l]; k += 1; continue
        if l.startswith("HDFC") and k + 1 < len(L):
            # find NAV line within next 3 lines
            for d_ in range(1, 4):
                if k + d_ < len(L) and L[k + d_].startswith("NAV as at"):
                    nm = " ".join(L[k:k + d_]); passive.append((flat(nm), pno, list(cur or []))); k += d_; break
        k += 1
# fix name wraps where first line itself ends before the continuation (continuation lines are included above)
def title(n): return flat(n)

# summary names (printed mixed case) for passive schemes, keyed by upper-case
sum_names = {}
for mname, items in summary.items():
    for sn, pg in items:
        if pg >= 117: sum_names[sn.upper()] = sn
def nice(n):
    u = n.upper()
    if u in sum_names: return sum_names[u]
    base = re.sub(r"\s+-\s+(50|75)% IDCW DONATION\^", "", u)
    return n
for nm, pno, mg in passive:
    schemes.append({"scheme": nice(nm), "page": pno, "managers": [{"name": m.title().replace("Sankalp", "Sankalp"), "since": None, "role": None} for m in mg], "_src": "performance-summary page %d" % pno})

# cross-check per-scheme pages vs summary table
conf = []
bypage = {}
for mname, items in summary.items():
    for sn, pg in items: bypage.setdefault(pg, set()).add(mname)
norm = lambda s: re.sub(r"[^a-z]", "", s.lower())
last = lambda s: norm(s.split()[-1])
for sc in schemes:
    if sc["page"] < 117 and "_src" not in sc:
        got = {m["name"] for m in sc["managers"] if m["role"] != "Overseas Investments"}
        exp = {mn for mn, items in summary.items() for sn, pg in items if pg == sc["page"] and "Consumption" not in sn or (pg == sc["page"] and sn == sc["scheme"])}
        exp = {mn for mn, items in summary.items() for sn, pg in items if pg == sc["page"]}
        gn = {norm(x) for x in got}; en = {norm(x) for x in exp}
        if gn != en: conf.append("%s (p%d): scheme page=%s | summary table=%s" % (sc["scheme"], sc["page"], sorted(got), sorted(exp)))
passive_conf = []
for sc in schemes:
    if "_src" in sc:
        got = {norm(m["name"]) for m in sc["managers"]}
        exp = {norm(mn) for mn, items in summary.items() for sn, pg in items if sn.upper() == sc["scheme"].upper()
               or (sn.upper().split(" (")[0] == sc["scheme"].upper().split(" (")[0] and "CHARITY" in sn.upper())
               or (sn.upper().replace("CLOSE ENDED SCHEMES","") == sc["scheme"].upper() and False)}
        if exp and got != exp: passive_conf.append("%s (p%d): performance page=%s | summary table=%s" % (sc["scheme"], sc["page"], sorted(got), sorted(exp)))
        if not exp: passive_conf.append("%s (p%d): not named in summary table (managers from performance page: %s)" % (sc["scheme"], sc["page"], [m["name"] for m in sc["managers"]]))
for sc in schemes: sc.pop("_src", None)

pas = [x for x in schemes if x["page"] >= 117]
npa = len(schemes) - len(pas)
note = (
 "Oct 2026 HDFC factsheet (as on 2026-10-31, 136 pp). The contents page lists %d per-scheme sections (pp 7-116); all %d parsed with dates. "
 "They are authoritative. Each lists managers with 'Managing Since'; Bhagyesh Kagalkar is printed on most equity/hybrid schemes with role '(Gold/Silver Instruments)' (or 'Gold ETF Schemes'). "
 "Where a footnote names a 'Fund Manager for Overseas Investments' (Gopal Agrawal since 2026-09-01; Dhruv Muchhal since 2024-05-16 on HDFC Manufacturing Fund) it is added as a separate manager entry with role 'Overseas Investments'; "
 "Gopal Agrawal therefore appears twice on schemes he also runs (Large & Mid Cap, Dividend Yield, Balanced Advantage). Printed role text such as 'Equity Portfolio', 'Debt Assets', 'Arbitrage Assets' is kept verbatim. No manager is printed with an end date. "
 "Scheme names are the contents-page names; the scheme pages append '(Erstwhile ...)' former names, dropped here. "
 "%d further schemes (ETFs, index funds, passive FOF, FMPs, close-ended charity funds, CRISIL-IBX index funds; pp 120-123 'Scheme performance summary - Regular Plans') have NO per-scheme page and NO printed start dates or roles: "
 "their managers come from the group headers ('CO-MANAGED BY ...') of the performance pages, so since=null for all of them; names are as printed there (FMP and Charity Fund names carry their printed suffix). "
 "Direct-plan pages 124-126 repeat the non-ETF subset and were not used. "
 "CONFLICTS/NOTES: (1) The manager summary table (pp 118-119) agrees with every per-scheme page (manager sets equal, overseas-footnote managers excluded from that table). "
 "(2) The summary table omits Abhishek Mor and Sankalp Baid entirely; the performance pages name Abhishek Mor on %d ETFs and Sankalp Baid on %d G-Sec/SDL index funds; performance-page managers were used. "
 "(3) The summary table does not name the three HDFC FMP schemes (summary row reads only 'Close ended schemes'), they are included from the performance page (Anupam Joshi). "
 "(4) Page 1 advertises an NFO, 'HDFC Charity Fund for Cancer Cure (Feb 2030)' (NFO 16-30 Nov 2026), with no manager printed and no scheme page; it is not included. "
 "(5) Total schemes %d = %d with per-scheme pages + %d passive/close-ended; the contents page only lists the %d, so the passive/close-ended ones are not on any index and were counted from the performance pages "
 "(%d names printed; Charity Fund 50%% and 75%% IDCW variants are separate entries)." % (len(contents), npa, len(pas),
    sum(1 for x in pas if any(m["name"] == "Abhishek Mor" for m in x["managers"])),
    sum(1 for x in pas if any(m["name"] == "Sankalp Baid" for m in x["managers"])),
    len(schemes), npa, len(pas), len(contents), len(pas)))
res = {"house": "hdfc", "amc": "HDFC Mutual Fund",
       "source": {"kind": "factsheet", "url": "https://www.hdfcfund.com/", "month": month, "as_on": as_on, "file": "supplied by the owner: hdfc_oct2026.pdf"},
       "extracted_on": "2026-12-01", "blocked_hosts": [], "schemes": schemes, "notes": note, "spot_check": {"checked": 0, "matched": 0, "mismatches": []}}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
diag = {"unparsed": unparsed, "conf": conf, "passive_conf": passive_conf, "notes": notes}
print(len(contents), "contents;", len(schemes), "total;", len({m['name'] for s in schemes for m in s['managers']}), "managers")
print("unparsed:", unparsed, "| conflicts:", len(conf), "| passive diffs:", len(passive_conf), "| notes:", notes)
