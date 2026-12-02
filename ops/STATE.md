# Snowcam operator state

run: 2026-12-02T13:12Z (scheduled run)
updated: 2026-12-02T09:35Z (scheduled run: S6 Snowshoe)

## Now
- 106 resorts monitored (341 cams, 330 usable); 74 published in the feed (11-30 01:25Z); every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; 35 snowy resorts on 11-28; storm checks up to 150/day.
- Spend (calls table, health line since 547265a): 11-27 $6.82 ($2.29 recurring), 11-28 $8.32 ($3.34
  recurring, $4.99 onboarding); 7-day recurring average $2.16/day (budget $3.00), rising with storm checks.
  11-29: $7.07 ($3.35 recurring, $3.72 onboarding); 7-day recurring avg $2.32/day, crosses $3.00 ~12-04 at this rate.
- Prompt v0.7 (11-30, 4df514f): snow cover judged on the runs only; lab pair agreement 77% -> 94%. Not yet seen
  in production (shipped at night): verify per-resort snow_cover agreement on 12-01.
- 11-30 (39ad4a2): published resorts gain fields their initial checks pass under current cam blocks; collect
  46358068258: +8 fields (Vail snowmaking, Telluride fresh+guns, Okemo/Mount Snow fresh, 4 others).
- 11-30 (7bcce9e): resorts off the pages score snow_cover on v0.7 reads only (bar unchanged, 2+ days); cover cam blocks
  re-judge on v0.7 checks after 10. Recurring 7-day avg $2.32; at $3.35/day it passes $3.00 on 12-02.
- 11-30 21Z (e30170c): Donner's frozen YouTube cam replaced by the stream its page now embeds (collect 46514528121: PASS,
  profiled, read); `cli yt-scan` (playbook 5c) diffs frozen YouTube cams against resort pages. 11-30 to 21Z: $3.98 ($2.26 recurring).
- 12-01 01Z (c0c912d): v0.7 in production 11-30 agreed on snow_cover only 84% (462/548); 67/86 misses read patchy vs check
  mostly (thin new snow over grass: Eldora, Schweitzer, Deer Valley, Keystone, Angel Fire, Afton). Prompt v0.8: stubble poking
  through a white surface is thin cover. Lab 46551346548 on v0.7 frames ($0.85): cover 86% -> 91% (confident pairs 37 -> 53),
  hard resorts 62% -> 76%; other fields flat. Shipped; collect 46551700296 green (night, no reads yet). Verify v0.8 cover on 12-01.
  11-30 spend $5.23 ($2.94 recurring, $2.29 onboarding); 7-day recurring avg $2.49.
- 12-01 05Z (8e38649): S0b stake change gate in shadow (lab: 30% of stake reads skippable, 9.2% 1 in+ off vs Sonnet's own 8%).
  11-30 reads: Haiku 1874 (11-29: 2492, pacing -25%), Sonnet stake 69 (11-29: 61).
- 12-01 09Z (78ae299): S0b snow-line gate in shadow; replay: line + change gate keep 40% of daylight stake reads at 7.3% 1 in+ off.
  Collect 46614716364 green (night). 12-01 to 09Z $0.37. v0.8 cover still unverified (no daytime reads yet).
- 12-01 13Z: health `stuck:` lines now score never-published resorts live (were "None checks"): 16/17 lack snow-field COUNT, not
  agreement (Haiku conf < bar on far cams; snow_cover counts v0.7+ only). v0.8 cover: 3 checks so far, judge at 17Z/21Z.
- 12-01 17Z (672226c): snowcam.db reached 100.4 MB; GitHub rejected the 16:00Z and 16:17Z saves (their reads and ~$0.3-0.5 of
  calls rows are lost; the 16:27Z feed did publish). Data branch now holds snowcam.db.gz (105 MB -> 14.9 MB); all workflows restore via
  .github/scripts/restore-db.sh, which fails loudly; collect never saves after a failed restore; save fails at 90 MB packed. Collect
  46700882789 green, feed 79 published (was 74). Read the db: `git show origin/data:snowcam.db.gz | gunzip > /tmp/s.db`.
- v0.8 snow_cover (to 15:17Z): 87/93 = 94% vs Sonnet (v0.7 was 84%); misses 4x patchy-vs-mostly; Keystone 0/1, Powderhorn 0/2.
- 12-01 21Z (4aeba80): Haiku fresh_snow at conf 0.6 agrees 84% vs 98% at 0.7+ (unblocked cams). Cam block rule now also runs on each
  cam's conf<0.7 band (`fresh_snow:low`, 43 cams): those reads unpublished + unscored; 7 cams regain confident fresh_snow. Global 0.7 floor
  rejected (sim: A-Basin, Wildcat off). Collect 46746765006 green: Windham +fresh_snow, 79 published. 12-01 to 20Z $3.62 ($2.09 recurring).
- 12-02 01Z (e8775f1): re-checks of the 8 off-page resorts go only to reads that can score a snow field (12-01: 46/128 could);
  replay 117 -> 88/day, all useful. 12-01 $4.68 ($2.59 recurring); 7-day recurring avg $2.56. Off-page snow fields now: Crested Butte
  cover 17/20 at 100%, Park City 11 at 100%, Jackson 10 at 100% (window still ~60% pre-v0.7 checks); Keystone/Deer Valley/Copper/Stevens weak.
- 12-02 05Z (faff0e2): S0c live at 25%: student reads calm resorts' trail/summit cams alone when sure on all fields (model
  "student-v3-..."); base/lift/stake cams and snowy resorts stay Haiku; guard turns it off at 3+ pts below Haiku-read agreement
  (7 days). Since 11-28, all-sure frames vs checks: cover 95.0/88.2 (student/Haiku), snowmaking 95.3/93.2, visibility 82.2/79.8,
  precip 97.6/97.7, fresh 89.7/90.0. Collect 46815693763 green (night: no student reads yet). Verify first daytime pass.
- 12-02 09Z (4cb8c1d): Snowshoe added (2 live streams), feed 106 resorts / 79 published. Mountain Creek cam offline since March; Mt Baker no cams.
  S0c student reads not yet seen (night). Storm checks 386 (S5 gate 400).
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
