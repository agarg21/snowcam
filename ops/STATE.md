# Snowcam operator state

run: 2026-12-16T21:10Z
updated: 2026-12-16T18:00Z (pages still without cam reads: FEED_TOKEN expired 12-15, not renewed; the second feed address works, pages side has not read it yet (SC1); reads OK; API off since 12-04, billing 400; 7-day recurring $0.00)

## Now
- 113 resorts monitored (+7 S6 resorts 12-06, unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend: 12-03 $2.10 = $1.58 recurring + $0.52 onboarding; 7-day recurring avg $2.67/day (budget $3.00). History in ops/runs.
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- 12-05 21Z (60f8bca): 37/250 cams' clear-day references no longer match ("could not match", never refreshed; pre-snow, fog or glare refs,
  2 real view changes: Deer Valley XZju, Taos base). Refresh + re-profile 6 cams/pass, held while API off (collect 47570278423: 29 held).
- 12-06 21Z (7e7228c): feed counted only reads <45 min while fusion carries same-view/calm reads up to 3 h, so with no fresh read it sent
  fusion's unchecked verdict/line with fields {} (0-21 published resorts per daytime snapshot since 11-29; 17/82 at 20:30Z, e.g. "Looks good, fresh
  snow" where fresh_snow is unchecked). Shared store.current_reading; collect 47702453044 feed 21:17Z: 79/82 published with fields, 279 fields, 0 leaks.
- 12-08 17Z (93dc179, a12b549): reference resets cleared profiles while API off -> 16 cams at 13 resorts dark (A-Basin No read). Student now reads cams
  read before (not stakes) while off; 15 read at collect 48117670336, feed 17:28Z 81/82 published with fields, 308 fields. Heavenly midstation now a deck view.
- 12-08 21Z (caa6844): resets now count only frames gated against the current reference (metrics.json set_at); fresh refs are lost
  again within hours (Taos base 17:19Z -> unmatched 19:18Z, Windham), so old-ref frames could re-reset a cam every pass once the API is back.
- 12-11 01Z (f473f88): Grand Targhee (published) yt cam frozen since 12-09 16Z; 3 seejh stills from its cam page added, ConnectTimeout at the first collect only (03Z/05Z fetched). 05Z (9d122ee): API-off student also reads
  hand-added never-read view cams (16, only GT published); confirm GT fields after 16Z (QUEUE S1).
- 12-13 13Z (b21f620): retired mount-peter-top, powder-mountain-prism108 (one image since 12-10; siblings live). 17Z re-probe 49138676729: GT seejh Last-Modified still 12-09 (yt frozen too): gate-held, re-probe 12-20.
- 12-14 13Z (553b516): Donner yt suRZp_SIOfk frozen since 12-13 07Z, gone from its webcams page (yt-scan); added mkJEeiPqZfY (same view, live), fetched at collect 49294116927 (dark); student reads it from 15:19Z. 17Z: Buck Hill reads again (lens cleared).
- 12-15 17Z (71c372c): `pans: true` for 8 sweeping cams (Bear Valley x2, Wintergreen x3, Dodge Ridge, Great Divide, Appalachian): moved gate and resets skip them.
  Collect 49600320555: 7 of 8 pass, 6 read (Bear Valley gb2f first read since 12-12); fog/stale still hold. Next: pre-snow references (QUEUE S1).
- 12-15 21Z (4d7c1c9): clear snowy views scored as fog against pre-snow references are now read (strong edges in 40%+ of the view, ratio 0.22+); collect 49649543520: 2 read (Stevens jupiter, Canaan 6911).
- 12-16 01Z (d91f4b0, f24f3ac): "guns on" / "snowing" held (conf 0) when NWS is above 5 C for 3 hours; 9 passes retracted.
- 12-16 09Z (0b91f1f): student "snowing" counts as sure only at 0.90 (was 0.70): blind eyeball, 288 frames, clear calls right/wrong 38/19 -> 31/6 on
  12-11..12-15; retraining on those labels did not beat v5. Labels: snowcam-lab labels/precip-eye-2026-12-16.json.
- 12-16 05Z (b7b05db): "snowing" also held when NWS chance of precipitation is <=10% for 5 hours (blind audit: student 3 of 56 right, 45 wrong; 240 of
  1573 such reads since 12-04). 65 more passes retracted. The offline-slate gate had no hash list: now tracked, 1 slate (Sugarbush).
  Collect 49724725482 ran it at night (feed built, 74 retracted, push refused). First daylight "held:" lines still to be seen (QUEUE S1).
- 12-16 13Z (daa3af2): each pass also writes the feed to this repo's `feed` branch with the built-in token (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json).
  Collect 49805668706: 82 published, 38 with fields; only the snowcam-feed push is red. Pages read it once Family Tripwise acts on data request SC1 (d78e0f4).
- 12-16 17Z (ce52a2d): an unsure "snowing" in an hour with NWS chance above 60% blanks "not snowing" (was: dropped, other cams' "none" won). v6 falling-snow head tried, no clear gain (QUEUE S1).

## Owner
- FEED_TOKEN EXPIRED 2026-12-15 13:06Z: collect 49548995636 feed push refused; last feed 12:22Z; pages hide cam reads ~18:22Z. Owner notified 09:15Z, 13:23Z, 17:30Z, 21:15Z, 12-16 01:20Z, 09:25Z, 13:40Z, 18:00Z. Once renewed the next pass republishes (check generated_at). LAB_TOKEN: 2027-11-24.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
