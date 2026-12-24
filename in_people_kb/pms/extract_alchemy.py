"""Alchemy Capital Management PMS factsheets -> firm file (pms/BRIEF.md).

Re-run: python3 -I extract_alchemy.py PDF_DIR OUT.json
PDF_DIR holds <slug>.factsheet.pdf for every slug in STRATEGIES (slug '&' is dropped from the file name, leaving
'--'), and optionally <slug>.presentation.pdf, read only for the manager names when a factsheet prints none.

Holdings, dates, managers, market cap and sectors are read from the PDFs by position (the top-10 table sits beside
other tables, so line order is not usable). Names, style lines and source URLs are the table below; MONTH and the
URLs change every month. Market-cap pies: the labels do not say which slice they belong to, so each legend colour's
share of the pie's pixels is measured and matched to the printed percentages.
"""
import datetime, json, re, sys
from pathlib import Path
import pymupdf

MONTH = "2026-12"
BASE = "https://www.alchemycapital.com"
# slug: (name as printed, factsheet path, style: the sheet's own description, one line)
STRATEGIES = {
    "alchemy-high-growth": ("Alchemy High Growth", "/media/kxkevkki/alchemy-high-growth-dec26.pdf",
        "Growth at Reasonable Price; top-down and bottom-up, market cap and sector agnostic."),
    "alchemy-select-stock": ("Alchemy Select Stock", "/media/hi4bxcyq/alchemy-select-stock-dec26.pdf",
        "Concentrated portfolio of 8-14 stocks across market capitalisations."),
    "alchemy-win-strategy": ("Alchemy W.I.N. Strategy", "/media/zw2bezw4/alchemy-win-strategy-dec26.pdf",
        "Predominantly flexicap equity portfolio with GARP as the investment philosophy."),
    "alchemy-ascent": ("Alchemy Ascent", "/media/ainhrghi/alchemy-ascent-dec26.pdf",
        "Algorithm-based, data-driven investment approach."),
    "alchemy-alpha-100": ("Alchemy Alpha 100", "/media/4mxf55sh/alchemy-alpha-100-dec26.pdf",
        "Quantitative strategy investing mostly in large cap companies."),
    "alchemy-alpha-smallcap": ("Alchemy Alpha Small Cap", "/media/rrjlunp4/alchemy-alpha-small-cap-dec26.pdf",
        "Rule-based, algorithm-driven, sector-agnostic small cap strategy."),
    "alchemy-smart-alpha-250": ("Alchemy Smart Alpha 250", "/media/23dizs3h/alchemy-smart-alpha-250-dec26.pdf",
        "Data-driven strategy investing mostly in large and mid cap companies."),
    "alchemy-smart-alpha-micro-&-small-cap": ("Alchemy Smart Alpha Micro & Small Cap",
        "/media/txpl2pgk/alchemy-smart-alpha-micro-small-cap-dec26.pdf",
        "Quant plus active management style in small and micro cap companies."),
}
TOP = r"Top\s*10\s*(Stocks|Holdings)\s*by\s*Weight"  # some sheets lose the spaces
PCT = re.compile(r"^-?\d+(\.\d+)?%$")
CAPS = {"Large Cap": "large", "Mid Cap": "mid", "Small Cap": "small", "Cash & Equivalent": "cash",
        "Gold/Silver ETF": "gold_silver_etf", "Gold ETF": "gold_etf"}
SECTORS = {"Communication Services", "Consumer Discretionary", "Consumer Staples", "Energy", "Financials",
           "Health Care", "Industrials", "Information Technology", "Materials", "Real Estate", "Utilities",
           "Gold ETF", "Gold/Silver ETF"}


def lines(page):
    """(text, rect) for every text line on the page."""
    return [(" ".join("".join(s["text"] for s in l["spans"]).split()), pymupdf.Rect(l["bbox"]))
            for b in page.get_text("dict")["blocks"] for l in b.get("lines", [])]


def mid(r):
    return (r.y0 + r.y1) / 2


def find_page(doc, pattern):
    for p in doc:
        if re.search(pattern, " ".join(p.get_text().split()), re.I):
            return p
    raise ValueError(f"no page matches {pattern!r}")


def holdings(page):
    words = [(w[4], pymupdf.Rect(w[:4])) for w in page.get_text("words")]
    title = [r for t, r in lines(page) if re.match(TOP, t, re.I)]
    assert len(title) == 1, "top-10 title not found exactly once"
    title = title[0]
    # the '% Weight' / 'Weight (%)' column header: same row as the title, or the row below it
    head = min((r for t, r in words if t == "Weight" and -6 < r.y0 - title.y0 < 30 and r.x0 > title.x0 + 80
                and not (abs(r.y0 - title.y0) < 3 and r.x1 <= title.x1 + 1)), key=lambda r: (r.y0, r.x0))
    company = [r for t, r in words if t == "Company" and abs(mid(r) - mid(head)) < 4]
    left = (company[0].x0 if company else title.x0) - 16
    pcts = sorted((r.y0, t, r) for t, r in words
                  if PCT.match(t) and r.y0 > head.y0 + 5 and abs((r.x0 + r.x1) / 2 - (head.x0 + head.x1) / 2) < 30)[:10]
    assert len(pcts) == 10, f"{len(pcts)} weights found"
    out = []
    for _, t, r in pcts:
        row = sorted((w.x0, s) for s, w in words if abs(mid(w) - mid(r)) < 5 and left <= w.x0 and w.x1 < r.x0 - 2)
        name = " ".join(s for _, s in row)
        assert name, f"no company name beside {t}"
        out.append({"company": name, "weight": float(t[:-1])})
    ws = [h["weight"] for h in out]
    assert ws == sorted(ws, reverse=True), f"weights out of order (wrong rows?): {ws}"
    return out


def sectors(page):
    ls = lines(page)
    axis = next(r.x1 for t, r in ls if t == "Materials")  # sector labels are right-aligned on the chart axis
    out = []
    for t, r in ls:
        if t.title().replace("Etf", "ETF") not in SECTORS or abs(r.x1 - axis) > 6:
            continue
        right = sorted((q.x0, s) for s, q in ls if PCT.match(s) and abs(mid(q) - mid(r)) < 6 and q.x0 > r.x1)
        if right:
            out.append((r.y0, {"name": t, "weight": float(right[0][1][:-1])}))
    out = [s for _, s in sorted(out, key=lambda x: x[0])]
    # the chart leaves cash out, so the total can fall short of 100 but not exceed it
    assert 85 <= sum(s["weight"] for s in out) <= 100.6, f"sectors do not add up: {out}"
    return out


def market_cap(page):
    ls = lines(page)
    # 'Gold ETF' also labels a sector bar, so take each name's line nearest to the 'Large Cap' / 'Small Cap' entry
    a = next(r for t, r in ls if t in ("Large Cap", "Small Cap"))
    legend = {}
    for t, r in sorted(((t, r) for t, r in ls if t in CAPS), key=lambda x: abs(x[1].x0 - a.x0) + abs(x[1].y0 - a.y0)):
        legend.setdefault(CAPS[t], r)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(4, 4), alpha=False)
    rgb = lambda x, y: pix.pixel(int(x * 4), int(y * 4))
    colour = {}
    for k, r in legend.items():  # the swatch is the most common non-white colour just left of the legend text
        seen = {}
        for i in range(2, 56):
            c = rgb(r.x0 - i / 4, mid(r))
            if sum(c) < 750:
                seen[c] = seen.get(c, 0) + 1
        colour[k] = max(seen, key=seen.get)
    # the pie is one image or one per slice: join the chart-sized images level with the legend
    boxes = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    ly = sum(mid(r) for r in legend.values()) / len(legend)
    near = [b for b in boxes if 10 < b.width < 140 and 30 < b.height < 140 and abs(mid(b) - ly) < 160]
    pie = near[0]
    for b in near[1:]:
        pie |= b
    cx, cy, rad = (pie.x0 + pie.x1) / 2, mid(pie), min(pie.width, pie.height) / 2 * 0.92  # inside the drop shadow
    count = dict.fromkeys(colour, 0)
    for iy in range(int((cy - rad) * 4), int((cy + rad) * 4)):
        for ix in range(int((cx - rad) * 4), int((cx + rad) * 4)):
            if (ix / 4 - cx) ** 2 + (iy / 4 - cy) ** 2 > rad ** 2:
                continue
            c = pix.pixel(ix, iy)
            k = min(colour, key=lambda k: sum((a - b) ** 2 for a, b in zip(c, colour[k])))
            if sum((a - b) ** 2 for a, b in zip(c, colour[k])) < 300:
                count[k] += 1
    total = sum(count.values())
    share = {k: 100 * v / total for k, v in count.items()}
    around = pie + (-25, -25, 25, 25)
    values = [float(n) for t, r in ls if re.fullmatch(r"(\d+%\s*)+", t) and around.contains((r.tl + r.br) / 2)
              for n in re.findall(r"(\d+)%", t)]
    assert len(values) == len(share), f"pie labels {values} vs legend {list(share)}"
    cap = dict(zip(sorted(share, key=share.get), sorted(values)))
    assert all(abs(cap[k] - share[k]) < 3 for k in cap), f"pie match failed: {cap} vs {share}"
    assert 98 <= sum(values) <= 102, f"market cap does not add to 100: {cap}"
    return {k: cap[k] for k in CAPS.values() if k in cap}


def date(s):
    s = re.sub(r"\s*,\s*|\s+", " ", s).strip()
    for f in ("%B %d %Y", "%d %B %Y", "%b %d %Y"):
        try:
            return datetime.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"unreadable date {s!r}")


DATE = r"(\d{1,2} [A-Z][a-z]+,? \d{4}|[A-Z][a-z]+ \d{1,2} ?, ?\d{4}|[A-Z][a-z]+ \d{1,2} \d{4})"


def managers(doc):
    text = " ".join(" ".join(p.get_text().split()) for p in doc)
    name = r"\s*:?\s*([A-Z][a-z]+ [A-Z][a-z]+)"
    out = []
    for label in (r"(?<!Co-)Fund Manager" + name + r"(?= \||\s+(?:Co-Fund|Description|\*\*|$))|(?<!Co-)Fund Manager: ([A-Z][a-z]+ [A-Z][a-z]+)",
                  r"Co-Fund Manager\s*:\s*([A-Z][a-z]+ [A-Z][a-z]+)"):
        for m in re.finditer(label, text):
            n = next(g for g in m.groups() if g)
            if n not in out:
                out.append(n)
    return out


def extract(folder, slug):
    name, path, style = STRATEGIES[slug]
    stem = slug.replace("&", "")
    doc = pymupdf.open(folder / f"{stem}.factsheet.pdf")
    month = datetime.date.fromisoformat(MONTH + "-01").strftime("%B %Y")
    assert any(month in p.get_text() for p in doc), f"not the {month} factsheet"
    top = find_page(doc, TOP)
    text = " ".join(top.get_text().split())
    as_on = date(re.search(r"data (?:is )?as (?:on|of) " + DATE, text, re.I).group(1))
    inception = date(re.search(r"Inception date ?: ?" + DATE, text, re.I).group(1))
    note = "Top 10 holdings only"
    pms = managers(doc)
    if not pms:
        pms = managers(pymupdf.open(folder / f"{stem}.presentation.pdf"))
        note += "; fund managers taken from the strategy's presentation (the factsheet names none)"
    assert pms, "no fund manager found"
    return {"name": name, "kind": "pms", "factsheet_month": MONTH, "holdings_as_on": as_on,
            "performance_as_on": as_on, "inception": inception, "style": style, "portfolio_managers": pms,
            "note": note, "market_cap": market_cap(find_page(doc, r"Market Cap( Allocation)? ?[\^*]")),
            "sectors": sectors(find_page(doc, r"GICS Sector Allocation")), "holdings": holdings(top),
            "holdings_count_printed": "top 10", "new_entrants": None, "exits": None,
            "source": {"title": f"{name} factsheet, {month}", "url": BASE + path,
                       "page": f"{BASE}/portfolio-management-services/{slug}"}}


def main():
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    rows, failed = [], []
    for slug in STRATEGIES:
        try:
            rows.append(extract(folder, slug))
        except Exception as e:  # leave the strategy out and say so, never guess
            failed.append(f"{STRATEGIES[slug][0]}: not extracted ({type(e).__name__}: {e})")
    n = sum(len(r["holdings"]) for r in rows)
    out.write_text(json.dumps({
        "firm": "alchemy", "firm_name": "Alchemy Capital Management", "people": ["hiren-ved"],
        "extracted_on": datetime.date.today().isoformat(), "blocked_hosts": [],
        "listing_page": BASE + "/investment-strategies/", "strategies": rows,
        "notes": " | ".join(["Factsheets print the top 10 holdings only and no new entrants or exits."] + failed),
    }, indent=1, ensure_ascii=False))
    for r in rows:
        print(f"{r['name']}: {len(r['holdings'])} holdings, top {r['holdings'][0]['company']} {r['holdings'][0]['weight']}, "
              f"managers {r['portfolio_managers']}, inception {r['inception']}, as on {r['holdings_as_on']}, "
              f"cap {r['market_cap']}, {len(r['sectors'])} sectors")
    print(n, "holdings written;", "FAILED: " + "; ".join(failed) if failed else "no failures")


if __name__ == "__main__":
    main()
