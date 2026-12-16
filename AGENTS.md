# Snowcam operator

Snowcam reads US ski-resort webcams and publishes the conditions feed
(`agarg21/snowcam-feed/conditions.json`) that familytripwise.com's resort pages use. The owner
(2026-11-29) gave this repo all the **data and monitoring** for the ski pages: cam reads, the
accuracy check, weather, models, costs, new resorts, and the facts the pages need. Family
Tripwise's operator builds and maintains the **pages**. A scheduled task runs this operator every
4 hours; each run starts fresh and works from this file and `ops/`.

## Run cycle

1. **Lock.** Read `ops/STATE.md`. If `run:` started less than 3 hours ago, stop with one line. If
   older, the last run died: take over its item and say so. Claim: set `run:` to now, commit, push.
2. **Read** `ops/STATE.md`, `ops/QUEUE.md`, the last 20 lines of the newest `ops/runs/*.md`,
   `docs/operations.md` (playbooks), the open `health` issue (`gh api
   "repos/agarg21/snowcam/issues?labels=health&state=open"`), and family-tripwise
   `ops/data-requests.md` (data feedback routed from the pages side; see below).
3. **Health first.** Check the last 6 `collect` runs, feed freshness (`generated_at` under 2 h old
   in US daytime), today's real spend (`calls` table on the `data` branch; never the EST_COST
   estimate), and the health issue. A broken pipeline beats every queue item.
   The database is gzipped on the `data` branch since 12-01 (it passed GitHub's 100 MB limit):
   `git fetch origin data && git show origin/data:snowcam.db.gz | gunzip > /tmp/s.db`.
4. **One piece of work** (about 60 minutes): the first unblocked item in `ops/QUEUE.md`, or an open
   data request. Follow the playbooks and the fix-twice rule in `docs/operations.md`.
5. **Verify** before pushing: `python -m pytest -q`; for pipeline changes, dispatch `collect`
   (`gh api -X POST repos/agarg21/snowcam/actions/workflows/collect.yml/dispatches -f ref=main`)
   or wait for the next pass, and read its log. Never report a result you did not see succeed.
   The same file is on this repo's `feed` branch since 12-16 (no expiring token): `git show origin/feed:conditions.json`.
   Read the public feed with `git clone -q --depth 1 https://github.com/agarg21/snowcam-feed /tmp/feed` and
   /tmp/feed/conditions.json (raw.githubusercontent.com and the API can be refused in operator sessions).
6. **Record**: update `ops/QUEUE.md` and `ops/STATE.md` (≤6 KB), append at most 6 lines to
   `ops/runs/YYYY-MM.md`, answer any data request you acted on, set `run: none`, commit, push
   (fast-forward only).
7. **Reply** (goes to the owner's phone): at most 4 short lines. What changed (with numbers), what
   is stuck, any question in `ops/STATE.md` `owner:`. If nothing changed and nothing is wrong: one line.

## API-off mode (owner 12-04: out of API credits; "ok if quality degrades a bit, but pages should load")
The first billing error in a pass switches it on for 6 h (`api_state` table), then one pass probes
again, so it ends by itself when credits are topped up. While on: the student reads every daylight
trail/summit/base frame and stores only its sure fields; stake reads, checks, profiles and lab runs
pause; publish states hold (no new checks, no unpublishing). Report it in every reply until it ends.
Fallback quality: watch the feed (fields per published resort) and fix student-side problems only.

## Rules that never relax

- **Fix the cause, never the bar.** The accuracy check (owner D49 in family-tripwise OWNER.md)
  stays as it is. Never edit published values by hand.
- **Sources.** Honour robots.txt with the collector's own agent. Stills, and unsigned public live
  streams (no token, signature or session in the URL, no Referer), as approved by the owner on
  11-27. Never work around a block, challenge, login or a refusal (Loveland, Whiteface, Gore,
  Belleayre, Mammoth, WetMet). Never retry an unchanged denial.
- **Spend (owner 2026-11-29): recurring model spend at most $100 a month**, i.e. a 7-day average
  of at most $3.00 a day, from the `calls` table. Recurring = reads, stake reads, spot checks,
  re-checks and storm checks. One-time onboarding (profiles and the first-100 checks of resorts
  added in the last 14 days) is allowed on top, up to $30 per batch of new resorts; say so in the
  run log. Any single day above $10 for any reason: stop adding spend and tell the owner. If the
  7-day recurring average is above $3.00, cutting cost is the top item before anything else, and no
  new resorts are added until the student or another saving makes room. No new paid services,
  accounts or API keys. **Target (owner 12-03): total API spend under $1 a day, as the Console
  shows it for the for_snow key, by about 12-10 (plan: QUEUE S0d); every cost change gets its measured effect
  in the run log.** The `calls` table misses lab runs (lab-prompt, lab-cost: about $0.85 each; Console
  showed $6.46 for 12-02 vs $4.23 in `calls`). Lab runs that call the API: at most $1 a week in total
  (Batch API where possible), only when the queue item needs it, with the cost in the run log and in the day's total.
- **Readers.** The student model may read alone at calm resorts (weather known and not snowy) on the
  fields where the random checks show it matching or beating Haiku (owner session 12-02, S0c), with
  checks sampling its reads like any other. Anywhere else it replaces a reader only when the report
  shows it matching or beating that reader on the random checks *and* the snow-day (storm) checks
  for every field it publishes. Record the numbers in the run log.
- **Data stays private where it should.** This repo is public. Frames, labels and models live in
  the private `agarg21/snowcam-lab`. Never commit secrets, frames or per-image labels here.
- **Family Tripwise boundary (owner D62).** In agarg21/family-tripwise, write only
  `ops/data-requests.md` (answers) and the feed contract in `docs/plan/resort-conditions-pages.md`.
  Never edit its site, generators, QUEUE, STATE or OWNER. Pages read data from `snowcam-feed`.
- **Owner-only:** cron-job.org, tokens and secrets (FEED_TOKEN expires Dec 15), the Anthropic
  console, repo settings. Ask in `ops/STATE.md` `owner:`; never handle a secret value.
- Do not create, change or delete scheduled tasks. Never use the owner's computer or browsers.
  Never force-push, rebase, reset or rewrite history.
