# Snowcam operator state

run: 2026-12-17T21:10Z S1 next item + health
updated: 2026-12-17T17:40Z (pages still without cam reads: FEED_TOKEN expired 12-15, not renewed; the second feed address works, pages side has not read it yet (SC1); reads OK; API off since 12-04, billing 400; 7-day recurring $0.00)

## Now
- 113 resorts monitored (+7 S6 resorts 12-06, unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- 12-16 01Z (d91f4b0, f24f3ac): "guns on" / "snowing" held (conf 0) when NWS is above 5 C for 3 hours; 9 passes retracted.
- 12-16 05Z (b7b05db): "snowing" also held when NWS chance of precipitation is <=10% for 5 hours (blind audit: student 3 of 56 right, 45 wrong; 240 of
  1573 such reads since 12-04). 65 more passes retracted. The offline-slate gate had no hash list: now tracked, 1 slate (Sugarbush).
- 12-16 13Z (daa3af2): each pass also writes the feed to this repo's `feed` branch with the built-in token (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json).
  Collect 49805668706: 82 published, 38 with fields; only the snowcam-feed push is red. Pages read it once Family Tripwise acts on data request SC1 (d78e0f4).
- 12-16 17Z (ce52a2d): an unsure "snowing" in an hour with NWS chance above 60% blanks "not snowing" (was: dropped, other cams' "none" won). v6 falling-snow head tried, no clear gain (QUEUE S1).
- 12-16 21Z (f102fa1): the public "No read" line is plain words (pages printed cam ids and gate notes). Collect 49906469611: feed 21:18Z 82 published, 78 with fields.
  240 blind wet-hour labels (12-04..12-16): "snowing" at the 0.90 cut-off 17 right, 2 wrong. v6 retried, no clear gain (QUEUE S1).
- 12-17 01Z (d22c3d5, 7db42c6): health splits `feed_push` (dead token) from real `runs_failed`; paused checks/stakes are one line each (112 -> 63 findings).
  That surfaced Copper's terrain-park cam: 404 since 12-09 14Z, same ID still on its page (resort side). A sixth Copper cam is live, not added yet (QUEUE S1).
- 12-17 05Z (7d32ef2): "new snow" / "no new snow" held when the snow forecast makes it doubtful (QUEUE S1): drops 14% of "new snow" passes since 12-04, 191 of them "Go".
  Collect 49982201939 (night): feed 05:19Z 82 published, 334 retracted reads; only the snowcam-feed push red. First daylight "held: fresh_snow" lines still to be seen.
- 12-17 09Z (88f708b): student cover audited blind on 308 frames: 161 of 162 clear calls right where a run is in view; 16 cams show no run (village, rink, mini golf) and
  get no student cover now (Stowe read "good" from its village on 32 passes where the slope cams say thin). Snow Trails comp off: faces a house wall since 12-11.
  Collect 50018411405 (night): feed 09:19Z 82 published, 435 retracted reads; daylight log line "no snow cover from N cams" still to be seen.
- 12-17 13Z (c532ac5): visibility audited blind (290 frames): the student's own reads are right (101 of 101 clear, 72 fog of 80), but the gate drops fogged frames,
  so pages could say "clear" from the cams below the cloud (Mount Snow 12-15). One upper cam in fog, read or held, now leaves visibility blank; 18 such published passes retracted.
  Collect 50063175659: 13 held frames looked at, 6 in fog, Mount Snow blank; 82 published, 37 with fields (early East). The 05Z and 09Z rules were seen in daylight and hold.
- 12-17 17Z (3e24857, c96c029): crowds audited blind (177 frames): "busy" under 0.90 was 3 right, 13 wrong, so it needs 0.90 now; 13 cams with no base area in view give no crowds
  (Stowe shows none now). 268 stored values retracted. A covered lens no longer blanks "clear" (Mount Snow); true on the live database, not yet seen firing in a pass.
  Collects 50111405057, 50113090780: feed 17:33Z 82 published, 79 with fields; only the snowcam-feed push red.

## Owner
- FEED_TOKEN EXPIRED 2026-12-15 13:06Z: collect 49548995636 feed push refused; last feed 12:22Z; pages hide cam reads ~18:22Z. Owner notified 09:15Z, 13:23Z, 17:30Z, 21:15Z, 12-16 01:20Z, 09:25Z, 13:40Z, 18:00Z, 21:25Z, 12-17 01:45Z, 05:25Z, 09:25Z, 13:35Z, 17:40Z. Once renewed the next pass republishes (check generated_at). LAB_TOKEN: 2027-11-24.
- SC1 may never be picked up: family-tripwise AGENTS.md tells that operator to write to ops/data-requests.md, not to read it, and SC1 is not in its QUEUE/STATE.
  Owner asked 12-17 to renew the token or tell that operator to do SC1.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
