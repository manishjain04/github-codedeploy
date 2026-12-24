#!/usr/bin/env python3
"""UTI MF managers from the monthly factsheet PDFs (Active + Passive).
Usage: extract_uti_factsheet.py <active.pdf> <passive.pdf> <raw_out.json>
Scheme name = Fund Finder entry matched by printed page number (first line of page).
Managers = geometry-based read of the 'Fund Manager Details' box (left column): each '•' bullet starts a
manager; the 'Managing Since: <Mon YYYY>' line that follows (same visual block) is that manager's start.
(Plain text order is NOT reliable: dates come out in a different order from bullets on some pages.)"""
import fitz, re, sys, json
MON = {m[:3].lower(): i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
ROLE = re.compile(r"(Equity and Commodity portion|Equity Portion|Debt Portion|Overseas[^,)]*|Co-Fund Manager|Assistant Fund Manager|Asst\.? Fund Manager)", re.I)
NORM = lambda x: re.sub(r"[^a-z0-9]", "", x.lower().replace("exchange traded fund", "etf").replace("fund of fund", "fof").replace("and", "&"))

def summary(doc):
    """'FUND MANAGER SUMMARY' pages (active factsheet): {manager: [scheme names as printed]}"""
    out, cur = {}, None
    for p in doc:
        t = p.get_text()
        if "FUND MANAGER SUMMARY" not in t: continue
        L = [l.strip() for l in t.split("\n") if l.strip()]
        for i, l in enumerate(L):
            if re.match(r"^(Mr|Ms|Mrs)\.? ", l) and i and re.fullmatch(r"\d{1,2}", L[i - 1]):
                cur = re.sub(r"^(Mr|Ms|Mrs)\.?\s*", "", l); out[cur] = []
            elif l.startswith("UTI") and cur: out[cur].append(re.sub(r"\s*(\(.*|[*#@^]+.*|Assistant.*|Along.*)$", "", l, flags=re.I).strip(" .-"))
    return out
DATE = re.compile(r"(?:Managing Since:|Managing the scheme)\s*([A-Za-z]+)\.?,?\s*(\d{4})")

def finder(doc):
    lines = []
    for p in doc[:3]:
        t = p.get_text()
        if "FUND FINDER" in t: lines += [l.strip() for l in t.split("\n") if l.strip()]
    out, cur = {}, None
    for l in lines:
        if re.match(r"^UTI\b", l): cur = l
        elif re.fullmatch(r"\d{2,3}", l) and cur: out[l] = cur; cur = None
    return out

def clean_name(raw):
    s = re.sub(r"\s+", " ", raw.lstrip("•").strip())
    rs = []
    for m in ROLE.finditer(s):
        v = re.sub(r"(?i)asst\.?", "Assistant", m.group(1)); v = re.sub(r"(?i)portion", "Portion", v[0].upper() + v[1:]); v = re.sub(r"(?i)^equity portion$", "Equity Portion", v)
        if v.lower() not in [x.lower() for x in rs]: rs.append(v)
    role = "; ".join(rs) or None
    s = re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s*", "", s)
    s = re.split(r"\s*[-–,(]|\s+(?:Assistant|Co-Fund|Asst)", s)[0]
    return s.strip(" .-"), role

def read_box(p):
    r = p.search_for("Name of Fund Manager")
    if not r: return None, None
    a = r[0]
    ends = [q.y0 for k in ("Minimum Investment", "Load Structure") for q in p.search_for(k) if q.y0 > a.y0 and abs(q.x0 - a.x0) < 30]
    rect = fitz.Rect(a.x0 - 5, a.y0 - 1, a.x0 + 145, min(ends) - 1 if ends else a.y0 + 200)
    words = p.get_text("words", clip=rect)
    rows = []
    for w in sorted(words, key=lambda w: (round(w[1]), w[0])):
        if rows and abs(rows[-1][0] - w[1]) < 3: rows[-1][1].append(w)
        else: rows.append([w[1], [w]])
    return [" ".join(x[4] for x in sorted(ws, key=lambda w: w[0])) for _, ws in rows], rect

def parse(lines):
    mg, cur = [], None
    for l in lines[1:]:
        m = DATE.search(l)
        if l.startswith("•"):
            cur = {"raw": l, "since": None}; mg.append(cur)
        elif m and cur is not None:
            mo = m.group(1)[:3].lower()
            if mo in MON: cur["since"] = f"{m.group(2)}-{MON[mo]:02d}"
        elif cur is not None and not re.match(r"^(Total Experience|Managing|\d+ Yrs)", l) and cur["since"] is None and "Total" not in cur["raw"][-14:]:
            cur["raw"] += " " + l   # wrapped continuation of the bullet
    return mg

def run(files):
    res, issues = [], []
    for f in files:
        doc = fitz.open(f); fin = finder(doc)
        for i, p in enumerate(doc):
            if "Name of Fund Manager" not in p.get_text(): continue
            pg = p.get_text().split("\n")[0].strip(); name = fin.get(pg)
            if not name: issues.append(f"{f} pdf-page {i+1}: printed page {pg} not in Fund Finder"); continue
            lines, rect = read_box(p); mg = parse(lines)
            ms = []
            for g in mg:
                n, role = clean_name(g["raw"]); ms.append({"name": n, "since": g["since"], "role": role, "_raw": g["raw"]})
            if not ms or any(not m["since"] for m in ms): issues.append(f"{name}: managers/dates incomplete: {[(m['name'], m['since']) for m in ms]}")
            res.append({"scheme": name, "page": i + 1, "file": f.split("/")[-1], "printed_page": pg, "managers": ms, "_lines": lines})
    return res, issues

def crosscheck(res, files):
    """Independent re-reads: (a) Fund Manager Summary page (who manages what), (b) the 'managed by X since Mon YYYY'
    disclaimer on each scheme's second page (dates). Returns list of disagreements."""
    docs = {f.split("/")[-1]: fitz.open(f) for f in files}
    sm = summary(docs[[k for k in docs if "active" in k][0]])
    smn = {k: {NORM(v) for v in vs} for k, vs in sm.items()}
    bad, n_sum, n_disc = [], 0, 0
    for r in res:
        d = docs[r["file"]]
        disc = ""
        for q in (r["page"], r["page"] + 1):   # 0-based index r["page"] = following page
            if q < len(d): disc += " " + re.sub(r"\s+", " ", d[q].get_text())
        for m in r["managers"]:
            role = (m["role"] or "").lower()
            if "active" in r["file"] and not re.search(r"assistant|co-fund", role):
                n_sum += 1
                hit = [k for k, v in smn.items() if k.split()[-1] == m["name"].split()[-1] and any(NORM(r["scheme"]).startswith(x[:len(NORM(r["scheme"]))]) or x.startswith(NORM(r["scheme"])) for x in v)]
                if not hit: bad.append(f"{r['scheme']}: {m['name']} not listed under that scheme in Fund Manager Summary")
            if m["since"]:
                y, mo = m["since"].split("-"); mon = [k for k, v in MON.items() if v == int(mo)][0]
                pat = re.compile(re.escape(m["name"].split()[-1]) + r"[^.]{0,80}?(?:since|scheme)\s+" + mon + r"\w*[\s.,\-]*" + y, re.I)
                if pat.search(disc): n_disc += 1
    return bad, n_sum, n_disc, sm

if __name__ == "__main__":
    act, pas, out = sys.argv[1:4]
    res, issues = run([act, pas])
    bad, n_sum, n_disc, sm = crosscheck(res, [act, pas])
    json.dump({"schemes": res, "issues": issues, "crosscheck_bad": bad, "summary": sm}, open(out, "w"), indent=1, ensure_ascii=False)
    print(len(res), "schemes;", len({m["name"] for r in res for m in r["managers"]}), "managers;", len(issues), "issues")
    print("summary-page check:", n_sum, "pairs,", len(bad), "not found;", "disclaimer text confirms", n_disc, "dates")
    for x in issues + bad: print(" ", x)

def build_json(raw_path, out_path, notes, spot, month="2026-10", as_on="2026-10-31", extracted_on="2026-12-01"):
    """Write the final per-house file (strip internal _raw/_lines keys)."""
    raw = json.load(open(raw_path))
    schemes = [{"scheme": r["scheme"], "page": r["page"],
                "managers": [{"name": m["name"], "since": m["since"], "role": m["role"]} for m in r["managers"]]} for r in raw["schemes"]]
    out = {"house": "uti", "amc": "UTI Mutual Fund",
           "source": {"kind": "factsheet", "url": "https://www.utimf.com/downloads/fact-sheet (files on d3ce1o48hc5oli.cloudfront.net)",
                      "month": month, "as_on": as_on, "file": "factsheets/uti/active_nov2026.pdf + factsheets/uti/passive_nov2026.pdf"},
           "extracted_on": extracted_on, "blocked_hosts": [], "schemes": schemes, "notes": notes, "spot_check": spot}
    json.dump(out, open(out_path, "w"), indent=1, ensure_ascii=False)
    return out
