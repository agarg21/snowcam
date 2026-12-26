# Snowcam operator state

run: none
updated: 2026-12-26T13:55Z (health green; collects 03:17Z..13:17Z green, 82 published; API off since 12-04; 7-day recurring $0.00)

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
- 12-21 21Z (a47a3ef): weekly frozen-cam re-check found a new live stream at Pebble Creek (ID); added unpublished. Collect 50902463312: green, read by the student, forecast cell on the mountain, 114 resorts, 82 published.
- 12-22 01Z (94576b8): re-scan of 133 unregistered resorts found 6 with live cams: Tahoe Donner, Saddleback, Plattekill, Royal Mountain, Ski Apache, Hatley Pointe (13 cams, unpublished). Collect 50945098584: green, all fetched, 120 resorts, 82 published. Stevens Pass cams frozen on its side since 12-20.
- 12-22 09Z (6f10e4e): a trail/summit cam held alone for 3 h on a dry day (other cams pass, NWS 20% or less) is no fog witness: Snowbird's whited-out cam blanked "clear" most of 12-20. Replay 20 of 1,045 witnesses freed. Collect 51019724038: green, 82 published.
- 12-22 17Z (90dd76e): a daylight frame with no clear-day reference and contrast < 18, edges < 6 is held like one with a reference (Saddleback caza0 crusted lens had published "fog up top"). Collect 51119775683: green, 82 published.
- 12-22 21Z (5703c5b): apt timed out installing ffmpeg on the 19:22Z and 20:17Z passes (11 stream cams, 6 published resorts dark); now a cached static ffmpeg from PyPI. Collect 51171273654: step 2 s, all 11 fetched, 82 published.
- 12-23 09Z (b659ca6): crowds flipped on 37 of 101 resort-days 12-20..22; a student crowds read that changes class from the cam's last read now waits for a second read (eye labels: changed 6/17 right, steady 111/112). Stratton main base, Santa Fe: pans. Collect 51295578643 green (night).
- 12-23 17Z: first crowds holds (13, light -> normal); 10 eyeballed: 3 right, 4 wrong kept off, 3 unclear (QUEUE S1).

- 12-23 21Z (dd065aa): student "snowing" held in NWS rain-only hours above 0 C (eye: 26 of 28 clear calls were rain/drops); idle until the 12-24 rain.
- 12-24 13Z: warm Eastern rain (30 published resorts, 4-18 C): student never said snowing; cover 29 of 34 right by eye (4 bare terrain cams called thin); "not snowing" lines in rain are true, pages' outlook shows the rain (QUEUE S1).
- 12-24 17Z (1a44939): student "snowing" above 5 C at the frame's minute with no snow forecast is held (falling-temperature fronts; Appalachian fog published "snowing"); replay 10 reads, 0 snow by eye.
- 12-24 21Z (ae42e80): student "new snow" after a warm rain day held while under 3 mm of snow is forecast since the last hour above 5 C (Appalachian published "light new snow" over made snow at 19-20Z; 2 passes retracted). Replay 6 held, 6 of 6 no snow by eye; live 21:17Z: 3 Vermont holds, all rain.
- 12-25 05Z: first 3-day outlook lead (12-24): highs within 5 F at 97%, wind chill 83%; nothing for the pages side (QUEUE S12).
- 12-25 13Z: first snow morning after the Eastern rain (no code change): no rain-day or warm hold fired; Killington "light new snow" right by eye (dusting, snow on trees), Hunter "no new snow" right (bare trees, rain-washed).
- 12-25 09Z (3a4c5fc): the 7-day outlook fell to 6 days for 1-5 h every evening (today leaves at 3 pm, page covers 168 h); one more fetch per resort after 4 pm local (QUEUE S12).
- 12-26 01Z (7acbf3c): Caberfae Peaks gets 2 new streams from its page (old one frozen since 12-19, other lens snowed over); outlook at 7 days except one evening pass per zone (S12 c closed).
- 12-26 13Z: Caberfae's 2 new streams (H8eQ0D North Peak, tq-COKf Arlo's Deck) have served one daytime frame (lifts running, crowds) since added at 01Z, through night and dawn; i.ytimg static thumbnail = _live one. Stale gate holds them (no harm); the 13:17Z pass read Caberfae from DYIAd (moved preset, student): good cover. Re-look after lifts open (17Z run); if still frozen, retire both.
- 12-24 05Z: Grand Targhee's stills frozen since 12-09 and its live views now a signed player: no source; told the pages side (SC8). Pebble Creek frozen since 12-23; Plattekill (unpublished) since 12-24 05:18Z, health now says so through failed fetches (811a98a).

## Owner
- FEED_TOKEN expired 2026-12-15: no longer urgent, it only writes the backup copy of the feed. Renew when convenient. LAB_TOKEN: 2027-11-24.
- API credits: off since 12-04; the student reads alone, so no accuracy checks, no stake reads, and 31 resorts cannot qualify for the pages until topped up.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
