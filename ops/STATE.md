# Snowcam operator state

run: none
updated: 2026-12-11T05:25Z (health OK, API off since 12-04, next probe on the first daylight pass; 7-day recurring $0.00)

## Now
- 113 resorts monitored (12-06: +7 resorts/12 cams from the S6 scan, unpublished, profiles wait for the API); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-04 01Z (10ea3f0): student also reads trail/summit cams alone at snowy resorts when the NWS forecast has no snow from 2 h before to 3 h after
  the frame and it is sure on every field (storm + random checks on such frames: student >= Haiku on every field). 12-03: 410 Haiku reads eligible,
  ~60% sure -> ~250 fewer/day. Off switch SNOWCAM_SOLO_SNOWY_DRY=0. Collect 47241198366 green (night, nothing read). 12-03 $2.10 ($1.58 recurring).
- 12-04 02Z owner: API credits out -> API-off mode (4f5d3e2): student v5 reads alone, checks/stakes/profiles pause, publish states hold.
  Not yet triggered (night passes make no calls). 05Z replay of 12-03 (lab/apioff_replay.py): pages keep loading, 61-79 of 82 published
  resorts with a conditions line (real 56-77), fields +12%, 97% same values (QUEUE S0e).
- 12-04 13Z (9323977): API-off live since 12:21Z (billing 400): 12Z pass 81 student fallback + 11 calm reads, 285 fused values at 37 resorts
  (12-03 12Z 289 / 38), feed 82 published; 13Z 41 fallback. 12-04 spend $0. DR4: feed `retracted` (678 tie-picked reads, 58 resorts, 7 days).
- 12-05 05Z (lab only): S0f ruler pilot. Northstar stake read without the API: 98% within 1 in of Sonnet (previous read 81%), snow
  frames 96% vs 71%; Okemo/Stowe fail (white ruler on white). Next: ship Northstar in API-off mode as "ruler-v1" (QUEUE S0f).
- 12-05 13Z (2d10e17): Alyeska never read because profile/reference need sun 10/15 deg and its Dec sun peaks 6.6; floors now cap at the
  day's peak - 2 deg. Profile + reads once credits return. API still off (next probe 18:20Z).
- 12-05 21Z (60f8bca): 37/250 cams' clear-day references no longer match ("could not match", never refreshed; pre-snow, fog or glare refs,
  2 real view changes: Deer Valley XZju, Taos base). Refresh + re-profile 6 cams/pass, held while API off (collect 47570278423: 29 held). Alyeska ref set 20:29Z.
- 12-06 01Z (fa20455, 8bf8216): S6 scan of 60 smaller resorts -> 7 added (HoliMont, Mount Peter, Ski Roundtop, Laurel, Blacktail, Sandia, Pajarito).
  describe_new crashed (row["ts"] not selected, from 2d10e17) on the first pass after off_until lapsed: fixed + test; collect 47593183749 green.
- 12-06 21Z (7e7228c): feed counted only reads <45 min while fusion carries same-view/calm reads up to 3 h, so with no fresh read it sent
  fusion's unchecked verdict/line with fields {} (0-21 published resorts per daytime snapshot since 11-29; 17/82 at 20:30Z, e.g. "Looks good, fresh
  snow" where fresh_snow is unchecked). Shared store.current_reading; collect 47702453044 feed 21:17Z: 79/82 published with fields, 279 fields, 0 leaks.
- 12-08 17Z (93dc179, a12b549): reference resets cleared profiles while API off -> 16 cams at 13 resorts dark (A-Basin No read). Student now reads cams
  read before (not stakes) while off; 15 read at collect 48117670336, feed 17:28Z 81/82 published with fields, 308 fields. Heavenly midstation now a deck view.
- 12-08 21Z (caa6844): resets now count only frames gated against the current reference (metrics.json set_at); fresh refs are lost
  again within hours (Taos base 17:19Z -> unmatched 19:18Z, Windham), so old-ref frames could re-reset a cam every pass once the API is back.
- 12-09 05Z (6247f3f): Bristol all 3 cams frozen resort-side since 12-07 23Z (no read); health now labels frozen resorts and never-read new resorts while off. 09Z (64daec1): feed says 'feed frozen' (not 'dark') for such frames in daylight.
- 12-09 21Z (db only): re-check resorts past 100 wait only on checks: Jackson cover 17/18 (needs 20 at 90%), Keystone 10/10, Park City 37/42 (patchy vs mostly line). Windham all 12-09 daylight frames fail moved only: reset still expected 12-10 ~14Z.
- 12-10 09Z (aaf2dcf): S8 slim-gates: frames >3 days keep slim gates JSON; collect 48512048057 slimmed 97048, db 194->150 MB raw, packed 21.6 MB (was 27.1).
- 12-10 13Z (1b5ffe7): Powder Mountain's YouTube cam 404 since 12-09 03Z; its cam page now shows Prism stills: 4 view cams added (stake left out), fetch OK
  at collect 48553550241 (dark). Profiles wait for the API. Breckenridge 'no read' since 12-08 23Z = 12-09 snowstorm (NWS pop 57-68%, all 3 views whiteout); no fix.
- 12-10 17Z (60d0906): Windham 'view moved' since 12-07 never reset: 2 low-sun glare frames a day 'could not match', share 80-85%. Unmatched frames now
  leave the share (cap 25% of window); collect 48604112679: windham-base reset 17:28Z (10/12 moved). Replay 11-24..12-10: 19 -> 34 resets. 21Z: confirmed, feed 20:22Z Windham published, 5 fields (thin cover); no further resets 18-20Z (Killington 4893 PASS).
- 12-11 01Z (f473f88): Grand Targhee (published) yt cam frozen since 12-09 16Z; 3 seejh stills from its cam page added, ConnectTimeout at the first collect only (03Z/05Z fetched). 05Z (9d122ee): API-off student also reads
  hand-added never-read view cams (16, only GT published); confirm GT fields after 16Z (QUEUE S1).
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
