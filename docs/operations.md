# Operating the cam reader

The reader runs about 13 passes a day (`collect.yml`). Once a day, `health.yml` checks the database and the run list. It makes no model calls. It keeps one open issue labelled `health`: the issue body is rewritten each day, a comment is added only when a new finding turns up, and the issue is closed when everything is clear.

## Rules

1. **Fix the cause, never the bar.** The publish check (about 100 second-opinion checks, 90% agreement, 85% per snow field) stays as it is. When a resort fails, the fix is to the cam, the field or the gate input.
2. **Fix-twice rule.** If the same finding comes back after a fix, or the same fix is needed for a second cam, change the code or the registry rule so the whole class is handled. Don't patch a third case by hand. Record the change in the commit message, with the finding key, for example `cam:park-city-topobx`.
3. **Stale means hidden.** A resort or field the check doesn't support is left off the pages. Never paper over it with older reads.
4. **One finding, one owner.** Whoever picks up a finding leaves a note in the health issue (what they changed, the commit). A finding with no note after 3 days is raised with the owner.

## Playbooks

| Key | What it means | Standard fix |
|---|---|---|
| `stuck:<resort>` (1) | Not published 3+ days after its first read | Look at the weakest fields in the line. Block that field for the weak cam (`block:` in registry.yaml) rather than for the resort. |
| `stalled:<resort>` (2) | No new checks in 48 h before reaching 100 | Usually every cam is gated out or not read. See that resort's `cam:` findings and the latest `report.html` in the run artifact. |
| `recheck:<resort>` (2b) | Taken off the pages, or used all 100 checks without passing; re-checks run at 2 a pass | Only checks since it was taken off count (the latest 100), at the same bar. If it is still under the bar after 100, find the cam and field that fail most and fix or block them. Per-cam blocks still count every check ever made, so a fixed cam recovers slowly. |
| `held: <field>` lines in the collect log | Not a fault: the NWS forecast makes that read doubtful, so it is stored unsure and left off the page (weather.py `unlikely`). Guns on or snowing above 5 C; snowing with a chance of precipitation of 10% or less; "new snow" with none forecast (12-17); "no new snow" after 60 mm or more (12-17) | Nothing. If a resort loses real new snow this way on 3+ days, check its map point's forecast before touching the limits. |
| `unpublished:<resort>` (3) | Taken off the pages: early-release snow fields fell below 85%, or spot checks slipped | Read the reason. Fix the cam or field. |
| `no_read:<resort>` (4) | No usable read in 24 h | Check that the cam URLs still serve images (feed moved, player changed). Otherwise it's night, fog or closed lifts everywhere: nothing to fix. |
| `cam:<cam>` (5) | Fetched 8+ times in 48 h, never read | If the gate reason repeats (`moved`, `stale`, `dark`), fix the gate input (new reference frame, crop, `night_ok`) or mark the cam unusable. Don't keep paying to fetch it. |
| `cam:<cam>` held by moved, shift jumps (5d) | The cam sweeps between views all day, so one reference can never match (Bear Valley 12-15) | Look at 6+ frames of one day. If it really pans and every view shows ski terrain, set `pans: true` in registry.yaml: the moved gate and reference resets skip it, the other gates stay. Only when checks of its off-reference views hold: 90%+ on 20+ judged values, and no field with 10+ judged under 90% (per-cam blocked fields aside). One steady new shift is a re-aimed cam, not this: the reset handles it. |
| `cam:<id>` held by stale, YouTube (5c) | A YouTube live stream froze: the resort ended it or moved to a new stream ID | `python -m snowcam.cli yt-scan` fetches each affected resort's cam page once (robots honoured) and lists `gone` (registered, no longer on the page) and `new` IDs. Same view under a new ID: mark the old cam `usable: false` and add the new one (Donner 11-30). Still on the page: frozen on the resort's side; leave it (gate-held, no model cost). New IDs that are new views add read cost: add them only within the S0 budget. |
| `dup:<cam>` (5b) | Two cams of a resort return the same lit frames (one stream registered twice, e.g. an ipcamlive `streams/` path and its alias) | Mark the less stable URL `usable: false` (ipcamlive: keep the alias). Each duplicate is read, checked and paid twice and counts twice in fusion. |
| `runs_failed` (6) | A collect run failed | Open the log. Two failures in a row is a code fix, not a re-run. |
| `feed_push` (8) | Runs did everything except the push to snowcam-feed | The `token expired` row below. Listed apart from `runs_failed` since 12-17, so a real failure still shows while the token is dead. |
| `stalled:api-off`, `cam:stakes-api-off` | Checks or stake reads paused because the API is off | Nothing to fix: one line each instead of one per resort or cam; the per-resort lines return with the API. A stake cam with no gate-passing frame in 48 h is still listed on its own. |
| `runs_missing` (6) | Fewer than 9 passes in 24 h | GitHub delayed or dropped runs. Act only if it repeats 3 days. |
| `spend` (7) | Yesterday's recurring spend is above 1.5x the 7-day median | Check for a new resort, a skip rule that stopped firing (`savings`), or verification picking too many reads. |
| `spend_budget` / `spend_cap` (7b) | 7-day recurring average above $3.00/day, or any day above $10 | Owner rule: cutting cost becomes the top item and no resorts are added; above $10, stop adding spend and tell the owner. |
| token expired (8) | `collect` goes red at "Publish the text feed" (git clone/push refused) and the feed's `generated_at` stops moving; the log may also say "student model not reachable" | FEED_TOKEN expired. Since 12-16 the same file is also pushed to this repo's `feed` branch with the built-in token (step "Publish the feed copy in this repo"), so check that branch too. Each `collect` logs both tokens' expiry dates (step "When do the feed and lab tokens expire") and warns in the last 7 days. The model fetch and the frame archive use LAB_TOKEN (set, expires 2027-11-24), so a FEED_TOKEN expiry stops only the feed, not the reads; a LAB_TOKEN expiry stops the reads while the API is off. The database still saves and frames stay in the run artifact 3 days. Owner-only fix: renew the token and update the Actions secret. Don't re-run or work around it; after the owner renews it, dispatch `collect` once and confirm a new `generated_at`. |

Spend is the real cost from recorded token usage (`calls` table); the `EST_COST` estimate is used only for days before that table. The health line splits it into recurring and one-time onboarding (profiles, plus the first 100 checks of resorts whose first check is under 14 days old) and gives the 7-day recurring average against the $3.00/day budget (owner 11-29).

## Re-checks (owner, 2026-11-26)

A resort taken off the pages, or one that used all 100 checks without passing, keeps getting 2 Sonnet checks a pass, about $0.03 a pass per resort. It is judged only on checks made since it was taken off (the latest 100), at the unchanged bar. Old passing checks never put it back. It can come back early at 20 fresh checks over 2 days, like a new resort, and then checking continues to 100.
