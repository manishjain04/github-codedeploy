"""One firm's extracted PMS strategies (WORK/pms/<firm>.json, see pms/BRIEF.md) -> a source-pass file that puts
`pms_strategies` on each of the firm's people in the register.

  python3 to_patch.py WORK/pms/<firm>.json WORK/verify/d7_pms_<firm>.json

Refuses a firm file with no strategies, a strategy with no holdings, or a holding without a company name, so an
empty or broken extraction cannot wipe what is already published.
"""
import json, sys

KEEP = ("name", "kind", "factsheet_month", "holdings_as_on", "performance_as_on", "inception", "style",
        "portfolio_managers", "note", "market_cap", "sectors", "holdings", "holdings_count_printed", "new_entrants", "exits", "source")


def main():
    src, out = sys.argv[1], sys.argv[2]
    d = json.load(open(src))
    rows = []
    for s in d.get("strategies") or []:
        hs = s.get("holdings") or []
        assert s.get("name") and hs, f"{src}: strategy without a name or holdings: {s.get('name')!r}"
        assert all(h.get("company") for h in hs), f"{src}: a holding has no company name in {s['name']}"
        assert all(h.get("weight") is None or isinstance(h["weight"], (int, float)) for h in hs), f"{src}: bad weight in {s['name']}"
        assert str((s.get("source") or {}).get("url", "")).startswith("https://"), f"{src}: no source url for {s['name']}"
        rows.append({k: s.get(k) for k in KEEP if k in s})
    assert rows and d.get("people"), f"{src}: nothing to publish"
    srcs = [{"url": r["source"]["url"], "title": r["source"].get("title") or r["name"], "date": r.get("factsheet_month"),
             "supports": "PMS strategy holdings"} for r in rows]
    json.dump({"checks": [{"slug": slug, "verdict": "confirmed", "patch": {"pms_strategies": rows},
                           "notes": f"Holdings of {d.get('firm_name') or d['firm']}'s strategies, from the firm's own "
                                    "monthly strategy documents. Shown on each of the firm's people in the register.",
                           "sources": srcs, "checked_on": d.get("extracted_on")} for slug in d["people"]]},
              open(out, "w"), indent=1, ensure_ascii=False)
    print(d["firm"], len(rows), "strategies ->", len(d["people"]), "people;",
          [(r["name"], len(r["holdings"]), r.get("factsheet_month")) for r in rows])


if __name__ == "__main__":
    main()
