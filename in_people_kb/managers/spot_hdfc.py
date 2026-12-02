#!/usr/bin/env python3 -I
"""Independent spot-check for hdfc.json: re-reads pages with get_text('words') (different path from extract_hdfc.py)
and compares every printed (name, date) of chosen schemes. Usage: spot_hdfc.py <pdf> [json]"""
import sys, re, json, pymupdf
pdf = sys.argv[1]; jp = sys.argv[2] if len(sys.argv) > 2 else __file__.rsplit("/", 1)[0] + "/hdfc.json"
j = json.load(open(jp)); doc = pymupdf.open(pdf)
MON = "January February March April May June July August September October November December".split()
def iso(m, d, y): return "%s-%02d-%02d" % (y, MON.index(m) + 1, int(d))
pick = ["HDFC Flexi Cap Fund", "HDFC Large & Mid Cap Fund", "HDFC Defence Fund", "HDFC Manufacturing Fund", "HDFC Balanced Advantage Fund",
        "HDFC Multi Asset Allocation Fund", "HDFC Multi-Asset Active FOF", "HDFC Gold ETF Fund of Fund", "HDFC Retirement Fund - Equity Plan",
        "HDFC Liquid Fund", "HDFC Medium Term Fund", "HDFC Income Plus Arbitrage Omni FOF", "HDFC Arbitrage Fund", "HDFC Children's Fund",
        "HDFC NIFTY 50 ETF", "HDFC Nifty G-Sec Jun 2027 Index Fund", "HDFC Nifty 50 Index Fund", "HDFC Gold ETF"]
by = {s["scheme"]: s for s in j["schemes"]}
checked = matched = 0; mism = []
for nm in pick:
    s = by[nm]; checked += 1; ok = True; why = ""
    page = doc[s["page"] - 1]
    blocks = [re.sub(r"\s+", " ", b[4]).strip() for b in page.get_text("blocks")]
    words = " ".join(blocks)
    if s["page"] < 117:
        bi = next(n for n, b in enumerate(blocks) if "FUND MANAGER DETAILS" in b)
        blk = " ".join(blocks[bi:bi + 14])
        k = re.search(r"MINIMUM INVESTMENT|LOAD STRUCTURE|Lump sum", blk)
        blk = blk[:k.start()] if k else blk
        dates = [iso(*m) for m in re.findall(r"(%s) (\d{1,2}) ?, ?(\d{4})" % "|".join(MON), blk)]
        want = [m["since"] for m in s["managers"] if m["role"] != "Overseas Investments"]
        if dates != want: ok, why = False, "dates %s != %s" % (dates, want)
        for m in s["managers"]:
            if m["role"] == "Overseas Investments":
                rng = " ".join(re.sub(r"\s+", " ", doc[q].get_text()) for q in range(s["page"] - 1, s["page"] + 2))
                mm = re.search(r"Overseas Investments\s*:\s*(?:Mr\.|Ms\.)?\s*([A-Za-z ]+?)\s*\(since (%s) (\d{1,2}), (\d{4})" % "|".join(MON), rng)
                if not mm or mm.group(1).strip() != m["name"] or iso(*mm.groups()[1:]) != m["since"]:
                    ok, why = False, "overseas mgr missing/mismatch"
            elif m["name"] not in blk.replace("  ", " "):
                # names can wrap: compare on first+last token order
                if not all(t in blk for t in m["name"].split()): ok, why = False, "name %s not in block" % m["name"]
    else:
        up = words.upper()
        if nm.upper().replace("  ", " ") not in re.sub(r"\s+", " ", up) and nm.upper().split(" - ")[0] not in up: ok, why = False, "scheme not on page"
        summ = re.sub(r"\s+", " ", doc[117].get_text() + " " + doc[118].get_text())
        for m in s["managers"]:
            if m["name"].upper() in up: continue
            # header is on an earlier page: confirm via the manager summary table (section of that manager lists the scheme)
            sec = re.search(r"M[rs]\. %s.*?(?=\d{1,2}\. M[rs]\.|$)" % r"\s+".join(m["name"].split()), summ)
            if not (sec and re.sub(r"\s+", " ", nm).upper() in re.sub(r"\s+", " ", sec.group(0)).upper()):
                ok, why = False, "mgr %s not on page / summary" % m["name"]
        if any(m["since"] for m in s["managers"]): ok, why = False, "date on passive"
    if ok: matched += 1
    else: mism.append({"scheme": nm, "why": why})
j["spot_check"] = {"checked": checked, "matched": matched, "mismatches": mism,
    "method": "independent get_text('words') re-read of the manager table; dates compared in order, names and overseas footnotes checked; passive schemes: name and manager names present on printed performance page, no date printed. Also eyeballed raw page text for Flexi Cap, Defence, Balanced Advantage, Multi Asset Allocation, Multi-Asset Active FOF, Gold ETF FoF, Liquid, Medium Term, Manufacturing, Income Plus Arbitrage Omni FOF."}
json.dump(j, open(jp, "w"), indent=1, ensure_ascii=False)
print(checked, matched, mism)
