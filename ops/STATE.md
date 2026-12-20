# Snowcam operator state

run: 2026-12-20T01:09Z
updated: 2026-12-19T21:25Z (pages still without cam reads: FEED_TOKEN expired 12-15, not renewed; the second feed address works, pages side has not read it yet (SC1); reads OK; API off since 12-04, billing 400; 7-day recurring $0.00)

## Now
- 113 resorts monitored (+7 S6 resorts 12-06, unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- 12-16 13Z (daa3af2): each pass also writes the feed to this repo's `feed` branch with the built-in token (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json).
  Collect 49805668706: 82 published, 38 with fields; only the snowcam-feed push is red. Pages read it once Family Tripwise acts on data request SC1 (d78e0f4).
- 12-16 17Z..12-18 17Z: every student field audited blind and its weak spot fixed; held, moved and frozen frames sorted out (0232fb3, 9ba05a9, 3eb2411, e0dbca5, 2fdbcf0, 381307f). Details: ops/runs/2026-12.md, QUEUE S1.
- 12-18 21Z INCIDENT, fixed (afc88a0): a failed data-branch fetch saved an empty database over the real one; restored (700df34), such a pass now fails before saving (playbook 6b). Only the 20:17Z pass's reads are lost.
- 12-19 01Z (2eb68d2): a cam turned away from its reference no longer passes the moved gate on a burned-in corner logo (Cannon summit, Mt Bachelor Cloudchaser). Collect 50425264007: live, 82 published.
- 12-19 05Z (9b79ca3): API return rehearsed on saved passes: no crash, about $1.9 a day after the first day ($2.4); three return bugs fixed, checks trimmed (QUEUE S0e). Collect 50452612460: live, 82 published.
- 12-19 09Z (4a72ee3): "new snow" no longer stands after 72 h with none forecast and a 35% or lower chance of any (frost, gun-made snow). Collect 50469497562: live, 82 published.
- 12-19 13Z (0b87ad5): NOAA's 24 h snowfall analysis (free) is fetched twice a day, held against "no new snow" (1 in. or more) and in the feed as `observed_snow` for 112 resorts (data request SC3). Collect 50492034128: live, 82 published.
- 12-19 17Z (2522d9f): Donner back (stream ID changed a third time); its cam now finds the new ID itself (`follow: true`). Collect 50515664590: live, reads, 82 published.
- 12-19 21Z (3e564dd): the student's "no new snow" under 0.95 sure is held when NOAA's analysis has any snow (0.05 in.+). Collect 50540440866: live, 4 such holds, 82 published.

## Owner
- FEED_TOKEN EXPIRED 2026-12-15 13:06Z: collect 49548995636 feed push refused; last feed 12:22Z; pages hide cam reads ~18:22Z. Owner notified 09:15Z, 13:23Z, 17:30Z, 21:15Z, 12-16 01:20Z, 09:25Z, 13:40Z, 18:00Z, 21:25Z, 12-17 (6 times), 12-18 01:40Z, 05:26Z, 09:30Z, 14:05Z, 17:25Z, 21:25Z; 12-19 01Z, 05Z, 09Z, 13Z, 17Z, 21Z in the run's reply only (nothing new). Once renewed the next pass republishes (check generated_at). LAB_TOKEN: 2027-11-24.
- SC1 may never be picked up: family-tripwise AGENTS.md tells that operator to write to ops/data-requests.md, not to read it, and SC1 is not in its QUEUE/STATE.
  Owner asked 12-17 to renew the token or tell that operator to do SC1.
- 12-19: the live Sipapu page shows "24 in. past 24 h" from a misread or stale resort page (data request SC2); same problem as SC1 if that file is not read. SC3 (observed snow for the pages) waits on the same thing.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
