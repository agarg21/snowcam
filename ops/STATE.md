# Snowcam operator state

run: 2026-12-20T13:09Z
updated: 2026-12-20T09:35Z (pages read this repo's feed branch; SC4 wired by the pages side and its question answered; API off since 12-04, billing 400; 7-day recurring $0.00)

## Now
- 113 resorts monitored (+7 S6 resorts 12-06, unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 85 ski pages (12-20).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- Feed: the pages read this repo's `feed` branch first (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json, built-in token, since 12-16);
  snowcam-feed is the backup (stopped 12-15 12:22Z, FEED_TOKEN). 12-20 (9a3942d): a refused backup push is a warning, not a red pass; health checks the age of both copies.
- 12-16 17Z..12-18 17Z: every student field audited blind and its weak spot fixed; held, moved and frozen frames sorted out (0232fb3, 9ba05a9, 3eb2411, e0dbca5, 2fdbcf0, 381307f). Details: ops/runs/2026-12.md, QUEUE S1.
- 12-18 21Z INCIDENT, fixed (afc88a0): a failed data-branch fetch saved an empty database over the real one; restored (700df34), such a pass now fails before saving (playbook 6b). Only the 20:17Z pass's reads are lost.
- 12-19 01Z (2eb68d2): a cam turned away from its reference no longer passes the moved gate on a burned-in corner logo (Cannon summit, Mt Bachelor Cloudchaser). Collect 50425264007: live, 82 published.
- 12-19 05Z (9b79ca3): API return rehearsed on saved passes: no crash, about $1.9 a day after the first day ($2.4); three return bugs fixed, checks trimmed (QUEUE S0e). Collect 50452612460: live, 82 published.
- 12-19 09Z (4a72ee3): "new snow" no longer stands after 72 h with none forecast and a 35% or lower chance of any (frost, gun-made snow). Collect 50469497562: live, 82 published.
- 12-19 13Z (0b87ad5): NOAA's 24 h snowfall analysis (free) is fetched twice a day, held against "no new snow" (1 in. or more) and in the feed as `observed_snow` for 112 resorts (data request SC3). Collect 50492034128: live, 82 published.
- 12-19 17Z (2522d9f): Donner back (stream ID changed a third time); its cam now finds the new ID itself (`follow: true`). Collect 50515664590: live, reads, 82 published.
- 12-19 21Z (3e564dd): the student's "no new snow" under 0.95 sure is held when NOAA's analysis has any snow (0.05 in.+). Collect 50540440866: live, 4 such holds, 82 published.
- 12-20 01Z (cb1eda2): the student's "no new snow" under 0.80 sure is held everywhere. Collect 50564689446: green, 82 published (night: no such read yet).
- 12-20 05Z (b647cd0): `last_read` in the feed for dark hours, 81 of 82 published resorts (QUEUE S10).
- 12-20 09Z (1bd7968): "new snow" is held when NOAA's analysis and the forecast both have none for the last 24 h (old snow on trees). Collect 50606354344: green, 82 published (night: first real hold still to be seen).

## Owner
- FEED_TOKEN expired 2026-12-15: no longer urgent, it only writes the backup copy of the feed. Renew when convenient. LAB_TOKEN: 2027-11-24.
- API credits: off since 12-04; the student reads alone, so no accuracy checks, no stake reads, and 31 resorts cannot qualify for the pages until topped up.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
