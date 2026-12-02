# India investment veterans KB — research record schema (v1)

Output: ONE JSON file, UTF-8, shape `{"segment_batch": "<name>", "researched_on": "2026-11-29", "people": [ <record>, ... ]}`.
Validate it parses (`python3 -c "import json;json.load(open(PATH))"`) before you finish.

## Rules
- TODAY IS 2026-11-29. Do NOT rely on memory for anything that can change (current employer, role, funds managed, AUM,
  alive/retired). Verify with live web search/fetch and prefer 2026 sources. People in this industry move often
  (many moves in 2024-2026) — search "<name> joins / quits / appointed / resigns 2026" for each person.
- Every non-trivial fact needs a source URL in `sources`. Prefer primary sources: AMC / PMS firm website, SEBI/AMFI,
  scheme factsheet/SID, exchange filings, then Mint, ET, Business Standard, Moneycontrol, Morningstar India, Forbes India, Bloomberg.
- Write in your own words. No copied paragraphs; a quote may be at most one short sentence.
- If you cannot verify something, leave the field null/empty and list the claim under `uncertain`. Never invent numbers,
  dates, AUM, returns or fund names. A thin honest record beats a rich guessed one.
- Returns/track-record numbers only with source, period and whether self-reported.
- Controversies: only matters reported by reputable outlets or regulators (SEBI orders etc.), stated neutrally with outcome/status.

## Record
```json
{
  "slug": "manish-sonthalia",                // lowercase-hyphen of common name
  "name": "Manish Sonthalia",
  "aliases": [],
  "segment": "pms_aif",                      // mutual_fund | pms_aif | founder_leader | superinvestor | fixed_income | insurance_pension | offshore_india
  "status": "active",                        // active | retired | deceased | unknown
  "born": null, "died": null,                // year (int) or null
  "education": ["..."],
  "experience_years": 30,                    // approx, as of 2026, or null
  "current": {"role": "...", "organisation": "...", "org_type": "amc|pms|aif|family_office|proprietary|insurer|offshore|advisory|other",
              "since": "YYYY or YYYY-MM or null", "verified_from_source_dated": "YYYY-MM-DD or YYYY-MM"},
  "career": [{"from": "YYYY", "to": "YYYY or present", "organisation": "...", "role": "...", "note": ""}],   // chronological, oldest first
  "funds_managed_current": [{"name": "exact scheme/strategy name", "vehicle": "mutual_fund|pms|aif|offshore|proprietary",
                             "since": "YYYY-MM or null", "aum_cr": null, "aum_as_on": null, "co_managers": []}],
  "funds_managed_past": [{"name": "...", "vehicle": "...", "from": "", "to": "", "note": ""}],
  "house_aum": {"value_cr": null, "as_on": null, "what": "e.g. AMC equity AUM / firm AUM"},
  "style": "2-4 sentences: how they invest (growth/value/GARP/contrarian/quality, cap bias, concentration, turnover)",
  "philosophy_points": ["short bullet", "..."],
  "known_for": ["short bullet", "..."],
  "notable_calls": [{"what": "...", "type": "win|miss", "detail": "...", "when": ""}],
  "track_record": "sourced summary with numbers and periods, or null",
  "legacy": "3-6 sentences: what they built, what the industry learned from them, who they mentored",
  "books_media": ["books written, well-known memos/letters, podcasts/interviews worth reading (title + year)"],
  "awards": [],
  "controversies": [{"what": "...", "when": "", "status": "..."}],
  "portfolio_tracking": {"method": "mf_monthly_disclosure|exchange_shareholding_over_1pct|pms_factsheet|bulk_block_deals|offshore_filings|none",
                         "names_in_filings": ["exact names under which holdings appear, e.g. entity / family names"],
                         "notes": ""},
  "related_people": ["slug-or-name of mentors, partners, successors"],
  "confidence": "high|medium|low",
  "uncertain": ["claims you could not verify"],
  "sources": [{"url": "...", "title": "...", "date": "YYYY-MM-DD or YYYY", "supports": "what fact"}]
}
```

## Added 1 Dec 2026

- `summary` — two or three plain sentences about the person (under 60 words). Shown at the top of their entry.
- `photo` — `{"url", "source_page", "credit", "licence"?, "labelled_by"}`: an image the source page itself ties to the
  person by name. The builder copies it to `gold/in/people/photos/<slug>.jpg` (480 px JPEG) and adds `file`, `path`,
  `bytes`, `fetched_on`. Where each file came from is in `gold/in/people/photos/index.json`.
- `factsheet_only: true` — an entry the builder made for a manager a factsheet names but no research batch covers.
  It holds the fund house, the schemes and start dates, and nothing else.
- `bio_recheck: {needed, basis, checked_against}` — on fund-manager biographies. `needed: true` means look for an
  official profile again the next time that house's fund document (factsheet, SID/KIM) is updated. `basis` is
  `fund_house_document` (official; no recheck), `factsheet_line_only` (only the experience/qualification line a
  factsheet prints), `third_party` (no fund house document) or `none` (no biography yet). `checked_against` is the
  month (YYYY-MM) of the fund document last looked at. The register index carries it as a boolean.
- `pms_strategies[]` — on a PMS founder's profile, from the firm's own monthly strategy factsheets (which name no
  portfolio manager): `name`, `kind` ("pms"), `factsheet_month`, `inception`, `performance_as_on`, `holdings_as_on`
  (null when the sheet prints no date for the holdings table), `style`, `market_cap` {large, mid, small, cash},
  `sectors[]` {name, weight}, `holdings[]` {company, weight} (names as printed, top ten only), `new_entrants[]`,
  `exits[]`, `source`; also `portfolio_managers[]`, `note`, `holdings_count_printed` where the document gives them.
  A weight is null when names are printed without weights; `new_entrants`/`exits` are null when the document has no
  such section. A firm's strategies are put on each of its people. Written as a source-pass patch (`verify/d7_pms_<firm>.json`) by `pms/extract_<firm>_pms.py`.
