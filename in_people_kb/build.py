#!/usr/bin/env python3
"""Build the India investment-veterans knowledge base and write it to the FOW delta lake.

Layers (bucket fowdeltalake):
  bronze/in/people/research/<run>/<batch>.json   research batches exactly as received
  silver/in/people/profiles/<slug>.json          one cleaned record per person, linked to lake ids
  gold/in/people/...                             read-ready views (index, by_house, by_scheme, tracking, moves)

Usage:
  build.py --raw DIR --out DIR [--verify DIR] [--run 2026-11-29] [--upload]

Reads live lake masters (gold/in/mf/master/*.json, gold/in/mf/holdings/index.json) to link people
to AMFI AMC ids, holdings-house slugs and AMFI scheme codes. Nothing is linked by guesswork:
a fund name that does not match a live AMFI scheme is kept under `unmatched`.
"""
import argparse, collections, datetime, difflib, glob, json, os, re, sys, unicodedata

BUCKET = "fowdeltalake"
SEGMENTS = {"mutual_fund", "pms_aif", "founder_leader", "superinvestor", "fixed_income",
            "insurance_pension", "offshore_india"}
STATUSES = {"active", "retired", "deceased", "unknown"}
LIST_FIELDS = ["aliases", "education", "career", "funds_managed_current", "funds_managed_past",
               "philosophy_points", "known_for", "notable_calls", "books_media", "awards",
               "controversies", "related_people", "uncertain", "sources"]


def s3():
    import boto3
    # The session exports proxy placeholders in the upper-case variables; the real keys are lower-case.
    ak = os.environ.get("aws_access_key_id") or os.environ.get("AWS_ACCESS_KEY_ID")
    sk = os.environ.get("aws_secret_access_key") or os.environ.get("AWS_SECRET_ACCESS_KEY")
    return boto3.Session(aws_access_key_id=ak, aws_secret_access_key=sk,
                         region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-south-1")).client("s3")


def slugify(name):
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t)).strip()


def scheme_key(name):
    """Normalise a scheme name for matching: drop plan/option words and filler."""
    # "(Formerly Known as ...)", "(erstwhile ...)", "(FOF)", "(ULIS)": AMFI and the fund houses each add these freely
    # A segregated portfolio "(Segregated - 06032020)" is a different scheme from its parent and keeps its label.
    t = norm(re.sub(r"(?i)\((?![^)]*segregated\s*-?\s*\d)[^)]*\)", " ", name or ""))
    t = re.sub(r"\bexchange traded funds?\b", "etf", t)
    t = re.sub(r"\b(direct|regular|plan|growth|option|idcw|dividend|the|scheme|an open ended.*)\b", " ", t)
    t = re.sub(r"\bprudential\b", "pru", t)
    t = re.sub(r"\b(mutual fund|mf)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------- lake masters
def load_masters(client):
    def get(key):
        return json.loads(client.get_object(Bucket=BUCKET, Key=key)["Body"].read())
    amcs = get("gold/in/mf/master/amcs.json")
    schemes = get("gold/in/mf/master/schemes.json")
    houses = get("gold/in/mf/holdings/index.json")["houses"]
    cols = {k: i for i, k in enumerate(schemes["cols"])}
    newest = max(r[cols["last_seen"]] for r in schemes["rows"])
    cutoff = (datetime.date.fromisoformat(newest) - datetime.timedelta(days=10)).isoformat()
    live = [r for r in schemes["rows"] if r[cols["last_seen"]] >= cutoff]
    house_by_amc = {h["amc"].lower(): h["house"] for h in houses}
    amc_rows = []
    for a in amcs:
        if not a.get("live"):
            continue
        short = norm(re.sub(r"(?i)\bmutual fund\b|\(idf\)", "", a["name"]))
        amc_rows.append({"id": a["id"], "name": a["name"], "short": short,
                         "house": house_by_amc.get(a["name"].lower())})
    by_amc = collections.defaultdict(dict)     # amc name -> scheme_key -> {name, codes{plan: code}}
    for r in live:
        if r[cols["opt"]] not in ("growth", "other"):      # "other" carries ETFs, which have no growth option
            continue
        e = by_amc[r[cols["amc"]]].setdefault(scheme_key(r[cols["name"]]),
                                              {"name": r[cols["name"]], "category": r[cols["category"]], "codes": {}})
        e["codes"].setdefault(r[cols["plan"]] or "none", r[cols["code"]])
    for r in live:          # a fund that has ONLY payout options (some ETFs, some dividend yield funds) still has codes
        if r[cols["opt"]] in ("growth", "other"):
            continue
        t = by_amc[r[cols["amc"]]]
        k = scheme_key(r[cols["name"]])
        if k not in t or t[k].get("payout_only"):
            e = t.setdefault(k, {"name": r[cols["name"]], "category": r[cols["category"]], "codes": {}, "payout_only": True})
            e["codes"].setdefault(r[cols["plan"]] or "none", r[cols["code"]])
    every = collections.defaultdict(lambda: collections.defaultdict(list))   # amc -> scheme_key -> every live code
    for r in live:
        every[r[cols["amc"]]][scheme_key(r[cols["name"]])].append(r[cols["code"]])
    born = {}                                    # (amc, scheme_key) -> the day AMFI first carried any of its codes
    for r in live:
        k = (r[cols["amc"]], scheme_key(r[cols["name"]]))
        if r[cols["first_seen"]] and (k not in born or r[cols["first_seen"]] < born[k]):
            born[k] = r[cols["first_seen"]]
    return {"amcs": amc_rows, "schemes": by_amc, "schemes_as_of": newest, "all_codes": every, "born": born}


AMC_ALIASES = {  # how organisations are commonly written -> AMFI AMC short name
    "icici pru": "icici prudential", "absl": "aditya birla sun life", "birla sun life": "aditya birla sun life",
    "kotak": "kotak mahindra", "nippon": "nippon india", "nippon life india": "nippon india",
    "reliance nippon": "nippon india", "franklin": "franklin templeton", "mirae": "mirae asset",
    "motilal oswal": "motilal oswal", "ppfas": "ppfas", "parag parikh": "ppfas", "whiteoak": "whiteoak capital",
    "white oak": "whiteoak capital", "zerodha": "zerodha case", "pgim": "pgim india", "jm": "jm financial",
    "bajaj finserv": "bajaj finserv", "wealth company": "the wealth company", "baroda bnp": "baroda bnp paribas",
    "canara robeco": "canara robeco", "boi": "bank of india", "jio blackrock": "jio blackrock",
    "360 one": "360 one", "jioblackrock": "jio blackrock", "invesco": "invesco", "hsbc": "hsbc", "uti": "uti", "sbi": "sbi", "hdfc": "hdfc",
    "dsp": "dsp", "axis": "axis", "tata": "tata", "quant": "quant", "edelweiss": "edelweiss", "bandhan": "bandhan",
}
# Organisation words that mean "not the mutual fund arm" even when the brand matches.
NOT_MF = re.compile(r"\b(life|insurance|pension|bank|securities|capital markets|pms|aif|alternat|wealth management|"
                    r"broking|institutional equities|private equity|general|ergo|amc pms)\b")


def match_amc(org, masters, vehicle_is_mf=False):
    if re.search(r"(?i)\b(until|formerly|resigned|left)\b", org or ""):
        return None                               # a role that has ended is not a current link
    if re.search(r"(?i)\b(acquired by|being acquired)\b", org or ""):
        org = re.split(r"[(/;]", org)[0]          # "X (being acquired by Y)" is still X
    n = norm(org)
    if not n:
        return None
    if NOT_MF.search(n) and not vehicle_is_mf and "mutual fund" not in n and "asset management" not in n \
            and " amc" not in " " + n:
        return None
    best = None
    for a in masters["amcs"]:
        keys = {a["short"]} | {k for k, v in AMC_ALIASES.items() if v == a["short"]}
        for k in keys:
            if re.search(r"(^|\s)" + re.escape(k) + r"(\s|$)", n):
                if best is None or len(k) > best[0]:
                    best = (len(k), a)
    looks_mf = vehicle_is_mf or re.search(r"\b(mutual fund|mf|amc|asset management|asset managers|fund house)\b", n)
    return best[1] if best and looks_mf else None


ORG_NOISE = re.compile(r"\b(ltd|limited|pvt|private|llp|inc|plc|pte|company|co|corporation|corp|asset management|"
                       r"asset managers|asset manager|investment managers|investment management|amc|mutual funds?|mf|"
                       r"funds management|group|india|the)\b")


def org_key(name):
    """One key for one firm however a record writes it: 'WhiteOak Capital Asset Management Ltd', 'WhiteOak Capital
    (India)' and 'WhiteOak Capital' are all 'whiteoak-capital'. Words that say what kind of firm it is ARE kept
    ('bank', 'life', 'securities', 'capital'), so HDFC Bank is not HDFC Asset Management. Empty for a non-name."""
    t = re.sub(r"\([^)]*\)", " ", name or "")
    t = re.split(r"\s+/\s+|;|\s+-\s+then\b", t)[0]            # "A / B" and "A; B": the first firm named
    t = ORG_NOISE.sub(" ", norm(t))
    t = re.sub(r"\s+", " ", t).strip()
    return "" if t in ("", "unknown", "not found", "none", "family", "own account", "independent", "self") else t.replace(" ", "-")


def match_scheme(fund_name, amc, masters):
    table = masters["schemes"].get(amc["name"], {})
    k = scheme_key(fund_name)
    if k in table:
        return table[k], "exact"
    # tolerate a missing/extra house prefix, nothing looser
    for cand in (k, amc["short"] + " " + k):
        close = difflib.get_close_matches(cand, table.keys(), n=1, cutoff=0.93)
        if close:
            return table[close[0]], "close"
    return None, None


# ---------------------------------------------------------------- cleaning
def clean(rec, batch):
    issues = []
    r = dict(rec)
    r["name"] = (r.get("name") or "").strip()
    r["slug"] = slugify(r.get("slug") or r["name"])
    for f in LIST_FIELDS:
        v = r.get(f)
        r[f] = v if isinstance(v, list) else ([] if v in (None, "") else [v])
    if r.get("segment") not in SEGMENTS:
        issues.append(f"segment '{r.get('segment')}' not in schema"); r["segment"] = "mutual_fund"
    if r.get("status") not in STATUSES:
        issues.append(f"status '{r.get('status')}' not in schema"); r["status"] = "unknown"
    cur = r.get("current")
    r["current"] = cur if isinstance(cur, dict) else {}
    pt = r.get("portfolio_tracking")
    r["portfolio_tracking"] = pt if isinstance(pt, dict) else {"method": "none", "names_in_filings": [], "notes": ""}
    r["sources"] = [s for s in r["sources"] if isinstance(s, dict) and str(s.get("url", "")).startswith("http")]
    if not r["sources"]:
        issues.append("no source urls")
    if r["status"] == "active":
        if not r["current"].get("organisation"):
            issues.append("active but no current organisation")
        seen = str(r["current"].get("verified_from_source_dated") or "")
        if not seen.startswith("2026"):
            issues.append(f"current role last confirmed by a source dated '{seen or 'unknown'}', not 2026")
    if r.get("confidence") not in ("high", "medium", "low"):
        r["confidence"] = "medium"
    ph = r.get("photo")
    if not (isinstance(ph, dict) and str(ph.get("url", "")).startswith("https://")):
        r.pop("photo", None)
    # Biography batches: look again when the house's fund document is next updated, unless a fund house document
    # already states the biography. A batch may set the flag itself; otherwise it follows from confidence.
    if str(batch).startswith("bios_") and not isinstance(r.get("bio_recheck"), dict):
        high = r.get("confidence") == "high"
        r["bio_recheck"] = {"needed": not high, "basis": "fund_house_document" if high else "third_party",
                            "checked_against": str(r["current"].get("verified_from_source_dated") or "")[:7] or None}
    r["_batches"] = [batch]
    r["_issues"] = issues
    return r


def merge(a, b):
    """Same person from two batches: keep the richer record as base, union the lists."""
    base, other = (a, b) if len(json.dumps(a)) >= len(json.dumps(b)) else (b, a)
    out = dict(base)
    for f in LIST_FIELDS:
        seen, merged = set(), []
        for item in base[f] + other[f]:
            key = json.dumps(item, sort_keys=True) if not isinstance(item, dict) else \
                norm(str(item.get("url") or item.get("name") or item.get("what") or
                         (str(item.get("organisation")) + str(item.get("from")))))
            if key not in seen:
                seen.add(key); merged.append(item)
        out[f] = merged if f != "career" else base[f]        # do not interleave two career timelines
    for f, v in other.items():
        if out.get(f) in (None, "", [], {}) and v not in (None, "", [], {}):
            out[f] = v
    if base["current"].get("organisation") and other["current"].get("organisation") and \
            norm(base["current"]["organisation"]) != norm(other["current"]["organisation"]):
        out["_issues"] = base["_issues"] + [
            f"batches disagree on current organisation: '{base['current']['organisation']}' vs "
            f"'{other['current']['organisation']}'"]
    out["_batches"] = sorted(set(a["_batches"] + b["_batches"]))
    return out


def apply_verification(people, verify_dir):
    """Verifier files: {"checks":[{"slug","verdict":"confirmed|corrected|unverifiable","patch":{...},"notes","sources":[...]}]}"""
    n = 0
    for path in sorted(glob.glob(os.path.join(verify_dir, "*.json"))):
        for c in json.load(open(path)).get("checks", []):
            p = people.get(slugify(c.get("slug", "")))
            if not p:
                continue
            n += 1
            if os.path.basename(path).startswith("d") and c.get("verdict") == "unverifiable":
                continue
            for k, v in (c.get("patch") or {}).items():
                if k in ("current", "portfolio_tracking", "house_aum") and isinstance(v, dict):
                    p[k] = {**(p.get(k) or {}), **v}
                elif k != "slug":
                    p[k] = v
            for s in c.get("sources") or []:
                if isinstance(s, dict) and str(s.get("url", "")).startswith("http") and \
                        s["url"] not in {x["url"] for x in p["sources"]}:
                    p["sources"].append(s)
            # v*.json = independent re-check of the record's claims; d*.json = enrichment from one source site.
            kind = "recheck" if os.path.basename(path).startswith("v") else "source_pass"
            if kind == "source_pass" and c.get("verdict") == "unverifiable":
                continue                                   # "this site has no page" says nothing about the record
            p.setdefault("checks", []).append({"kind": kind, "file": os.path.basename(path),
                                               "verdict": c.get("verdict"), "notes": c.get("notes", ""),
                                               "checked_on": c.get("checked_on") or datetime.date.today().isoformat()})
            if kind == "recheck":
                p["verification"] = p["checks"][-1]
                if c.get("verdict") in ("confirmed", "corrected"):
                    p["_issues"] = [i for i in p["_issues"] if "not 2026" not in i and "disagree" not in i]
                if c.get("verdict") == "unverifiable":
                    p["confidence"] = "low"
    return n


def link(p, masters):
    """Attach lake ids. Only mutual-fund vehicles are linked to AMFI scheme codes."""
    links = {"amc_id": None, "house": None, "schemes": [], "unmatched": [], "past_amc_ids": []}
    funds = [f for f in p["funds_managed_current"] if isinstance(f, dict)]
    has_mf = any(f.get("vehicle") == "mutual_fund" for f in funds)
    cur_org = p["current"].get("organisation") or ""
    amc = match_amc(cur_org, masters, vehicle_is_mf=has_mf or p["current"].get("org_type") == "amc") \
        if p["status"] == "active" else None
    if amc:
        links["amc_id"], links["house"] = amc["id"], amc["house"]
        for f in funds:
            if f.get("vehicle") != "mutual_fund" or not f.get("name"):
                continue
            sch, how = match_scheme(f["name"], amc, masters)
            if sch:
                links["schemes"].append({"name": sch["name"], "category": sch["category"], "codes": sch["codes"],
                                         "as_written": f["name"], "match": how, "since": f.get("since")})
            else:
                links["unmatched"].append(f["name"])
    else:
        links["unmatched"] = [f["name"] for f in funds if f.get("vehicle") == "mutual_fund" and f.get("name")]
    seen = set()
    for c in p["career"]:
        if not isinstance(c, dict):
            continue
        a = match_amc(c.get("organisation") or "", masters)
        if a and a["id"] != links["amc_id"] and a["id"] not in seen:
            seen.add(a["id"]); links["past_amc_ids"].append(a["id"])
    p["lake_links"] = links
    # every firm named on the record gets a key, so the page can link it to the people who work or worked there
    def firm(name):         # a fund house keeps ONE key whether it is written as the AMC, the trust or the brand
        a = match_amc(name, masters)
        return a["short"].replace(" ", "-") if a else org_key(name)
    if p["current"].get("organisation"):
        p["current"]["org_key"] = (amc["short"].replace(" ", "-") if amc else firm(p["current"]["organisation"]))
    for c in p["career"]:
        if isinstance(c, dict) and c.get("organisation"):
            c["org_key"] = firm(c["organisation"])


# ---------------------------------------------------------------- build
# ---------------------------------------------------------------- factsheet managers
TITLES = re.compile(r"^(mr|ms|mrs|dr|shri|smt)\.?\s+", re.I)


def person_key(name):
    """('srinivasan', ['r']) from 'Mr. R. Srinivasan' — last name plus the given-name tokens."""
    t = norm(TITLES.sub("", (name or "").strip()))
    t = re.sub(r"\b(cfa|ca|frm|phd)\b", " ", t).split()
    return (t[-1], t[:-1]) if t else ("", [])


def same_person(a, b):
    """Same surname and compatible given names: equal, or one is the initial of the other ('r' ~ 'rama')."""
    (la, ga), (lb, gb) = person_key(a), person_key(b)
    if not la or la != lb or not ga or not gb:
        return False
    x, y = ga[0], gb[0]
    return x == y or (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y))


def managers(mgr_dir, people, masters, run):
    """Read per-house factsheet extractions ({house, amc, source, schemes:[{scheme, managers:[{name, since, role}]}]}),
    match schemes to AMFI codes, write gold/in/mf/managers/, and attach schemes to the people in the register."""
    out, houses, by_scheme, roster = {}, [], {}, collections.defaultdict(lambda: {"schemes": []})
    amc_by_house = {a["house"]: a for a in masters["amcs"] if a["house"]}
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    for path in sorted(glob.glob(os.path.join(mgr_dir, "*.json"))):
        if os.path.basename(path).startswith("_"):
            continue
        doc = json.load(open(path))
        house, amc = doc.get("house"), amc_by_house.get(doc.get("house"))
        if not amc:                 # a fund house the holdings pipeline does not read: find it by its AMFI name
            amc = next((dict(a, house=house) for a in masters["amcs"] if not a["house"] and
                        norm(a["name"]) == norm(doc.get("amc") or "")), None)
        if not amc or not house or not isinstance(doc.get("schemes"), list):
            continue
        src = doc.get("source") or {}
        out[f"bronze/in/mf/managers/{src.get('month') or run[:7]}/{house}.json"] = doc
        rows, matched = [], 0
        for sc in doc["schemes"]:
            mgrs = [m for m in sc.get("managers") or [] if isinstance(m, dict) and m.get("name")]
            if not sc.get("scheme") or not mgrs:
                continue
            hit, how = (match_scheme(sc["amfi_name"], amc, masters)[0], "named") if sc.get("amfi_name") else (None, None)
            if not hit:                       # no hand-set AMFI name, or it no longer exists: match on the printed name
                hit, how = match_scheme(sc["scheme"], amc, masters)
            if not hit:                       # "X Fund (Erstwhile known as Y Fund)" -> "X Fund"
                bare = re.sub(r"\s*\([^)]*\)", "", sc["scheme"]).strip()
                if bare and bare != sc["scheme"]:
                    hit, how = match_scheme(bare, amc, masters)
            row = {"scheme": hit["name"] if hit else sc["scheme"], "as_printed": sc["scheme"],
                   "category": hit["category"] if hit else None, "codes": hit["codes"] if hit else {},
                   "match": how, "managers": mgrs}
            rows.append(row); matched += bool(hit)
            for plan, code in row["codes"].items():
                by_scheme[str(code)] = {"scheme": row["scheme"], "plan": plan, "house": house, "amc_id": amc["id"],
                                        "managers": mgrs, "as_on": src.get("as_on")}
            for m in mgrs:
                r = roster[(house, norm(TITLES.sub("", m["name"])))]
                r.update(name=TITLES.sub("", m["name"]).strip(), house=house, amc_id=amc["id"])
                r["schemes"].append({"scheme": row["scheme"], "codes": row["codes"], "category": row["category"],
                                     "since": m.get("since"), "role": m.get("role"), "match": how})
        if not rows:
            continue                               # house attempted but nothing readable; see its bronze file
        houses.append({"house": house, "amc": amc["name"], "amc_id": amc["id"], "source": src,
                       "schemes": len(rows), "matched_to_amfi": matched,
                       "unmatched": [r["as_printed"] for r in rows if not r["codes"]],
                       "managers": len({k for k in roster if k[0] == house}),
                       "spot_check": doc.get("spot_check"), "notes": doc.get("notes"),
                       "blocked_hosts": doc.get("blocked_hosts") or []})
        out[f"gold/in/mf/managers/by_house/{house}.json"] = {"generated": now, **houses[-1], "rows": rows}
    if not houses:
        return {}
    # attach to people already in the register: same house, same person
    for r in roster.values():
        cands = [p for p in people.values() if p["lake_links"]["amc_id"] == r["amc_id"] and
                 any(same_person(n, r["name"]) for n in [p["name"]] + [a for a in p["aliases"] if isinstance(a, str)])]
        if not cands:
            # Named in a factsheet, in nobody's research: an entry holding only what the factsheet says, so every
            # manager has a page. A biography batch replaces it as soon as one names this person at this house.
            h = next(x for x in houses if x["house"] == r["house"])
            src = h.get("source") or {}
            slug = slugify(r["name"])
            if slug in people:
                slug = slugify(r["name"] + "-" + r["house"])
            n = len(r["schemes"])
            stub = clean({"name": r["name"], "slug": slug, "segment": "mutual_fund", "status": "active",
                          "current": {"role": "Fund manager", "organisation": h["amc"], "org_type": "amc", "since": None,
                                      "verified_from_source_dated": src.get("as_on")},
                          "summary": f"Named as a fund manager on {n} scheme{'' if n == 1 else 's'} of {h['amc']} in its "
                                     f"{'factsheet' if src.get('kind') == 'factsheet' else 'website'} dated {src.get('as_on')}.",
                          "factsheet_only": True, "confidence": "medium",
                          "bio_recheck": {"needed": True, "basis": "none", "checked_against": src.get("month")},
                          "uncertain": ["No biography has been researched for this person yet."],
                          "portfolio_tracking": {"method": "mf_monthly_disclosure", "names_in_filings": [], "notes": ""},
                          "sources": [{"url": str(src.get("url") or "").split(" ")[0], "title": h["amc"] + " factsheet",
                                       "date": src.get("as_on"), "supports": "named as fund manager on the schemes listed"}]},
                         "factsheet_roster")
            stub["lake_links"] = {"amc_id": r["amc_id"], "house": r["house"], "schemes": [], "unmatched": [], "past_amc_ids": []}
            stub["current"]["org_key"] = next((x["short"] for x in masters["amcs"] if x["id"] == r["amc_id"]), "").replace(" ", "-")
            stub["researched_on"] = run
            people[slug] = stub
            cands = [stub]
        r["slug"] = cands[0]["slug"] if len(cands) == 1 else None
        if len(cands) != 1:
            continue
        p = cands[0]
        src = next(h["source"] for h in houses if h["house"] == r["house"])
        p["lake_links"]["schemes"] = [{"name": x["scheme"], "category": x["category"], "codes": x["codes"],
                                       "as_written": x["scheme"], "match": x["match"], "since": x["since"],
                                       "role": x["role"]} for x in r["schemes"]]
        p["lake_links"]["unmatched"] = []
        p["lake_links"]["schemes_source"] = {"kind": "amc_factsheet", "month": src.get("month"),
                                             "as_on": src.get("as_on"), "url": src.get("url")}
        p["funds_managed_current"] = [{"name": x["scheme"], "vehicle": "mutual_fund", "since": x["since"],
                                       "aum_cr": None, "aum_as_on": None, "co_managers": [], "role": x["role"]}
                                      for x in r["schemes"]] + \
            [f for f in p["funds_managed_current"] if isinstance(f, dict) and f.get("vehicle") not in (None, "mutual_fund")]
        if p["portfolio_tracking"].get("method") in (None, "none"):
            p["portfolio_tracking"]["method"] = "mf_monthly_disclosure"
    done = {h["house"] for h in houses}
    for p in people.values():       # in the register at a covered house, but not named in its factsheet
        L = p["lake_links"]
        if L["house"] in done and not L.get("schemes_source"):
            L["not_in_factsheet"] = True
            L["schemes"], L["unmatched"] = [], []
    people_rows = sorted(({**r, "scheme_count": len(r["schemes"])} for r in roster.values()),
                         key=lambda r: (r["house"], -len(r["schemes"]), r["name"]))
    out["gold/in/mf/managers/by_scheme.json"] = {"generated": now, "note": "AMFI scheme code -> fund managers named in "
                                                 "the AMC's own monthly factsheet.", "schemes": by_scheme}
    out["gold/in/mf/managers/roster.json"] = {"generated": now, "note": "Every manager named in a covered factsheet. "
                                              "slug links to gold/in/people/profiles/<slug>.json when the person is in "
                                              "the register.", "managers": people_rows}
    out["gold/in/mf/managers/index.json"] = {
        "generated": now, "summary": {"houses": len(houses), "schemes": sum(h["schemes"] for h in houses),
                                      "matched_to_amfi": sum(h["matched_to_amfi"] for h in houses),
                                      "scheme_codes": len(by_scheme), "managers": len(roster),
                                      "managers_in_register": sum(1 for r in roster.values() if r["slug"]),
                                      "with_a_biography": sum(1 for r in roster.values() if r["slug"] and
                                                              not people[r["slug"]].get("factsheet_only"))},
        "houses": houses}
    return out


NOT_EQUITY_ROLE = re.compile(r"(?i)overseas|foreign|debt|fixed income|commodit|etcd|gold|silver")


PASSIVE = re.compile(r"(?i)\b(index|etf|exchange traded|nifty|sensex|bse|arbitrage|fund of funds?|fof)\b")


def month_changes(m, latest, before, equity):
    """What a manager's funds bought and sold between two month-end statements, in SHARES, so a price move is not
    read as a trade. Only funds where a decision was made and the same person was there for both statements:
      - active funds only: an index fund, ETF, fund of funds or arbitrage book trades because of flows or hedges
      - the manager's start date on the fund is known and is not after the earlier month
      - not a fund where they are named for the overseas, debt or commodity part
    A share count that moved by a whole multiple while the value barely moved is a split or bonus, and is skipped.
    Co-managed funds count in full, as everywhere else. Returns None when nothing can be compared."""
    cur, prev, used, left, pair = {}, {}, [], collections.Counter(), collections.Counter()
    for sc in m["schemes"]:
        a, b = latest.get(sc.get("holdings_code")), before.get(sc.get("holdings_code"))
        if not a or NOT_EQUITY_ROLE.search(sc.get("role") or "") or not equity(a):
            continue
        if PASSIVE.search(sc["scheme"]) or PASSIVE.search(sc.get("category") or ""):
            left["index, ETF, fund of funds or arbitrage"] += 1; continue
        if not b:
            left["no statement for the month before"] += 1; continue
        if not sc.get("since"):
            left["start date on the fund not known"] += 1; continue
        if sc["since"][:7] > b["month"]:
            left["joined the fund after the earlier month"] += 1; continue
        pair[(a["month"], b["month"])] += 1
        used.append((sc, a, b))
    if not used:                # nothing to compare: say why, so the page can, instead of showing nothing
        return {"month": None, "previous_month": None, "schemes": 0, "left_out": dict(left), "bought_cr": 0, "sold_cr": 0,
                "new": [], "exited": [], "added": [], "reduced": []} if left else None
    months = pair.most_common(1)[0][0]
    names = {}
    for sc, a, b in used:
        if (a["month"], b["month"]) != months:
            left["statement for a different month"] += 1; continue
        for book, doc in ((cur, a), (prev, b)):
            for h in equity(doc):
                e = book.setdefault(h["isin"], [0.0, 0.0])
                e[0] += h.get("qty") or 0; e[1] += h["mv"]
                names[h["isin"]] = (re.sub(r"[\s*#@$^]+$", "", h["name"]), h["industry"])   # drop footnote marks
    rows = {"new": [], "exited": [], "added": [], "reduced": []}
    for isin in set(cur) | set(prev):
        (q1, v1), (q0, v0) = cur.get(isin, (0.0, 0.0)), prev.get(isin, (0.0, 0.0))
        if not q1 and not q0:
            continue
        if q0 and q1:
            ratio = q1 / q0
            whole = any(abs(ratio - k) < 0.02 * k or abs(ratio - 1 / k) < 0.02 / k for k in (2, 3, 4, 5, 10))
            if whole and v0 and abs(v1 / v0 - 1) < 0.25:
                continue                                    # a split or bonus, not a trade
            if abs(ratio - 1) < 0.01:
                continue                                    # unchanged
        price = (v1 / q1) if q1 else (v0 / q0)
        value = (q1 - q0) * price
        row = {"name": names[isin][0], "isin": isin, "industry": names[isin][1],
               "shares_before": round(q0), "shares_now": round(q1), "value_cr": round(abs(value) / 1e7, 1),
               "pct_change": None if not q0 or not q1 else round(100 * (q1 / q0 - 1), 1)}
        rows["new" if not q0 else "exited" if not q1 else "added" if q1 > q0 else "reduced"].append(row)
    # A company whose ISIN changed (a merger, a face-value change) leaves under one ISIN and arrives under another.
    # That is not a sale and a purchase: drop both sides when the names agree.
    nm = lambda r: norm(re.sub(r"(?i)\b(ltd|limited)\b\.?", "", r["name"]))
    twice = {nm(r) for r in rows["new"]} & {nm(r) for r in rows["exited"]}
    rows["new"] = [r for r in rows["new"] if nm(r) not in twice]
    rows["exited"] = [r for r in rows["exited"] if nm(r) not in twice]
    for k in rows:              # one line per company: two share classes or codes of one name are one decision
        merged = {}
        for r in rows[k]:
            e = merged.get(nm(r))
            if not e:
                merged[nm(r)] = dict(r)
            else:
                for f in ("shares_before", "shares_now"):
                    e[f] += r[f]
                e["value_cr"] = round(e["value_cr"] + r["value_cr"], 1)
                e["pct_change"] = None if not e["shares_before"] or not e["shares_now"] else \
                    round(100 * (e["shares_now"] / e["shares_before"] - 1), 1)
        rows[k] = list(merged.values())
    for k in rows:
        rows[k].sort(key=lambda r: -r["value_cr"])
    done = sum(1 for sc, a, b in used if (a["month"], b["month"]) == months)
    return {"month": months[0], "previous_month": months[1], "schemes": done, "left_out": dict(left),
            "bought_cr": round(sum(r["value_cr"] for r in rows["new"] + rows["added"]), 1),
            "sold_cr": round(sum(r["value_cr"] for r in rows["exited"] + rows["reduced"]), 1),
            "note": "Shares bought and sold between two month-end statements, valued at the later month's price. "
                    "Active funds only, and only funds the manager was on for both statements.", **rows}


def portfolios(client, mgr, cache_dir):
    """Combined equity book per manager: sum the lake's latest holdings over every scheme they are named on.
    A co-managed scheme counts in full for each of its managers, so books overlap and do not add up to the house."""
    from concurrent.futures import ThreadPoolExecutor
    roster = (mgr.get("gold/in/mf/managers/roster.json") or {}).get("managers") or []
    if not roster:
        return {}
    have, token = set(), None
    while True:
        kw = dict(Bucket=BUCKET, Prefix="gold/in/mf/holdings/latest/", MaxKeys=1000)
        if token:
            kw["ContinuationToken"] = token
        r = client.list_objects_v2(**kw)
        have |= {o["Key"].rsplit("/", 1)[1][:-5] for o in r.get("Contents", [])}
        token = r.get("NextContinuationToken")
        if not token:
            break
    need = {}
    for m in roster:
        for sc in m["schemes"]:
            code = next((str(c) for c in sc["codes"].values() if str(c) in have), None)
            sc["holdings_code"] = code
            if code:
                need[code] = None
    os.makedirs(cache_dir, exist_ok=True)

    def get(code):
        path = os.path.join(cache_dir, code + ".json")
        if not os.path.exists(path):
            body = client.get_object(Bucket=BUCKET, Key=f"gold/in/mf/holdings/latest/{code}.json")["Body"].read()
            open(path, "wb").write(body)
        return code, json.load(open(path))
    with ThreadPoolExecutor(12) as pool:
        need = dict(pool.map(get, list(need)))

    # The month before each fund's latest statement, for month-on-month changes. Missing is normal (a new fund,
    # or a fund house read for the first time) and is cached as missing so the next build does not ask again.
    def prev_month(m):
        y, mo = int(m[:4]), int(m[5:7])
        return f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"

    def get_prev(code):
        doc = need.get(code) or {}
        if not doc.get("month"):
            return code, None
        pm = prev_month(doc["month"])
        path = os.path.join(cache_dir, f"{code}.{pm}.json")
        if not os.path.exists(path):
            try:
                body = client.get_object(Bucket=BUCKET, Key=f"gold/in/mf/holdings/history/{code}/{pm}.json")["Body"].read()
            except Exception:
                body = b"null"
            open(path, "wb").write(body)
        return code, json.load(open(path))
    with ThreadPoolExecutor(12) as pool:
        before = dict(pool.map(get_prev, list(need)))
    equity = lambda doc: [h for h in (doc or {}).get("holdings", []) if str(h.get("isin") or "").startswith("INE")
                          and h.get("mv") and h.get("industry")]
    out, now = {}, datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    for m in roster:
        book, total, used, months = {}, 0.0, [], set()
        for sc in m["schemes"]:
            doc = need.get(sc.get("holdings_code"))
            if not doc or NOT_EQUITY_ROLE.search(sc.get("role") or ""):
                continue                    # named only for the overseas / debt / commodity part of the scheme
            eq = [h for h in doc.get("holdings", []) if str(h.get("isin") or "").startswith("INE") and h.get("mv")
                  and h.get("industry")]                      # listed shares; debt rows carry no industry
            if not eq:
                continue
            mv = sum(h["mv"] for h in eq)
            used.append({"scheme": sc["scheme"], "code": int(sc["holdings_code"]), "equity_cr": round(mv / 1e7, 1),
                         "as_on": doc.get("as_on")})
            months.add(doc.get("as_on")); total += mv
            for h in eq:
                b = book.setdefault(h["isin"], {"isin": h["isin"], "name": h["name"], "industry": h["industry"],
                                                "mv": 0.0, "schemes": 0})
                b["mv"] += h["mv"]; b["schemes"] += 1
        if not used or total <= 0:
            continue
        rows = sorted(book.values(), key=lambda b: -b["mv"])
        ind = collections.Counter()
        for b in rows:
            ind[b["industry"]] += b["mv"]
        key = m.get("slug") or slugify(m["house"] + "-" + m["name"])
        changes = month_changes(m, need, before, equity)
        m["portfolio"] = {"key": key, "equity_cr": round(total / 1e7, 1), "stocks": len(rows), "schemes": len(used),
                          "as_on": max(x for x in months if x),
                          "top": [{"name": b["name"], "isin": b["isin"], "pct": round(100 * b["mv"] / total, 2),
                                   "value_cr": round(b["mv"] / 1e7, 1), "schemes": b["schemes"]} for b in rows[:12]],
                          "industries": [{"industry": k, "pct": round(100 * v / total, 1)} for k, v in ind.most_common(6)]}
        if changes:
            m["portfolio"]["changes"] = {**{k: changes[k] for k in ("month", "previous_month", "schemes", "left_out",
                                                                     "bought_cr", "sold_cr")},
                                         **{k: changes[k][:6] for k in ("new", "exited", "added", "reduced")},
                                         "counts": {k: len(changes[k]) for k in ("new", "exited", "added", "reduced")}}
        out[f"gold/in/mf/managers/portfolio/{key}.json"] = {
            "generated": now, "manager": m["name"], "house": m["house"], "slug": m.get("slug"),
            "note": "Listed-equity holdings summed over every scheme this person is named on in the factsheet. "
                    "Co-managed schemes are counted in full, so this is the book they are associated with, not sole control.",
            "equity_cr": round(total / 1e7, 1), "as_on": m["portfolio"]["as_on"], "schemes": used,
            "holdings": [{"name": b["name"], "isin": b["isin"], "industry": b["industry"],
                          "pct": round(100 * b["mv"] / total, 2), "value_cr": round(b["mv"] / 1e7, 1),
                          "schemes": b["schemes"]} for b in rows],
            "changes": changes}
    mgr["gold/in/mf/managers/roster.json"]["managers"] = roster
    return out


def mf_pages(mgr, masters, people=None):
    """Small read-ready files for the Mutual Fund pages (/in/mf/ and the stock page):
      scheme/<code>.json  who runs one fund - written for EVERY live code of the scheme (each plan and option),
                          because a scheme page can be opened on any of them
      house/<amc_id>.json the team at one fund house, keyed the way /in/mf/house.html?id= is
      lookup.json         code -> managers for every covered scheme, for the finder, compare and the stock page"""
    roster = (mgr.get("gold/in/mf/managers/roster.json") or {}).get("managers") or []
    houses = (mgr.get("gold/in/mf/managers/index.json") or {}).get("houses") or []
    if not roster:
        return {}
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    register = people or {}
    out, people, index = {}, [], {}
    for m in roster:
        m["key"] = m.get("slug") or slugify(m["house"] + "-" + m["name"])
        index[(m["house"], norm(m["name"]))] = len(people)      # the roster's own key: spelling variants are one person
        face = ((register.get(m.get("slug")) or {}).get("photo") or {}).get("path")
        people.append({"n": m["name"], "h": m["amc_id"], "s": m.get("slug"), "k": m["key"], "c": len(m["schemes"]),
                       **({"p": face} if face else {})})
    lookup = {}
    for h in houses:
        doc = mgr.get(f"gold/in/mf/managers/by_house/{h['house']}.json") or {}
        src, amc_name = h.get("source") or {}, h["amc"]
        as_on = src.get("as_on")
        cutoff = None
        if as_on:
            d = datetime.date.fromisoformat(as_on)
            cutoff = d.replace(year=d.year - 1).isoformat()[:7]       # "in the last 12 months", to the month
        team = collections.OrderedDict()
        for row in doc.get("rows", []):
            if not row.get("codes"):
                continue
            codes = masters["all_codes"].get(amc_name, {}).get(scheme_key(row["scheme"])) or list(row["codes"].values())
            ms, sinces = [], []
            # A fund younger than a year has only new managers; that is a launch, not a change of hands.
            born = masters["born"].get((amc_name, scheme_key(row["scheme"])))
            young = bool(born and cutoff and born[:7] > cutoff)
            for x in row["managers"]:
                nm = TITLES.sub("", x["name"]).strip()
                i = index.get((h["house"], norm(nm)))
                if i is None:
                    continue
                nm = people[i]["n"]
                since = x.get("since")
                if since:
                    sinces.append(since)
                ms.append({"name": nm, "slug": people[i]["s"], "key": people[i]["k"], "since": since,
                           "role": x.get("role"), "schemes": people[i]["c"],
                           **({"photo": people[i]["p"]} if people[i].get("p") else {}),
                           "joined_in_last_12m": bool(since and cutoff and since[:7] > cutoff and not young)})
                team.setdefault(i, []).append({"scheme": row["scheme"], "code": row["codes"].get("regular") or
                                               row["codes"].get("direct") or row["codes"].get("none"),
                                               "since": since, "role": x.get("role")})
            if not ms:
                continue
            body = {"scheme": row["scheme"], "amc_id": h["amc_id"], "amc": amc_name,
                    "as_on": as_on, "source": {"kind": src.get("kind"), "url": src.get("url"), "month": src.get("month")},
                    "managers": ms, "newest_since": max(sinces) if sinces else None, "fund_first_seen": born,
                    "any_since_missing": any(not x["since"] for x in ms),
                    "joined_in_last_12m": [x["name"] for x in ms if x["joined_in_last_12m"]]}
            for code in codes:
                out[f"gold/in/mf/managers/scheme/{code}.json"] = {"code": code, **body}
                lookup[str(code)] = [[index[(h["house"], norm(x["name"]))], x["since"], x["role"]] for x in ms]
        by_key = {m["key"]: m for m in roster if m["house"] == h["house"]}
        out[f"gold/in/mf/managers/house/{h['amc_id']}.json"] = {
            "generated": now, "amc_id": h["amc_id"], "amc": amc_name, "as_on": as_on,
            "source": {"kind": src.get("kind"), "url": src.get("url"), "month": src.get("month")},
            "schemes": h["schemes"],
            "managers": sorted(({"name": people[i]["n"], "slug": people[i]["s"], "key": people[i]["k"],
                                 **({"photo": people[i]["p"]} if people[i].get("p") else {}),
                                 "schemes": len(v), "equity_cr": ((by_key.get(people[i]["k"]) or {}).get("portfolio") or {}).get("equity_cr"),
                                 "longest_since": min((x["since"] for x in v if x["since"]), default=None),
                                 "funds": v} for i, v in team.items()), key=lambda x: (-x["schemes"], x["name"]))}
    out["gold/in/mf/managers/lookup.json"] = {
        "generated": now, "note": "AMFI scheme code -> [[index into managers, managing since, role], ...] for every "
        "live plan and option of each scheme read from a factsheet. A code that is absent means the fund house "
        "has not been read, not that the fund has no manager.",
        "houses": {h["amc_id"]: {"as_on": (h.get("source") or {}).get("as_on"), "kind": (h.get("source") or {}).get("kind")}
                   for h in houses},
        "managers": people, "codes": lookup}
    return out


PHOTO_PREFIX = "gold/in/people/photos/"
PHOTO_TYPES = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}


def photos(people, cache_dir, run):
    """Copy each person's photo into the lake (Manish, 1 Dec 2026: "copy in the lake and create a basic directory of
    where you got it from"). The site's Content-Security-Policy only shows images from its own origin, so a link to
    the fund house's file would not display.

    Only what a research record named: `photo.url` on a page that ties the image to the person by name. Refused: a
    non-image, an SVG, anything outside 2 KB - 8 MB or under 80 px, and any file that turns up for two different people (a
    placeholder avatar). The directory (photos/index.json) says where every file came from, and what was refused."""
    import hashlib, subprocess
    os.makedirs(cache_dir, exist_ok=True)
    got, refused = {}, []
    for slug, p in sorted(people.items()):
        ph = p.get("photo")
        if not (isinstance(ph, dict) and str(ph.get("url", "")).startswith("https://")):
            p.pop("photo", None)
            continue
        raw, meta = os.path.join(cache_dir, slug + ".bin"), os.path.join(cache_dir, slug + ".json")
        cached = json.load(open(meta)) if os.path.exists(raw) and os.path.exists(meta) else {}
        # A refusal for going too fast (429) is not an answer about the photo: never keep it, ask again next run.
        if not (cached.get("url") == ph["url"] and cached.get("code") != "429"):
            # Wikimedia asks automated clients to say what they are; a browser string gets a 429 there.
            agent = ("FOW-research-bot/1.0 (knowledge base build)" if "wikimedia.org" in ph["url"] else
                     "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36")
            if "wikimedia.org" in ph["url"]:
                import time
                time.sleep(35)                                       # upload.wikimedia.org refuses this address at a faster pace
            r = subprocess.run(["curl", "-sL", "--max-time", "40", "-A", agent, "-o", raw, "-w", "%{http_code}\t%{content_type}", ph["url"]],
                               capture_output=True, text=True)
            code, _, ctype = (r.stdout or "000\t").partition("\t")
            json.dump({"url": ph["url"], "code": code, "type": ctype.split(";")[0].strip().lower(), "fetched_on": run},
                      open(meta, "w"))
        m = json.load(open(meta))
        size = os.path.getsize(raw) if os.path.exists(raw) else 0
        why = (f"HTTP {m['code']}" if m["code"] != "200" else f"not a photo type ({m['type'] or 'none'})"
               if m["type"] not in PHOTO_TYPES else f"size {size} bytes" if not 2000 <= size <= 8_000_000 else "")
        if why:
            refused.append({"slug": slug, "name": p["name"], "source_url": ph["url"], "why": why})
            continue
        # One small JPEG per person: the pages show a portrait at about 110 px, and the originals run to megabytes.
        try:
            from PIL import Image
            import io
            im = Image.open(raw)
            im.load()
            if min(im.size) < 80:
                refused.append({"slug": slug, "name": p["name"], "source_url": ph["url"], "why": f"too small ({im.size[0]}x{im.size[1]})"})
                continue
            if im.mode in ("RGBA", "LA", "P"):                       # flatten transparency onto white
                im = im.convert("RGBA")
                flat = Image.new("RGB", im.size, (255, 255, 255))
                flat.paste(im, mask=im.split()[-1])
                im = flat
            im = im.convert("RGB")
            im.thumbnail((480, 480))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85, optimize=True)
            body, m = buf.getvalue(), {**m, "type": "image/jpeg", "original_bytes": size}
        except ImportError:
            body = open(raw, "rb").read()
        except Exception as e:
            refused.append({"slug": slug, "name": p["name"], "source_url": ph["url"], "why": "not a readable image: " + str(e)[:60]})
            continue
        got[slug] = (body, m)
    seen = collections.Counter(hashlib.md5(b).hexdigest() for b, _ in got.values())
    out, rows = {}, []
    for slug, (body, m) in sorted(got.items()):
        p, ph = people[slug], people[slug]["photo"]
        if seen[hashlib.md5(body).hexdigest()] > 1:
            refused.append({"slug": slug, "name": p["name"], "source_url": ph["url"],
                            "why": "the same file is given for more than one person"})
            continue
        key = f"{PHOTO_PREFIX}{slug}.{PHOTO_TYPES[m['type']]}"
        out[key] = body
        ph.update(file=key, path="/d/" + key, bytes=len(body), fetched_on=m["fetched_on"])   # resized to 480 px, JPEG
        rows.append({"slug": slug, "name": p["name"], "file": key, "bytes": len(body), "source_url": ph["url"],
                     "source_page": ph.get("source_page"), "credit": ph.get("credit"), "licence": ph.get("licence"),
                     "labelled_by": ph.get("labelled_by"), "fetched_on": m["fetched_on"]})
    for r in refused:                    # a photo that was not copied is not offered to any page
        people[r["slug"]]["photo"].pop("path", None)
    out[PHOTO_PREFIX + "index.json"] = {
        "note": "Where each photograph came from. Each was copied from the page named, which shows it beside the "
                "person's name. Photographs remain the property of the organisation credited (or are used under the "
                "licence stated); they are shown to identify the person and for no other purpose.",
        "photos": rows, "not_copied": refused}
    return out


def build(raw_dir, verify_dir, run, masters):
    people, bronze = {}, {}
    for path in sorted(glob.glob(os.path.join(raw_dir, "*.json"))):
        doc = json.load(open(path))
        batch = doc.get("segment_batch") or os.path.splitext(os.path.basename(path))[0]
        bronze[f"bronze/in/people/research/{run}/{os.path.basename(path)}"] = doc
        for rec in doc.get("people", []):
            if not isinstance(rec, dict) or not rec.get("name"):
                continue
            r = clean(rec, batch)
            people[r["slug"]] = merge(people[r["slug"]], r) if r["slug"] in people else r
    verified = apply_verification(people, verify_dir) if verify_dir and os.path.isdir(verify_dir) else 0
    if verify_dir and os.path.isdir(verify_dir):
        verified = sum(1 for p in people.values() if p.get("verification"))
    for p in people.values():
        link(p, masters)
        p["researched_on"] = p.get("researched_on") or run      # the day the batch was researched, not today
    return people, bronze, verified


def views(people, masters, run, verified):
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")
    out = {}
    rows = []
    for s, p in sorted(people.items()):
        quality = {"issues": p.pop("_issues"), "batches": p.pop("_batches")}
        p["quality"] = quality
        out[f"silver/in/people/profiles/{s}.json"] = p
        out[f"gold/in/people/profiles/{s}.json"] = p
        rows.append({"slug": s, "name": p["name"], "segment": p["segment"], "status": p["status"],
                     "role": p["current"].get("role"), "organisation": p["current"].get("organisation"),
                     "amc_id": p["lake_links"]["amc_id"], "house": p["lake_links"]["house"],
                     "schemes": len(p["lake_links"]["schemes"]), "experience_years": p.get("experience_years"),
                     "known_for": (p["known_for"] or [None])[0], "confidence": p["confidence"],
                     "factsheet_only": bool(p.get("factsheet_only")),
                     "bio_recheck": bool((p.get("bio_recheck") or {}).get("needed")), "photo": (p.get("photo") or {}).get("path"),
                     "verified": (p.get("verification") or {}).get("verdict"),
                     "source_passes": sorted({c["file"].split("_", 1)[1].rsplit(".", 1)[0] for c in p.get("checks", [])
                                               if c["kind"] == "source_pass"}),
                     "tracking": p["portfolio_tracking"].get("method"), "sources": len(p["sources"]),
                     "open_issues": len(quality["issues"])})
    seg = collections.Counter(r["segment"] for r in rows)
    out["gold/in/people/index.json"] = {
        "generated": now, "researched_on": run,
        "summary": {"people": len(rows), "by_segment": dict(seg),
                    "by_status": dict(collections.Counter(r["status"] for r in rows)),
                    "linked_to_an_amc": sum(1 for r in rows if r["amc_id"]),
                    "schemes_linked": sum(r["schemes"] for r in rows),
                    "independently_rechecked": verified,
                    "with_open_issues": sum(1 for r in rows if r["open_issues"]),
                    "amfi_scheme_master_as_of": masters["schemes_as_of"]},
        "people": rows}

    by_house = collections.defaultdict(lambda: {"people": []})
    by_scheme = {}
    for s, p in people.items():
        L = p["lake_links"]
        if L["amc_id"]:
            h = by_house[L["amc_id"]]
            h["amc_id"], h["house"] = L["amc_id"], L["house"]
            h["people"].append({"slug": s, "name": p["name"], "role": p["current"].get("role"),
                                "schemes": [x["name"] for x in L["schemes"]], "unmatched": L["unmatched"]})
        for x in L["schemes"]:
            for plan, code in x["codes"].items():
                e = by_scheme.setdefault(str(code), {"scheme": x["name"], "plan": plan, "amc_id": L["amc_id"],
                                                     "house": L["house"], "managers": []})
                e["managers"].append({"slug": s, "name": p["name"], "since": x.get("since")})
    for amc_id, h in by_house.items():
        out[f"gold/in/people/by_house/{amc_id}.json"] = {"generated": now, **h}
    out["gold/in/people/by_house/index.json"] = {
        "generated": now, "houses": sorted(({"amc_id": k, "house": v["house"], "people": len(v["people"])}
                                            for k, v in by_house.items()), key=lambda x: -x["people"])}
    out["gold/in/people/by_scheme.json"] = {
        "generated": now, "note": "AMFI scheme code -> the veterans in this KB who manage it. Names come from "
        "research and were matched to the live AMFI master; a code missing here means no match, not no manager.",
        "schemes": by_scheme}

    out["gold/in/people/tracking.json"] = {
        "generated": now, "note": "How each person's portfolio can be followed. names_in_filings are the names to "
        "search in exchange shareholding patterns and bulk/block deals; verify against the filing before use.",
        "people": [{"slug": s, "name": p["name"], "segment": p["segment"], "status": p["status"],
                    "method": p["portfolio_tracking"].get("method"),
                    "names_in_filings": p["portfolio_tracking"].get("names_in_filings") or [],
                    "trendlyne": p["portfolio_tracking"].get("trendlyne") or [],
                    "top_holdings": p["portfolio_tracking"].get("top_holdings") or [],
                    "notes": p["portfolio_tracking"].get("notes") or "",
                    "amc_id": p["lake_links"]["amc_id"], "house": p["lake_links"]["house"],
                    "scheme_codes": sorted({c for x in p["lake_links"]["schemes"] for c in x["codes"].values()}),
                    "non_mf_funds": [f["name"] for f in p["funds_managed_current"]
                                     if isinstance(f, dict) and f.get("vehicle") != "mutual_fund" and f.get("name")]}
                   for s, p in sorted(people.items()) if p["portfolio_tracking"].get("method") not in (None, "none")]}

    moves = []
    for s, p in people.items():
        for c in p["career"]:
            if isinstance(c, dict) and c.get("organisation"):
                moves.append({"slug": s, "name": p["name"], "from": str(c.get("from") or ""),
                              "to": str(c.get("to") or ""), "organisation": c["organisation"], "role": c.get("role")})
    out["gold/in/people/moves.json"] = {"generated": now, "note": "Every career stint, newest first.",
                                        "moves": sorted(moves, key=lambda m: m["from"], reverse=True)}
    out["gold/in/people/review.json"] = {
        "generated": now, "note": "Records a person should look at before they are published.",
        "people": [{"slug": s, "name": p["name"], "confidence": p["confidence"], "issues": p["quality"]["issues"],
                    "uncertain": p["uncertain"], "unmatched_funds": p["lake_links"]["unmatched"],
                    "verification": p.get("verification")}
                   for s, p in sorted(people.items())
                   if p["quality"]["issues"] or p["uncertain"] or p["lake_links"]["unmatched"] or p["confidence"] == "low"]}
    return out


CHARTS = "https://fowdeltalake.s3.ap-south-1.amazonaws.com/gold/charts/"
LEARN_KEY = "learn/courses/veterans/"


def wiki(people, docs, roster=(), houses=()):
    """The wiki is one page plus people.json. It is written twice: a plain copy next to the data, and a copy
    inside the learn site that carries the site's top menu (same pattern as learn/courses/bonds/index.html)."""
    path = os.path.join(docs, "wiki", "index.html")
    if not os.path.exists(path):
        return {}
    page = open(path).read()
    head, body = page.split("</style>", 1)
    head += "</style>"
    data = "[\n" + ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":"))
                               for _, p in sorted(people.items())) + "\n]\n"
    shell = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
             '<meta name="viewport" content="width=device-width,initial-scale=1">\n{pre}{head}\n</head>\n<body>\n{nav}{body}{post}</body>\n</html>\n')
    plain = shell.format(pre="", head=head, nav="", body=body, post="")
    learn = shell.format(
        pre='<link rel="stylesheet" href="../../style.css">\n', head=head,
        nav='<nav class="topnav" id="topnav"></nav>\n', body=body,
        post=f'<script src="{CHARTS}theme.js"></script>\n<script src="{CHARTS}menu.js"></script>\n<script>renderMenu();</script>\n')
    # under the site menu the wiki's own bar sticks below nothing: the menu scrolls away with the page
    ros = json.dumps({"houses": [{k: h[k] for k in ("house", "amc", "amc_id", "source", "schemes", "matched_to_amfi")}
                                 for h in houses], "managers": list(roster)}, ensure_ascii=False, separators=(",", ":"))
    return {"gold/in/people/wiki/index.html": plain, "gold/in/people/wiki/people.json": data,
            "gold/in/people/wiki/roster.json": ros,
            LEARN_KEY + "index.html": learn, LEARN_KEY + "people.json": data, LEARN_KEY + "roster.json": ros}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--verify")
    ap.add_argument("--managers", help="directory of per-house factsheet extractions")
    ap.add_argument("--out", required=True)
    ap.add_argument("--run", default=datetime.date.today().isoformat())
    ap.add_argument("--docs", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    client = s3()
    masters = load_masters(client)
    people, bronze, verified = build(a.raw, a.verify, a.run, masters)
    mgr = managers(a.managers, people, masters, a.run) if a.managers and os.path.isdir(a.managers) else {}
    if a.verify and os.path.isdir(a.verify):         # keep the check files in the lake so a rebuild needs only the lake
        for path in sorted(glob.glob(os.path.join(a.verify, "*.json"))):
            bronze[f"bronze/in/people/checks/{os.path.basename(path)}"] = json.load(open(path))
    pics = photos(people, os.path.join(a.out, "_cache", "photos"), a.run)
    if mgr:
        mgr.update(portfolios(client, mgr, os.path.join(a.out, "_cache", "holdings")))
        mgr.update(mf_pages(mgr, masters, people))
        book = {m["slug"]: m["portfolio"] for m in mgr["gold/in/mf/managers/roster.json"]["managers"]
                if m.get("slug") and m.get("portfolio")}
        for slug, pf in book.items():
            people[slug]["lake_links"]["portfolio"] = pf
    objects = {**bronze, **mgr, **pics, **views(people, masters, a.run, verified)}
    for name in ("README.md", "schema.md"):
        path = os.path.join(a.docs, name)
        if os.path.exists(path):
            objects[f"gold/in/people/{name}"] = open(path).read()
    objects.update(wiki(people, a.docs, (mgr.get("gold/in/mf/managers/roster.json") or {}).get("managers") or [],
                        (mgr.get("gold/in/mf/managers/index.json") or {}).get("houses") or []))
    for key, body in objects.items():
        path = os.path.join(a.out, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(body, bytes):
            with open(path, "wb") as f:
                f.write(body)
            continue
        with open(path, "w") as f:
            f.write(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, indent=1))
    idx = objects["gold/in/people/index.json"]["summary"]
    print(json.dumps(idx, indent=1))
    print(f"{len(objects)} objects written under {a.out}")
    if a.upload:
        from concurrent.futures import ThreadPoolExecutor

        import hashlib
        live = {}                       # key -> ETag of what is in the lake now, for the prefixes this build writes
        for prefix in sorted({k.split("/", 3)[0] + "/" + "/".join(k.split("/")[1:3]) + "/" for k in objects}):
            token = None
            while True:
                kw = dict(Bucket=BUCKET, Prefix=prefix, MaxKeys=1000)
                if token:
                    kw["ContinuationToken"] = token
                r = client.list_objects_v2(**kw)
                for o in r.get("Contents", []):
                    live[o["Key"]] = o["ETag"].strip('"')
                token = r.get("NextContinuationToken")
                if not token:
                    break
        skipped = []

        def put(item):
            key, body = item
            if isinstance(body, bytes):
                if live.get(key) != hashlib.md5(body).hexdigest():
                    client.put_object(Bucket=BUCKET, Key=key, Body=body, CacheControl="public, max-age=86400",
                                      ContentType={"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[key.rsplit(".", 1)[1]])
                else:
                    skipped.append(key)
                return
            data = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, separators=(",", ":"))
            if live.get(key) == hashlib.md5(data.encode("utf-8")).hexdigest():
                skipped.append(key)             # byte-identical to the live object: nothing to write
                return
            ctype = ("text/markdown; charset=utf-8" if key.endswith(".md") else
                     "text/html; charset=utf-8" if key.endswith(".html") else "application/json")
            client.put_object(Bucket=BUCKET, Key=key, Body=data.encode("utf-8"), ContentType=ctype)

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(put, sorted(objects.items())))
        print(f"uploaded {len(objects) - len(skipped)} objects to s3://{BUCKET}/, {len(skipped)} unchanged and left alone")
        # FOWCode's rule: every S3 write lands in the s3-transfer audit trail. Record this run when the helper is here.
        helper = os.path.expanduser("~/.claude/skills/s3-transfer/scripts/audit.py")
        if os.path.exists(helper):
            import subprocess
            man = os.path.join(a.out, "_upload_manifest.tsv")
            with open(man, "w") as f:
                for key in sorted(set(objects) - set(skipped)):
                    path = os.path.join(a.out, key)
                    f.write(f"{key}\t{path}\t{os.path.getsize(path)}\n")
            r = subprocess.run([sys.executable, helper, "record-manifest", "--operation", "upload", "--direction", "to-s3",
                                "--bucket", BUCKET, "--region", "ap-south-1", "--status", "success", "--manifest", man],
                               capture_output=True, text=True)
            subprocess.run([sys.executable, helper, "flush"], capture_output=True, text=True)
            print("audited" if r.returncode == 0 else "audit record FAILED: " + r.stderr.strip()[-200:])
        else:
            print("NOT AUDITED: s3-transfer audit helper not found at " + helper)


if __name__ == "__main__":
    sys.exit(main())
