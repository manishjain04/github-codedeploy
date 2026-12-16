#!/usr/bin/env python3
"""Bandhan: managers + 'Managing Since' from the monthly all-scheme factsheet PDF (+ passive factsheet if given).
Index of PDFs comes from the allowed host: POST https://bandhanmutual.com/investor/v1/dashboard/cms-call {"type":"FACTSHEET"};
the files are on storage.googleapis.com (coordinator-approved for these factsheet files only).
Usage: extract_bandhan.py [extracted_on YYYY-MM-DD]   (downloads latest 'Factsheet - All Scheme' + passive PDFs, parses, writes JSON)"""
import json, re, subprocess, sys, os, datetime
import pymupdf
K = "/tmp/claude-0/-home-user-github-codedeploy/e1fe745a-69d0-5af6-ae95-41eb1467b62b/scratchpad/kb"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
OUT = f"{K}/factsheets/bandhan"
MONTHS = {m: i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}

def curl(*a): return subprocess.run(["curl", "-sL", "-m", "180", "-A", UA, *a], capture_output=True, text=True).stdout

def latest_urls():
    idx = json.loads(curl("-H", "Content-Type: application/json", "-H", "Origin: https://bandhanmutual.com",
                          "-d", '{"type":"FACTSHEET"}', "https://bandhanmutual.com/investor/v1/dashboard/cms-call"))["data"]
    res = {}
    for p in idx:
        kind = "all" if p["sub_category"] == "Factsheet – All Scheme" else "passive" if p["sub_category"] == "Factsheet – Passive Scheme" else None
        if not kind: continue
        for f in p["acf_fields"]["disclosure_files"]:
            l = f["document_link"]; u = l["url"] if isinstance(l, dict) else l
            fy = int(p["acf_fields"]["financial_year"])
            if kind not in res or (fy, u.split("/")[-3:-1]) > res[kind][0]: res[kind] = ((fy, u.split("/")[-3:-1]), u)
    return {k: v[1] for k, v in res.items()}

def parse_date(s):
    m = re.match(r"(\d{1,2})\s+(\w+)\s+(\d{4})", s.strip())
    return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}" if m else None

def parse_pdf(path):
    d = pymupdf.open(path); out = []
    for i, pg in enumerate(d):
        t = pg.get_text()
        a = t.find("Fund Manager Details"); b = t.find("Minimum Investment", a)
        if a < 0 or b < 0 or "Name of Fund Managers" not in t[a:b]: continue
        blk = t[a:b]
        names_part = blk.split("Name of Fund Managers", 1)[1].split("Total Experience", 1)[0]
        names = [re.sub(r"\s+", " ", x).strip() for x in re.split(r"•", names_part) if x.strip()]
        since_part = re.split(r"Managing\s+Since", blk, maxsplit=1)[1]
        since = [parse_date(re.sub(r"\s+", " ", x)) for x in re.sub(r"\s*\n\s*", " ", since_part).split("/") if x.strip()]
        j = t.find("Type of Scheme")
        pre = [l.strip() for l in t[:j].split("\n")] if j >= 0 else []
        k = len(pre) - 1
        while k >= 0 and not pre[k]: k -= 1
        name_lines = []
        while k >= 0 and not re.match(r"^[-\d.,%()NA/ ]+$|^(Since inception|Benchmark|Returns|Compounded|Annualised|Returns \(%\)|Past Performance is not)", pre[k]) and len(name_lines) < 3 and pre[k].lower() != "(as applicable)":
            name_lines.insert(0, pre[k]); k -= 1
        scheme = re.sub(r"\s+", " ", " ".join(name_lines)).strip()
        scheme = re.sub(r"\s*\(Formerly known as [^)]*\)\s*$", "", scheme)   # Nov 2026 layout prints the old name under the new one
        scheme = re.sub(r"(?<=\w)[£§$^@&¥¢*#]+$|(?<=[a-z])ß+$", "", scheme).strip()   # trailing footnote marks
        mg = []
        for n, s in zip(names, since + [None] * len(names)):
            role = None; r = re.search(r"\(([^)]*)\)\s*$", n)
            if r: role = r.group(1); n = n[:r.start()].strip()
            mg.append({"name": re.sub(r"^(Mr|Ms|Mrs|Dr)\.?\s*", "", n), "since": s, "role": role})
        out.append({"scheme": scheme, "page": i + 1, "managers": mg, "_n_names": len(names), "_n_since": len(since)})
    return out

if __name__ == "__main__":
    urls = latest_urls(); print(urls)
    files = {}
    for k, u in urls.items():
        f = f"{OUT}/{u.split('/')[-1]}"
        if not os.path.exists(f): subprocess.run(["curl", "-sL", "-m", "300", "-A", UA, "-o", f, u], check=True)
        files[k] = (f, u)
    res = []
    for k, (f, u) in files.items():
        for s in parse_pdf(f): s["_file"] = os.path.basename(f); res.append(s)
    print(len(res), "scheme blocks parsed; name/date count mismatches:", [(s["scheme"], s["page"]) for s in res if s["_n_names"] != s["_n_since"]])
    # dedupe: all-scheme factsheet first; the passive factsheet only adds schemes not already there; conflicts reported
    final, seen, conflicts = [], {}, []
    for s in sorted(res, key=lambda x: (0 if "sebi" in x["_file"] else 1, x["page"])):
        key = s["scheme"].lower()
        sig = [(m["name"], m["since"]) for m in s["managers"]]
        if key in seen:
            if [(m["name"], m["since"]) for m in seen[key]["managers"]] != sig: conflicts.append(s["scheme"])
            continue
        seen[key] = s; final.append({"scheme": s["scheme"], "page": s["page"], "file": s["_file"], "managers": s["managers"]})
    ALL = [u for k, u in urls.items() if k == "all"][0]
    ext = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
    doc = {"house": "bandhan", "amc": "Bandhan Mutual Fund",
           "source": {"kind": "factsheet", "url": ALL, "month": "2026-10", "as_on": "2026-10-31", "file": files["all"][0]},
           "extracted_on": ext, "blocked_hosts": ["pnservices.bandhanmutual.com", "cmsnew.bandhanmutual.com"],
           "schemes": final, "notes": "", "spot_check": {"checked": 0, "matched": 0, "mismatches": []}}
    json.dump(doc, open(f"{K}/managers/bandhan.json.new", "w"), indent=1)
    print(len(final), "unique schemes; passive-vs-all conflicts:", conflicts)
