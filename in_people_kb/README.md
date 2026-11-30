# India investment veterans — knowledge base (v1)

People behind India's asset managers: mutual fund CEOs, CIOs and senior fund managers, PMS and AIF
founders, the industry's institution builders, well-followed individual investors, debt and
insurance investment heads. One record per person: career, current role, funds managed, style,
known calls, legacy, how their portfolio can be followed, and the sources behind each fact.

- S3: `s3://fowdeltalake/{bronze,silver,gold}/in/people/`
- Builder: `in_people_kb/build.py` in `manishjain04/github-codedeploy`
- Record layout: `schema.md` (next to this file)

## Read this first

This is a **first pass, not a checked reference**. It was researched on 2026-11-29, mostly from
live web search results. A second wave re-checked the highest-impact records independently and
read Trendlyne (exchange shareholding) and PMS Bazaar (firm pages) directly. Most records have
still had no independent re-check. So:

- Each record carries `confidence`, an `uncertain` list, and `quality.issues`. Use them.
- `gold/in/people/review.json` lists every record that needs a person's eye before it is shown
  to anyone. Treat a record not marked `verification.verdict = confirmed` as unchecked.
- Current roles were searched for 2026 sources, because people move often. Where the newest
  source is older, `quality.issues` says so.
- Older career details, education and scheme lists are the thinnest parts.
- Nothing here is investment advice, and return figures quoted are as reported by the source.

## Files

| Key | What it holds |
|---|---|
| `bronze/in/people/research/<date>/<batch>.json` | Research batches exactly as the agents returned them. |
| `silver/in/people/profiles/<slug>.json` | One cleaned record per person, de-duplicated across batches, with `lake_links` and `quality`. |
| `gold/in/people/index.json` | Summary counts and one light row per person (role, organisation, segment, status, links, confidence). Start here. |
| `gold/in/people/profiles/<slug>.json` | The full record, for a wiki page. |
| `gold/in/people/by_house/<amc_id>.json` | The people at each mutual fund house, keyed by the AMC id used in `gold/in/mf/master/amcs.json`. |
| `gold/in/people/by_scheme.json` | AMFI scheme code → the people in this KB who manage it. Joins to `gold/in/mf/holdings/latest/<code>.json`. |
| `gold/in/people/tracking.json` | How each person's portfolio can be followed: monthly MF disclosure (scheme codes), exchange shareholding names, PMS factsheets. |
| `gold/in/people/moves.json` | Every career stint, newest first. |
| `gold/in/people/wiki/` | The wiki: `index.html` plus `people.json` (all profiles, one per line). |
| `learn/courses/veterans/` | The same wiki inside the learn site, with the site menu. Listed under Learn > Reference. |
| `gold/in/mf/managers/index.json` | Coverage of the manager-to-scheme map: per fund house, the factsheet used, schemes read, share matched to AMFI codes. |
| `gold/in/mf/managers/by_scheme.json` | AMFI scheme code → managers named in the fund house's own factsheet. |
| `gold/in/mf/managers/by_house/<house>.json` | Every scheme of a house with its managers and start dates. |
| `gold/in/mf/managers/roster.json` | Every manager named in a factsheet, their schemes, and a summary of their combined equity book. |
| `gold/in/mf/managers/portfolio/<key>.json` | One manager's combined listed-equity holdings, summed over the schemes they are named on. Co-managed schemes count in full. |
| `bronze/in/mf/managers/<month>/<house>.json` | Factsheet extractions as produced. |
| `bronze/in/people/checks/` | The check files, so a rebuild needs only the lake. |
| `gold/in/people/review.json` | The review queue: open issues, unverified claims, fund names that did not match AMFI. |

## Links into the rest of the lake

`lake_links` on each record:

- `amc_id` — id in `gold/in/mf/master/amcs.json`; `house` — slug in `gold/in/mf/holdings/` (null if that house's holdings are not read yet).
- `schemes[]` — fund names from research matched to the live AMFI scheme master, with `codes` per plan (`direct`, `regular`). `match` is `exact` or `close`.
- `unmatched[]` — fund names that did not match a live scheme. Nothing is linked by guess.
- `past_amc_ids[]` — houses the person worked at before.

Only mutual fund schemes are linked to codes. PMS, AIF and personal portfolios are listed by name in `tracking.json`.

## Rebuild

```
python3 in_people_kb/build.py --raw <research dir> --verify <checks dir> --out <dir> --run 2026-11-29 [--upload]
```

A checks file is `{"checks":[{"slug","verdict":"confirmed|corrected|unverifiable","patch":{...},"notes","sources":[...]}]}`;
patches are applied over the researched record. Files named `v*.json` are independent re-checks
(recorded under `verification`); files named `d*.json` are passes over one source site (recorded
under `checks`). The wiki page source is `in_people_kb/wiki/index.html`.

The Learn menu entry was added by hand to the built `gold/charts/menu.js`. Add it to
`web/menu.d/90-learn.js` in FOWCode, or the next `build_menu.py` run will drop it.

## Monthly refresh

`MONTHLY.md` is the runbook. `fetch_inputs.py DIR` pulls every input back from the lake; the per-house
factsheet extractors are in `managers/`.
