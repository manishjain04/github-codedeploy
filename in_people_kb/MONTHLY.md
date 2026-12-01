# Monthly refresh — runbook

Run once a month, after fund houses publish factsheets (most are out by the 10th to 15th).
Everything needed is in this repo and in the lake; nothing depends on an earlier session.

## Steps

1. Credentials: the AWS keys are in the lower-case variables `aws_access_key_id` / `aws_secret_access_key`
   (the upper-case ones hold proxy placeholders). `pip install boto3 pymupdf pillow`.
2. Fetch inputs: `python3 in_people_kb/fetch_inputs.py WORK` → `WORK/raw`, `WORK/verify`, `WORK/managers`.
   Keep a copy of `WORK/managers` as `WORK/managers_prev` for the comparison in step 5.
3. Refresh factsheet extractions, one fund house at a time, following `in_people_kb/managers/BRIEF.md`.
   Each house has `in_people_kb/managers/extract_<house>.py` from the last run; the factsheet URL and file name
   change every month, and layouts sometimes do, so find the new file, run the script, then spot-check 8 schemes
   against the raw text before accepting it. Write `WORK/managers/<house>.json`. If a house's new factsheet is not
   out or cannot be read, keep last month's file untouched and say so in the report.
   Houses done so far (55): every live AMC in the fund master. From factsheets: absl, ask, axis, bandhan (PDF on storage.googleapis.com), baroda-bnp,
   capitalmind, choice, dsp, franklin, helios, hsbc, icici-pru, invesco, iti, lic, mirae, monarch, motilal, nippon, nj,
   old-bridge, ppfas, quant, quantum, samco, sbi, sundaram, tata, taurus, trust, unifi, uti, wealth-co.
   From the fund house website, because the factsheet file host is not allowed or there is none: angel-one, bajaj,
   canara-robeco, groww, jio-blackrock, shriram, whiteoak, zerodha (site moved to www.zerodhacasefunds.com).
   Not readable from the cloud, done from factsheet PDFs the owner downloads and supplies: hdfc,
   edelweiss (Akamai refuses), navi (Cloudflare challenge; two PDFs, active and passive), union (site refuses), jm,
   mahindra-manulife, boi (data on API or file hosts that are not allowed), 360-one (factsheet on a blocked host; its
   page also asks for a residency declaration - do not click it). Each has `extract_<house>.py <pdf>`; run with
   `python3 -I`. If the month's PDF has not been supplied, keep last month's file and list the house in the report
   with its factsheet page so the owner can download it.
   Also supplied by the owner as PDFs, for start dates the websites do not give: zerodha, bajaj, whiteoak,
   jio-blackrock, shriram (`extract_<house>_factsheet.py <pdf>`). Merge rules used: a scheme the website lists but the
   factsheet does not is kept from the website; where the website is newer than the factsheet (a manager change after
   the factsheet month, as at shriram in Nov 2026) the website wins and the factsheet only fills missing dates;
   a printed start date earlier than the scheme's own inception (whiteoak) is replaced by the inception date.
   Also from owner-supplied PDFs: pgim, abakkus, lakshya (one scheme; read by hand), samco (its October 2026 download
   returned HTTP 500 from the cloud; "Managing since: Inception" is filled from the Date of Allotment on the page).
   kotak: bot challenge on every request from the cloud. The factsheet is ~37 MB, over both the chat upload limit
   (30 MB) and the Drive connector's download limit (10 MB); the owner shrinks it (Preview > Export > Reduce File
   Size) and uploads it. `extract_kotak.py <pdf>`; managers printed only with an "(effective date: ...)" after the
   data date are kept with that date. Where the block date is earlier than the scheme's allotment, the footnote
   date is used when printed (see notes in kotak.json).
   alphagrep: three schemes, read by hand from the owner-supplied factsheet (site not reachable from the cloud).
   carnelian: read by hand from https://carnelianmf.com/funds/<scheme> (host allowed; managers, allotment date,
   profiles and photos are on the fund pages; SID/KIM sit on a storage host that is not allowed). No factsheet yet.
   Never get around a challenge, captcha or declaration; record it and keep last month's file.
   A scheme whose printed name does not match AMFI's can carry `"amfi_name": "<exact AMFI name>"` in its entry.
3a. Biography recheck. Every manager biography carries `bio_recheck {needed, basis, checked_against}` (see schema.md).
   After a house's fund document is refreshed in step 3, list the people at that house with `needed: true` (the
   register index row has `bio_recheck: true`) and whose `checked_against` is older than the new document's month.
   For those, look again for an official profile, following `managers/BIOS_BRIEF.md`: the new factsheet first, then
   the house's SID/KIM/SAI and team page. If a fund house document now gives the background, rewrite the record in
   `raw/bios_<house>.json` with basis `fund_house_document`, `needed: false`. If not, only move `checked_against`
   to the new month. Never fill from memory. Report how many were rechecked and how many became official.
3b. New managers. The rebuild makes a `factsheet_only` entry for anyone a factsheet names who has no biography.
   For those, write short bios following `in_people_kb/managers/BIOS_BRIEF.md` (worklist = the `factsheet_only`
   rows of `gold/in/people/index.json`) and save them as `WORK/raw/bios_<house>_<yyyymm>.json`.
4. Rebuild and upload:
   `python3 in_people_kb/build.py --raw WORK/raw --verify WORK/verify --managers WORK/managers --out WORK/out --upload`
   This rewrites `gold/in/people/`, `gold/in/mf/managers/`, and the wiki under `learn/courses/veterans/`.
5. Report what changed since last month, comparing `WORK/managers_prev` with `WORK/managers`:
   managers who joined or left a house, schemes that changed hands, new and closed schemes, and for people in the
   register any change of employer. Also: houses skipped and why, AMFI match rate per house, spot-check results.
   For each person in the register whose house no longer names them, check once (web search) where they went and
   add a check file `WORK/verify/v<yyyymm>_moves.json` (format in README) before the rebuild.
6. Do not edit `gold/charts/menu.js`. Do not allow new network hosts. Commit script changes to a branch and open a
   draft pull request; do not merge.

## What "done" looks like

- `gold/in/mf/managers/index.json` shows the new month for each refreshed house.
- The wiki's Manager map shows the new "data as on" dates.
- A short report: changes, skipped houses, anything that needs a person's decision.

## PMS strategy holdings (by hand, not part of the scheduled run yet)
Carnelian (slug vikas-khemani): the owner downloads the three strategy factsheets from
carneliancapital.co.in/presentation-factsheets and supplies them. Then
`python3 -I in_people_kb/pms/extract_carnelian_pms.py WORK/verify/d7_pms_carnelian.json compounder.pdf shift.pdf contra.pdf`
and rebuild. The script fails if a sheet does not parse to exactly ten holdings. If the PDFs are not supplied,
leave last month's file in place; the page shows the factsheet month.

