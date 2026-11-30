# Snowcam operator state

run: 2026-11-30T05:10Z (scheduled)
updated: 2026-11-30T01:40Z (scheduled run: prompt v0.7 snow cover)

## Now
- 105 resorts monitored (333 cams); 74 published in the feed (11-30 01:25Z); every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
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
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean.
