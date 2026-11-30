# Snowcam operator state

run: 2026-11-30T01:10Z (scheduled run)
updated: 2026-11-29T21:25Z (scheduled run: DR2b feed location fields)

## Now
- 105 resorts monitored (333 cams); 73 published in the feed (21:16Z); every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; 35 snowy resorts on 11-28; storm checks up to 150/day.
- Spend (calls table, health line since 547265a): 11-27 $6.82 ($2.29 recurring), 11-28 $8.32 ($3.34
  recurring, $4.99 onboarding); 7-day recurring average $2.16/day (budget $3.00), rising with storm checks.
  11-29 to 21:10Z: $5.74 (check-batch $4.08, Haiku reads $0.87, Sonnet stake reads $0.73).
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean.
