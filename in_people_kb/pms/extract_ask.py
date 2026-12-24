"""ASK Investment Managers PMS factsheets -> firm file (pms/BRIEF.md).

Re-run: python3 -I extract_ask.py PDF_DIR OUT.json
PDF_DIR holds <SlugUrl>.pdf for every slug in STRATEGIES: the 'Document' of each portfolio in
https://content.askfinancials.com/api/ask-investment-portfolios?sort=Sequence:asc&populate=deep,3
The upload paths below change when ASK replaces a file; take the new ones from that API.

Only these seven have a factsheet. Evolve, CORE, IEP, Lighthouse, FOP and EOP publish a presentation that
names no holdings (only illustrative examples), so they are not listed here.

Everything but the source URL is read from the PDF by position. Page 1: top holdings (first number column is the
portfolio's weight, the others are over/underweight), manager, market cap, the sectors shown in the
over/underweight chart. Page 2: Stock Actions (Entry / Exit).
"""
import datetime, json, re, sys
from pathlib import Path
import pymupdf

BASE = "https://content.askfinancials.com/uploads/"
PAGE = "https://www.askfinancials.com/ask-investment-managers/portfolio/"
# slug: factsheet file
STRATEGIES = {
    "Growth": "Growth_cd293641c6.pdf",
    "DRP": "Conviction_8706461cd2.pdf",
    "India-Vision": "India_Vision_244e7787e6.pdf",
    "Life": "Life_1d25265f10.pdf",
    "India-Select": "India_Select_3d810deb04.pdf",
    "Strategic": "Strategic_90854edbae.pdf",
    "SpecialOpportunities": "ASK_Special_Opportunities_Portfolio_5b7b45d0f3.pdf",
}
NUM = re.compile(r"^-?\d+\.\d$")
CAPS = {"Large Cap": "large", "Mid Cap": "mid", "Small Cap": "small", "Cash": "cash"}


def lines(page):
    """(text, rect) for every text line on the page, top to bottom."""
    out = [(" ".join("".join(s["text"] for s in l["spans"]).split()), pymupdf.Rect(l["bbox"]))
           for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])]
    return sorted([x for x in out if x[0]], key=lambda x: (x[1].y0, x[1].x0))


def mid(r):
    return (r.y0 + r.y1) / 2


def one(ls, text):
    hit = [r for t, r in ls if t == text]
    assert len(hit) == 1, f"{text!r} found {len(hit)} times"
    return hit[0]


def beside(ls, r):
    """Numbers on the same row to the right of r, left to right."""
    return [float(t) for _, t in sorted((q.x0, t) for t, q in ls if NUM.match(t) and q.x0 > r.x1 and abs(mid(q) - mid(r)) < 5)]


def holdings(ls):
    head = one(ls, "Stock Name")
    end = next(r.y0 for t, r in ls if t.startswith("Sector: Overweight"))
    end = end if end > head.y1 + 100 else head.y1 + 180
    out = []
    for t, r in ls:
        if abs(r.x0 - head.x0) < 3 and head.y1 < r.y0 < end and beside(ls, r):
            nums = beside(ls, r)
            assert len(nums) in (2, 3), f"{t}: {nums}"
            out.append({"company": t, "weight": nums[0]})
    ws = [h["weight"] for h in out]
    assert len(out) == 10 and ws == sorted(ws, reverse=True), f"expected 10 rows in weight order: {out}"
    return out


def market_cap(ls):
    out = {}
    for label, key in CAPS.items():
        r = max((r for t, r in ls if t == label), key=lambda r: r.y0)  # the table below the pie, not its label
        out[key] = beside(ls, r)[0]
    assert 99 <= sum(out.values()) <= 101, f"market cap does not add to 100: {out}"
    return out


def sectors(ls):
    """The portfolio-weight column at the right edge of the over/underweight chart."""
    title = next(r for t, r in ls if t.startswith("Sector: Overweight"))
    nums = [(t, r) for t, r in ls if NUM.match(t) and r.y0 > title.y1]
    out = []
    for t, r in nums:
        name = [s for s, q in ls if re.match(r"[A-Z][A-Za-z,& ]+$", s) and abs(mid(q) - mid(r)) < 5
                and 230 < q.x0 and q.x1 < 420]
        if r.x0 > 540 and name:  # axis ticks have no sector name on their row
            assert len(name) == 1, f"sector label beside {t}: {name}"
            out.append({"name": name[0], "weight": float(t)})
    assert len(out) == 8, f"{len(out)} sector rows: {out}"
    return out


def objective(ls):
    a = one(ls, "Investment Objective")
    b = min(r.y0 for t, r in ls if t in ("Portfolio Manager", "Market Cap Classification (%)") and r.y0 > a.y1)
    text = " ".join(t for t, r in ls if a.y1 < r.y0 < b and r.x0 < 225)
    return re.sub(r"(\w)- (\w)", r"\1-\2", text)  # a word hyphenated at a line break


def manager(ls, label):
    a = one(ls, label)
    name = next(t for t, r in ls if r.y0 > a.y1 - 2 and abs(r.x0 - a.x0) < 4)
    assert re.fullmatch(r"(Mr|Ms|Mrs)\. [A-Za-z. ]+", name), f"not a name: {name!r}"
    return name.split(". ", 1)[1]


def actions(ls):
    """Entry and Exit columns of 'Stock Actions'; NIL is an empty list."""
    start = one(ls, "Stock Actions")
    entry, exit_ = one(ls, "Entry"), one(ls, "Exit")
    end = next((r.y0 for t, r in ls if t.startswith("Disclosures & Disclaimers")), 10 ** 6)
    out = []
    for head, right in ((entry, exit_.x0 - 5), (exit_, 10 ** 6)):
        got = [t for t, r in ls if r.y0 > head.y1 - 1 and r.y0 < end and head.x0 - 3 < r.x0 < right and r.y0 > start.y1]
        assert got and (got == ["NIL"] or all(t.startswith("•") for t in got)), f"stock actions: {got}"
        out.append([] if got == ["NIL"] else [t.lstrip("• ") for t in got])
    return out


def extract(folder, slug):
    doc = pymupdf.open(folder / f"{slug}.pdf")
    one_, two = lines(doc[0]), lines(doc[1])
    text = " ".join(doc[0].get_text().split())
    name = re.search(r"Portfolio Name: (.+?Portfolio)", " ".join(doc[1].get_text().split())).group(1)
    m = re.search(r"Factsheet - ([A-Z][a-z]+) (\d{4})", text)
    month = f"{m.group(2)}-{datetime.datetime.strptime(m.group(1)[:3], '%b').month:02d}"
    d = re.search(r"Inception Date of .+? is (\d{1,2}-[A-Z][a-z]{2}-\d{2,4})", text).group(1)
    inception = datetime.datetime.strptime(d, "%d-%b-%Y" if len(d.rsplit("-", 1)[1]) == 4 else "%d-%b-%y").date().isoformat()
    pm = manager(one_, "Portfolio Manager")
    assert pm == manager(two, "Portfolio Managers:"), "pages 1 and 2 name different managers"
    entered, exited = actions(two)
    return {"name": name, "kind": "pms", "factsheet_month": month, "holdings_as_on": None,
            "performance_as_on": None, "inception": inception, "style": objective(one_), "portfolio_managers": [pm],
            "note": "Top 10 holdings only. The factsheet prints a month but no day. Sectors are only the eight in its "
                    "over/underweight chart, not the whole portfolio.",
            "market_cap": market_cap(one_), "sectors": sectors(one_), "holdings": holdings(one_),
            "holdings_count_printed": "top 10", "new_entrants": entered, "exits": exited,
            "source": {"title": f"{name} factsheet, {m.group(1)} {m.group(2)}", "url": BASE + STRATEGIES[slug],
                       "page": PAGE + slug}}


def main():
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows, failed = [], []
    for slug in STRATEGIES:
        try:
            rows.append(extract(folder, slug))
        except Exception as e:  # leave the strategy out and say so, never guess
            failed.append(f"{slug}: not extracted ({type(e).__name__}: {e})")
    out.write_text(json.dumps({
        "firm": "ask", "firm_name": "ASK Investment Managers", "people": ["bharat-shah"],
        "extracted_on": datetime.date.today().isoformat(), "blocked_hosts": [],
        "listing_page": "https://www.askfinancials.com/ask-investment-managers/our-portfolios", "strategies": rows,
        "notes": " | ".join(["Evolve, CORE, Indian Entrepreneur, Lighthouse, Financial Opportunities and Emerging "
                             "Opportunities publish only a presentation, which lists no holdings."] + failed),
    }, indent=1, ensure_ascii=False))
    for r in rows:
        print(f"{r['name']}: {len(r['holdings'])} holdings, top {r['holdings'][0]['company']} {r['holdings'][0]['weight']}, "
              f"{r['portfolio_managers']}, inception {r['inception']}, {r['factsheet_month']}, cap {r['market_cap']}, "
              f"{len(r['sectors'])} sectors, in {len(r['new_entrants'])} out {len(r['exits'])}")
    print("FAILED: " + "; ".join(failed) if failed else "no failures")


if __name__ == "__main__":
    main()
