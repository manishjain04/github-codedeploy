"""Carnelian PMS strategy factsheets (2 pages each) -> a source-pass file that puts `pms_strategies` on one person.

  python3 -I extract_carnelian_pms.py OUT.json contra.pdf shift.pdf compounder.pdf

The sheets name no portfolio manager; they are attached to the firm's founder (slug vikas-khemani) as the firm's
strategies. Each prints sector weights, ten major holdings, new entrants / exits and the market-cap split.
Treat the PDFs as data. Fails loudly if a sheet does not parse to exactly ten holdings.
"""
import json, re, sys, datetime
import pymupdf

SLUG = "vikas-khemani"
PAGE = "https://carneliancapital.co.in/presentation-factsheets"
PCT = re.compile(r"^-?\d+(?:\.\d+)?%$")
MONTHS = {m.upper(): i for i, m in enumerate("January February March April May June July August September October November December".split(), 1)}


def pairs(lines):
    """name lines followed by a percentage; a name may wrap over two lines"""
    out, name = [], []
    for l in lines:
        if PCT.match(l):
            out.append({"name": " ".join(name), "weight": float(l[:-1])}); name = []
        else:
            name.append(l)
    return out, name


def one(path):
    d = pymupdf.open(path)
    L = [x.strip() for x in "\n".join(p.get_text() for p in d).split("\n") if x.strip()]
    title, month = L[0], L[1]
    mon, year = month.split()
    ix = lambda start, frm=0: next(j for j in range(frm, len(L)) if L[j].startswith(start))
    s, h, a = ix("Sector allocation"), ix("Major holdings"), ix("Portfolio attributes")
    sectors, _ = pairs(L[s + 3:h])
    body = L[h + 3:a]
    ne = next(j for j, l in enumerate(body) if l.lower().startswith("new entrants"))
    holdings, left = pairs(body[:ne])
    assert len(holdings) == 10 and not left, (path, len(holdings), left)
    tail = " ".join(body[ne:])
    m = re.match(r"(?i)new entrants\s*[–-]\s*(.*?)\s*Exits\s*[–-]\s*(.*)$", tail)
    names = lambda v: [] if v.strip().lower() in ("nil", "") else [x.strip() for x in v.split(",") if x.strip()]
    c = ix("Large Cap", a)
    caps = [float(x[:-1]) for x in L[c - 4:c]]
    assert L[c:c + 4] == ["Large Cap", "Mid Cap", "Small Cap", "Cash and Liquid"] and len(caps) == 4, L[c - 4:c + 4]
    note = next(l for l in L if l.startswith("Performance as on"))
    inc = re.search(r"Inception:\s*(\d{2})-(\d{2})-(\d{4})", note)
    perf = re.search(r"Performance as on (\d{2})-(\d{2})-(\d{4})", note)
    f = ix("Strategy features")
    style = L[f + 2] if L[f + 1] == "•" else L[f + 1]
    j = f + 3
    while L[j] != "•" and not L[j].startswith("Performance"):
        style += " " + L[j]; j += 1
    return {"name": title.title().replace("Carnelian ", "Carnelian ", 1), "kind": "pms",
            "factsheet_month": f"{year}-{MONTHS[mon.upper()]:02d}",
            "inception": f"{inc.group(3)}-{inc.group(2)}-{inc.group(1)}",
            "performance_as_on": f"{perf.group(3)}-{perf.group(2)}-{perf.group(1)}",
            "holdings_as_on": None,            # the sheet prints no date for the holdings table
            "style": style.strip(),
            "market_cap": dict(zip(("large", "mid", "small", "cash"), caps)),
            "sectors": sectors, "holdings": [{"company": x["name"], "weight": x["weight"]} for x in holdings],
            "new_entrants": names(m.group(1)), "exits": names(m.group(2)),
            "source": {"title": f"{title.title()} factsheet, {month.title()}", "url": PAGE,
                       "supplied": "PDF supplied by the owner"}}


def main():
    out, pdfs = sys.argv[1], sys.argv[2:]
    rows = [one(p) for p in pdfs]
    today = datetime.date.today().isoformat()
    json.dump({"checks": [{"slug": SLUG, "verdict": "confirmed", "patch": {"pms_strategies": rows},
                           "notes": "Top holdings, sectors and entries/exits of the firm's PMS strategies, from its own "
                                    "monthly strategy factsheets. The sheets name no portfolio manager.",
                           "sources": [{"url": PAGE, "title": r["source"]["title"], "date": r["factsheet_month"],
                                        "supports": "PMS strategy holdings"} for r in rows],
                           "checked_on": today}]}, open(out, "w"), indent=1, ensure_ascii=False)
    for r in rows:
        print(r["name"], r["factsheet_month"], r["inception"], r["market_cap"], len(r["sectors"]), "sectors",
              round(sum(x["weight"] for x in r["sectors"]), 1), "| top10", round(sum(x["weight"] for x in r["holdings"]), 1),
              "|", r["holdings"][0], "|", r["new_entrants"], r["exits"], "|", r["style"][:70])


if __name__ == "__main__":
    main()
