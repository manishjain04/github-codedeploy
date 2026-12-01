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
   Houses done so far (19): absl, axis, bandhan (PDF on storage.googleapis.com), baroda-bnp, canara-robeco (website; it publishes no scheme factsheet), dsp, franklin, icici-pru, invesco, lic, mirae, motilal, nippon,
   ppfas, quant, sbi, sundaram, tata, uti (factsheet PDFs on d3ce1o48hc5oli.cloudfront.net; three schemes with no
   factsheet page are carried from www.utimf.com). Not readable from the cloud: hdfc (site refuses), kotak (captcha).
   A scheme whose printed name does not match AMFI's can carry `"amfi_name": "<exact AMFI name>"` in its entry.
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
