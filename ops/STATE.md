# Snowcam operator state

run: 2026-12-18T21:10Z
updated: 2026-12-18T17:25Z (pages still without cam reads: FEED_TOKEN expired 12-15, not renewed; the second feed address works, pages side has not read it yet (SC1); reads OK; API off since 12-04, billing 400; 7-day recurring $0.00)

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
- 12-16 17Z..12-17 17Z: every student field audited blind and its weak spot fixed. Details: ops/runs/2026-12.md and QUEUE S1.
- 12-18 01Z (0232fb3): while the API is off, frames only the visibility gate held give snow cover and snow guns when the student sees the slope plainly (blind: 91 of 92 and 82 of 83 right).
  Replay 12-15..12-17: 40 more cover values and 11 more guns values on published passes, 13 "No read" passes filled. Collect 50200827196 ran it at night (no daylight frame): first live reads due after 13Z 12-18.
- 12-18 05Z (9ba05a9): one cam plainly seeing snow guns (0.90+) is no longer outvoted by cams elsewhere; a weaker "on" blanks "none seen". Blind: 90 right / 4 wrong at 0.90+, 37 / 14 under.
  Replay since 12-04 at publishing resorts: 218 "none seen" become "on", 192 go blank. Collect 50231542495 (night): 82 published, only the snowcam-feed push red; first daylight use due after 13Z.
- 12-18 09Z (3eb2411): frames held for "fog" that plainly show smooth snow now give snow cover and guns (Buck Hill "No read" since 12-12). Blind test: cover 68 of 68, guns 59 of 60.
  Replay 12-15..12-17: +45 cover values, 30 "No read" passes filled. Collect 50265626520 (night): 82 published, only the snowcam-feed push red; first daylight use due after 13Z.
- 12-18 13Z (e0dbca5, 2fdbcf0): while the API is off, frames held only as "moved" are read (blind: cover 69 of 69, guns 73 of 75 right; Hidden Valley PA back). A held "new snow" blanks another cam's "no new snow".
  Collect 50309114205: feed 13:59Z 82 published, 59 with fields (West still dark), only the snowcam-feed push red. Today's earlier fixes confirmed in daylight (guns 18 of 18, held covers 6 of 6).
- 12-18 17Z (381307f): the moved gate measures the shift at the frame's centre and ignores collapsed zoom fits: 108 of 196 "moved" frames of 12-16..12-18 were the reference's own view.
  Collect 50347082383: Alta, Mt Bachelor and Mt Hood stakes and Sandia tram pass the gate again (they were held all day); feed 17:19Z 82 published, 81 with fields, only the snowcam-feed push red. Buck Hill reads since 15:19Z.

## Owner
- FEED_TOKEN EXPIRED 2026-12-15 13:06Z: collect 49548995636 feed push refused; last feed 12:22Z; pages hide cam reads ~18:22Z. Owner notified 09:15Z, 13:23Z, 17:30Z, 21:15Z, 12-16 01:20Z, 09:25Z, 13:40Z, 18:00Z, 21:25Z, 12-17 (6 times), 12-18 01:40Z, 05:26Z, 09:30Z, 14:05Z, 17:25Z. Once renewed the next pass republishes (check generated_at). LAB_TOKEN: 2027-11-24.
- SC1 may never be picked up: family-tripwise AGENTS.md tells that operator to write to ops/data-requests.md, not to read it, and SC1 is not in its QUEUE/STATE.
  Owner asked 12-17 to renew the token or tell that operator to do SC1.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
