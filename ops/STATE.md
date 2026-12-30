# Snowcam operator state

run: none
updated: 2026-12-30T21:25Z (health green; collects 15:17Z..20:17Z green, feed 20:23Z, 120 resorts, 82 published; API off since 12-04; 7-day recurring $0.00)

## Now
- 120 resorts monitored (+7 S6 resorts 12-06, Pebble Creek 12-21, 6 more 12-22, all unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 85 ski pages (12-20).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h (forecast.weather.gov + NDFD since 12-21, not api.weather.gov); storm checks 40/day (12-03).
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- Feed: the pages read this repo's `feed` branch first (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json, built-in token, since 12-16);
  snowcam-feed is the backup (stopped 12-15 12:22Z, FEED_TOKEN). 12-20 (9a3942d): a refused backup push is a warning, not a red pass; health checks the age of both copies.
- 12-19/20 (0b87ad5, 3e564dd, cb1eda2): unsure "no new snow"/"new snow" held against NOAA and the forecast. NOAA's 24 h snowfall analysis (free) is fetched twice a day, held against "no new snow" (1 in. or more) and in the feed as `observed_snow` for 112 resorts (data request SC3). Collect 50492034128: live, 82 published.
- 12-21 09Z (aaf84e7): forecasts come from two open NWS services; api.weather.gov's robots.txt says Disallow (data request SC5). 35 hosts audited, none closed. Collect 50779057788: green, 113 of 113 forecasts, 82 published. Crowds: a retrained head does not help; a people-counting candidate is frozen for a test on 12-26..12-28 (QUEUE S1).
- 12-22 01Z (94576b8): re-scan of 133 unregistered resorts found 6 with live cams: Tahoe Donner, Saddleback, Plattekill, Royal Mountain, Ski Apache, Hatley Pointe (13 cams, unpublished). Collect 50945098584: green, all fetched, 120 resorts, 82 published. Stevens Pass cams live again by 12-26 (37-38 distinct images a day; fog/storm gates hold them).
- 12-23 09Z (b659ca6): crowds flipped on 37 of 101 resort-days 12-20..22; a student crowds read that changes class from the cam's last read now waits for a second read (eye labels: changed 6/17 right, steady 111/112). Stratton main base, Santa Fe: pans. Collect 51295578643 green (night).

- 12-24 17Z (1a44939): student "snowing" above 5 C at the frame's minute with no snow forecast is held (falling-temperature fronts; Appalachian fog published "snowing"); replay 10 reads, 0 snow by eye.
- 12-24 21Z (ae42e80): student "new snow" after a warm rain day held while under 3 mm of snow is forecast since the last hour above 5 C (Appalachian published "light new snow" over made snow at 19-20Z; 2 passes retracted). Replay 6 held, 6 of 6 no snow by eye; live 21:17Z: 3 Vermont holds, all rain.
- 12-26 01Z (7acbf3c): Caberfae Peaks gets 2 new streams from its page (old one frozen since 12-19, other lens snowed over); outlook at 7 days except one evening pass per zone (S12 c closed).
- 12-26 17Z (f9dd9f8): Caberfae's 2 new streams (added 01Z) served one daytime frame all day, unchanged with lifts running: retired. Collect 51981271458 green; Caberfae reads from DYIAd (good cover).
- 12-27 01Z (34cf54a): 4 dead cams retired (Copper terrain park, Solitude x2, Sierra qTZY); collect 52036199067 green, 82 published. Targhee x3, Pebble Creek, MRG m31 still frozen, kept to 01-03.
- 12-28 09Z (3c3b3af): S7: Snowbird db2a retired (frozen); robots 36 hosts ok.
- 12-29 01Z: S1 crowds people-count test CLOSED (147 blind midday frames 12-26..28): candidate busy 17/19, normal 30/34 (bar 90%), shown 112 vs v5 113; v5 stays.
- 12-28 21Z (128a4e3): S6 frozen re-check: Sundown, Whaleback, Pebble jB87 still frozen; Pebble Creek's new stream cnggDSaCJJM replaces frozen t_iu (unpublished); collect 52388430612 reads it. Next 01-04.
- 12-29 17Z (cc9d39e, DR5): API-off student "new snow" is "heavy" when NOAA's 24 h analysis has 3 in.+ (was always "light"; 1,648 of 4,386 light reads since 12-19). Collect 52572020511: 10 reads sized, Killington/Sugarbush/Wildcat heavy; Hunter/Windham carry pre-fix light up to 3 h.
- 12-30 01Z (45c36c2, DR6): `observed_snow` carries `issued_at` (NOAA Last-Modified) and `settled` (6 h+ after period_end); before settled, student "heavy" needs 6 in. (98% settle 3+), after 3 in. Collect 52652414424 green.
- 12-30 17Z (S16): unsure student "new snow" with NOAA 0 had snow forecast every time (50 reads, 16 days since 12-20); by eye mostly right (Powderhorn, White Pass new): no hold added.
- 12-30 21Z: SC8 weekly check: Grand Targhee's 3 cams still one image each since 12-09 (84 fetches since 12-27); told the pages side to use 12-30 as check date (family-tripwise d6bd8b1c3). Ski Apache still frozen since 12-28 19Z; Pebble cngg black.
- 12-30 05Z: Pebble Creek (unpublished) new stream cnggDSaCJJM all black (frame value 0) since 12-29 10Z, daylight too; old t_iu frozen: no source; re-check with S6 01-04.
- 12-24 05Z: Grand Targhee's stills frozen since 12-09 and its live views now a signed player: no source; told the pages side (SC8). Pebble Creek frozen since 12-23; Plattekill (unpublished) since 12-24 05:18Z, health now says so through failed fetches (811a98a).
- 12-29 21Z (0322cf4, SC9): NOAA's 24 h snowfall analysis is rerun about hourly; first issues moved 3 in.+ on 103 of 2,345 resort-periods (Hunter 16.1 -> 5.0 on 12-29). Refetched every 2 h, not 6; collect 52615684380: Hunter 4.3, Kirkwood 3.8, Cannon 3.1.

## Owner
- FEED_TOKEN expired 2026-12-15: no longer urgent, it only writes the backup copy of the feed. Renew when convenient. LAB_TOKEN: 2027-11-24.
- API credits: off since 12-04; the student reads alone, so no accuracy checks, no stake reads, and 31 resorts cannot qualify for the pages until topped up.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
