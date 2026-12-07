# Snowcam operator state

run: none
updated: 2026-12-07T17:40Z (scheduled run: health OK, API still off since 12-04 12:21Z, 7-day recurring $1.39; Windham cam re-aimed wider 13Z, moved-reset no longer held by stale repeats, 6a6d952)

## Now
- 113 resorts monitored (12-06: +7 resorts/12 cams from the S6 scan, unpublished, profiles wait for the API); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-01..12-02 detail in ops/runs/2026-12.md: db on data branch as snowcam.db.gz (`git show origin/data:snowcam.db.gz | gunzip > /tmp/s.db`);
  S0c student solo calm reads; prompt v0.9 (profile text layout-only); broken checker replies unscored; Snowshoe added.
- 12-03 17Z (8d28767): S0d calm base cams: Haiku at most every 3 h, student reads between with base fields carried. Collect 47160318669 green:
  84 student / 90 Haiku reads (16Z: 1 / 109); feed 82 published, base_busyness on 29. 12-03 to 17Z $1.60 (Haiku reads $0.31, stakes $0.46, checks $0.83).
- 12-03 21Z (c457521, beed849): initial checks 150 -> 80/day (12-03: 65 to off-page resorts, 85 to 36 published <100; off-page keep all,
  published share shuffled), ~$0.29/day. 21:17Z pass lost (apt hung installing ffmpeg past the 20-min job limit): step now 4 min, non-fatal.
  Collect 47209089377 green, 82 published; student calm reads 92.4% (184) vs Haiku 91.6%. 12-03 to 20Z $1.92.
- 12-04 01Z (10ea3f0): student also reads trail/summit cams alone at snowy resorts when the NWS forecast has no snow from 2 h before to 3 h after
  the frame and it is sure on every field (storm + random checks on such frames: student >= Haiku on every field). 12-03: 410 Haiku reads eligible,
  ~60% sure -> ~250 fewer/day. Off switch SNOWCAM_SOLO_SNOWY_DRY=0. Collect 47241198366 green (night, nothing read). 12-03 $2.10 ($1.58 recurring).
- 12-04 02Z owner: API credits out -> API-off mode (4f5d3e2): student v5 reads alone, checks/stakes/profiles pause, publish states hold.
  Not yet triggered (night passes make no calls). 05Z replay of 12-03 (lab/apioff_replay.py): pages keep loading, 61-79 of 82 published
  resorts with a conditions line (real 56-77), fields +12%, 97% same values (QUEUE S0e).
- 12-04 13Z (9323977): API-off live since 12:21Z (billing 400): 12Z pass 81 student fallback + 11 calm reads, 285 fused values at 37 resorts
  (12-03 12Z 289 / 38), feed 82 published; 13Z 41 fallback. 12-04 spend $0. DR4: feed `retracted` (678 tie-picked reads, 58 resorts, 7 days).
- 12-04 17Z: API-off midday holds: feed 16:22Z 209 public fields at 82 published (12-03 same hour 195), 56 resorts with a cam read (58);
  visibility 3 vs 12 (student less often sure). 12-04 $0. Ski Cooper HLS still 404 (resort side).
- 12-04 21Z: credits still out (19:21Z probe billed 400; off until 01:21Z). Feed 20:48Z: 282 public fields at 76 of 82 published
  (12-03 20:24Z: 206 / 62). 7-day recurring $2.34. Check caps are per day / 30-min window: no catch-up burst when credits return.
- 12-05 01Z: health labels the 4 stake-only no_read resorts (stake reads pause while API off).
- 12-05 05Z (lab only): S0f ruler pilot. Northstar stake read without the API: 98% within 1 in of Sonnet (previous read 81%), snow
  frames 96% vs 71%; Okemo/Stowe fail (white ruler on white). Next: ship Northstar in API-off mode as "ruler-v1" (QUEUE S0f).
- 12-05 09Z: Northstar stake reads were zeroed as stale every time (overlay stamped America/Denver, 58-60 min off Pacific) and Mount
  Snow's (analog wall clock, 45-313 min off): registry clock_tz / clock_check. No resort publishes stake_inches yet, so S0f waits.
- 12-05 13Z (2d10e17): Alyeska never read because profile/reference need sun 10/15 deg and its Dec sun peaks 6.6; floors now cap at the
  day's peak - 2 deg. Profile + reads once credits return. API still off (next probe 18:20Z).
- 12-05 17Z: API still off (next probe 18:20Z); feed 16:21Z 258 public fields at 82 published (12-04 same hour 209). Cover flips at published
  resorts: 68 (12-02) -> 17 (12-03 after tie fix) -> 8 (12-04 student): tie fix holds, no hold rule needed.
- 12-05 21Z (60f8bca): 37/250 cams' clear-day references no longer match ("could not match", never refreshed; pre-snow, fog or glare refs,
  2 real view changes: Deer Valley XZju, Taos base). Refresh + re-profile 6 cams/pass, held while API off (collect 47570278423: 29 held). Alyeska ref set 20:29Z.
- 12-06 01Z (fa20455, 8bf8216): S6 scan of 60 smaller resorts -> 7 added (HoliMont, Mount Peter, Ski Roundtop, Laurel, Blacktail, Sandia, Pajarito).
  describe_new crashed (row["ts"] not selected, from 2d10e17) on the first pass after off_until lapsed: fixed + test; collect 47593183749 green.
- 12-06 21Z (7e7228c): feed counted only reads <45 min while fusion carries same-view/calm reads up to 3 h, so with no fresh read it sent
  fusion's unchecked verdict/line with fields {} (0-21 published resorts per daytime snapshot since 11-29; 17/82 at 20:30Z, e.g. "Looks good, fresh
  snow" where fresh_snow is unchecked). Shared store.current_reading; collect 47702453044 feed 21:17Z: 79/82 published with fields, 279 fields, 0 leaks.
- 12-07 17Z (6a6d952): Windham (published, one cam) re-aimed to a wider view at 13Z: every frame fails moved, then its Brownrice snapshot froze
  14Z-17Z (stale). The moved reset (90% of 24 h daylight, last 3 frames failing only moved) ignored no stale repeat, so it could hold a day;
  stale now doesn't block it. Hand-written describe -> no profile needed, so it resets even while API off. Feed 16:22Z: 80/82 published with fields (294).
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
