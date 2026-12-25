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
   Notes from the December 2026 run (November factsheets):
   - `fetch_inputs.py` takes the most recently uploaded extract per house, not the newest month folder (old website
     stubs sit in later folders).
   - Agents write to `WORK/managers_new/`; a file is copied into `WORK/managers/` only after its spot-check passes.
     Where a new document prints start dates to the month only (dsp, hsbc) and the month agrees, the full date from
     the previous accepted file is kept.
   - Second pass on 25 Dec 2026 (owner asked): nippon, mirae, quantum, choice, iti, dsp, hsbc, sundaram refreshed to
     30 Nov data; tata and monarch still had only October. quantum: several pages have no text layer, read by eye
     into a hand.json (third argument of extract_quantum.py). mirae: scheme names now come from each scheme's own
     page (the passive file's page order stopped following its index). nippon: handles "till <date>" / "w.e.f".
   - Not out by the 16th: nippon, mirae, tata (listing page), quantum, monarch, choice, iti; dsp and hsbc were one
     month behind. A second pass late in the month would pick these up.
   - Layouts changed at axis, icici-pru, dsp, hsbc, invesco, bandhan (extractors updated). helios: PDF under
     /wp-content/uploads/ when the digital page is not up. dsp: list moved to /insights-and-downloads/.
   - uti: the website API (`extract_uti.py`) gives managers but not all dates. Factsheets and addenda are on
     d3ce1o48hc5oli.cloudfront.net/s3fs-public/<yyyy-mm>/ (allowed; reachable on 25 Dec 2026). A change of manager
     takes its date from the addendum ("Change in Fund Managers"), since the factsheet lags by a month. sundaram: www.sundarammutual.com/Downloads asks the
     visitor to confirm they are not a US person / resident of Canada. The owner (an Indian resident) authorised on
     25 Dec 2026 answering that one prompt on his behalf ("I AM NOT A US PERSON/ RESIDENT OF CANADA"), and closing
     the optional "Submit your contact details" pop-up with its X, entering nothing. Then Factsheets > Select date >
     the month of publication (data month + 1) > view gives the PDF. Anything else that gates the file: stop.
     carnelian: Vercel bot checkpoint. angel-one and groww factsheet hosts
     (cms.angelonemf.com, assets-netstorage.growwmf.in) are refused; website fallbacks compare managers only.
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
3c. PMS strategy holdings for ambit, emkay, marcellus, motilal-pms, alchemy and ask: see "PMS strategy holdings" below.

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

## PMS strategy holdings (step 3c of the scheduled run since 25 Dec 2026, except carnelian)
The owner decided on 25 Dec 2026 that the monthly run refreshes the firms whose sheets it can reach: ambit, emkay,
marcellus, motilal-pms, alchemy, ask. Carnelian stays by hand (the owner supplies its PDFs). A survey on 2 Dec 2026 of the
34 PMS/AIF firms in the register found no public holdings for the rest. Per firm: get this month's sheets, run the
firm's extractor (or follow `in_people_kb/pms/BRIEF.md` where it is by hand) to `WORK/pms/<firm>.json`, then
`python3 in_people_kb/pms/to_patch.py WORK/pms/<firm>.json WORK/verify/d7_pms_<firm>.json`; the rebuild in step 4
publishes them. `to_patch.py` refuses an empty extraction, so a firm whose new sheet is missing or unreadable keeps
last month's data; the page prints the document month. Report each firm as refreshed (month) or left as it was (why).
A strategy whose sheet names a manager who is not the firm's person in the register is left off that person.
- carnelian (vikas-khemani): PMS site not reachable; the owner supplies the three strategy PDFs from
  carneliancapital.co.in/presentation-factsheets. `pms/extract_carnelian_pms.py OUT compounder.pdf shift.pdf contra.pdf`.
- ambit (sushant-bhansali, trilok-agarwal): www.ambit.co. HTML pages are behind a Cloudflare block (do not get
  around it); the PDFs are served at /wp-content/uploads/YYYY/MM/Ambit-<Strategy>-Portfolio-Factsheet_Mon_YY.pdf.
  Top 5 with weights. `pms/extract_ambit.py`.
- emkay (manish-sonthalia, sachin-shah): www.emkayglobal.com/reports/Product%20Snapshot%20-Mon%20YY.pdf, one page per
  strategy, top 5 names without weights; the Capital Builder AIF factsheet is separate and less frequent. By hand.
- marcellus (saurabh-mukherjea, rakshit-ranjan, pramod-gubbi): marcellus.in/wp-content/uploads/product-decks/ccp-direct.pdf.
  Only Consistent Compounders is published (names from the valuation chart, no weights). The Little Champs and Kings of
  Capital decks give partial or illustrative names: do not publish those as holdings. `pms/extract_marcellus.py`.
- motilal-pms (vaibhav-agrawal): one-pagers with the whole portfolio. The list of current sheets comes from
  www.motilaloswalmf.com/content/aem-cloud-dept-backend-motilal-oswal/api/search-documents.json?year=&category=leaflets/brochures&month=&type=pms
  and the PDFs sit under /content/dam/motilal-mf/downloads/pms/leafletsbrochures/<year>/<mon>/ (the folder is the
  month of publication: the September 2026 sheets are under 2026/oct). `pms/extract_motilal-pms.py PDFDIR OUT`; the
  month folder in its source URLs is fixed in the script, update it. Multifactor Equity goes on sankarnarayanan-krishnan
  (d7_pms_motilal-pms-krishnan.json), the other six on vaibhav-agrawal.
- ask (sandip-bansal, george-heber-joseph): www.askfinancials.com/ask-investment-managers/our-portfolios; the list
  and file names come from content.askfinancials.com/api/ask-investment-portfolios?sort=Sequence:asc&populate=deep,3
  and the PDFs from content.askfinancials.com/uploads/. Seven of thirteen portfolios have a factsheet with top 10
  and weights (month printed, no day); the other six have only a presentation. `pms/extract_ask.py PDFDIR OUT`, then
  split the firm file by the manager each sheet names (one firm file and one d7_pms_ask-<slug>.json per person),
  and leave `sectors` out (the sheet prints only an over/underweight chart).
- alchemy (hiren-ved): www.alchemycapital.com/investment-strategies/ lists eight PMS strategies; each page under
  /portfolio-management-services/<slug> links a factsheet and a presentation PDF under /media/<id>/<name>-<mon><yy>.pdf
  (the ids change each month: read them from the page). Top 10 with weights. `pms/extract_alchemy.py PDFDIR OUT`;
  month and URLs are a table in the script. Since 25 Dec 2026 each strategy goes on the managers its sheet names
  (hiren-ved: Select Stock; alok-agarwal-alchemy: the other seven; deven-ved: Ascent, Alpha 100, Alpha Small Cap):
  split the firm file per person and write d7_pms_alchemy.json, d7_pms_alchemy-alok-agarwal.json and
  d7_pms_alchemy-deven-ved.json, as for ask.

## Independent recheck of researched profiles (done 24 Dec 2026; repeat when asked)
All 289 researched profiles (the `seg*` batches) have now had one independent recheck: `verify/v1*`, `v2*` (59, Nov
2026) and `v3_*` (230, 24 Dec 2026). Method: `in_people_kb/RECHECK_BRIEF.md` - worklists of about 25 people, about one
web search each, verdict confirmed / corrected / unverifiable with a patch of only what a source contradicts.
Lessons from the 24 Dec pass:
- A person the agent never reached (search cap spent) must be DROPPED from its file and retried, not left as
  "unverifiable": the builder lowers confidence on that verdict.
- A correction that moves someone to a fund house can leave two entries for one person (the researched profile and
  the factsheet stub `<slug>-<house>`). After applying corrections, list same-name pairs and, where they are the same
  person, change the stub's slug in `raw/bios_<house>.json` to the profile's slug so the two merge. Merged on 24 Dec:
  pankaj-pathak, ankit-pande, raunak-onkar. ankit-agarwal (UTI, then Motilal Oswal) was merged on 25 Dec 2026 on the owner's decision.
- The builder never deletes, and this session's AWS access is denied deletes: a merged or removed entry leaves its
  old objects (profile in gold and silver, portfolio, photo) in the lake. Give the owner the list of keys to delete.
- Wikipedia refuses this address after a few quick requests (HTTP 429, `retry-after: 29`). Never let recheck
  agents call it, least of all in parallel. If its pages are wanted, fetch them once beforehand with
  `python3 in_people_kb/wiki_queue.py people.json OUTDIR` (people.json = [{slug, name, query}]): one request per
  person, 35 s apart, waits as long as the site asks, never saves a failure, stops after five refusals in a row;
  rerun to pick up what is missing. About 100 people an hour, so run it in the background with a long time limit.
  It only helps for people who have an article: on 24 Dec 2026 none of 31 little-known people had one.
- Recheck agents in parallel share one search allowance and one address. People an agent could not reach must be
  left OUT of its file (an "unverifiable" verdict lowers confidence) and retried by ONE agent searching one at a
  time, with a 60 s wait after any refusal.

## Photos from Wikimedia
upload.wikimedia.org answers this address with HTTP 429 (retry-after 10) even for a single request 35 s after the
last, with a plain client name (25 Dec 2026). Nine photos, Rakesh Jhunjhunwala's among them, are therefore not
copied. The builder no longer keeps a 429 as an answer and tries again each run. Do not look for another route;
the owner can supply the file.
