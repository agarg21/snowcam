# Snowcam operator state

run: none
updated: 2026-12-23T05:40Z (health green; S12 (b) forecast-skill tool built, 1-day lead holds; API off since 12-04, billing 400; 7-day recurring $0.00)

## Now
- 120 resorts monitored (+7 S6 resorts 12-06, Pebble Creek 12-21, 6 more 12-22, all unpublished); 82 published in the feed; every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 85 ski pages (12-20).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h (forecast.weather.gov + NDFD since 12-21, not api.weather.gov); storm checks 40/day (12-03).
- 12-04: API-off mode (4f5d3e2, 9323977): student v5 reads alone, checks/stakes/profiles pause, publish states hold (QUEUE S0e).
- Feed: the pages read this repo's `feed` branch first (raw.githubusercontent.com/agarg21/snowcam/feed/conditions.json, built-in token, since 12-16);
  snowcam-feed is the backup (stopped 12-15 12:22Z, FEED_TOKEN). 12-20 (9a3942d): a refused backup push is a warning, not a red pass; health checks the age of both copies.
- 12-16 17Z..12-18 17Z: every student field audited blind and its weak spot fixed; held, moved and frozen frames sorted out (0232fb3, 9ba05a9, 3eb2411, e0dbca5, 2fdbcf0, 381307f). Details: ops/runs/2026-12.md, QUEUE S1.
- 12-18 21Z INCIDENT, fixed (afc88a0, 700df34): a failed data-branch fetch saved an empty database; such a pass now fails before saving (playbook 6b).
- 12-19 13Z (0b87ad5): NOAA's 24 h snowfall analysis (free) is fetched twice a day, held against "no new snow" (1 in. or more) and in the feed as `observed_snow` for 112 resorts (data request SC3). Collect 50492034128: live, 82 published.
- 12-19 21Z (3e564dd): the student's "no new snow" under 0.95 sure is held when NOAA's analysis has any snow (0.05 in.+). Collect 50540440866: live, 4 such holds, 82 published.
- 12-20 (cb1eda2, 1bd7968): unsure "no new snow" and "new snow" with no NOAA/forecast snow are held.
- 12-20 05Z (b647cd0): `last_read` in the feed for dark hours, 81 of 82 published resorts (QUEUE S10).
- 12-20 13Z (7fc7b40): rows older than 21 days go to the `cold` branch (QUEUE S8).
- 12-20 17Z (7ad4926): the student's "thin cover" under 0.90 sure is left blank (wrong on 43% of checks; QUEUE S1). Collect 50656385261: green, 82 published, 2 such leans live. 21Z (9e2714c): the 7 carried old-code "thin" passes retracted, live in the 21:22Z feed.
- 12-21 01Z (be5543f): a snow stake in deep snow is read, not held as fog (Stevens Pass, White Pass; matters once the API is back). Collect 50706193886: green, 82 published. Weekly S7 done.
- 12-21 05Z (c1bbde9): crowds audited on the 12-19/20 weekend: busy 19 of 20 right, normal 28 of 29, quiet 33 of 33. "Quiet" from a sweeping cam no longer counts (Wintergreen flipped by the hour); 83 values retracted. Collect 50733752843: green, 82 published.
- 12-21 09Z (aaf84e7): forecasts come from two open NWS services; api.weather.gov's robots.txt says Disallow (data request SC5). 35 hosts audited, none closed. Collect 50779057788: green, 113 of 113 forecasts, 82 published. Crowds: a retrained head does not help; a people-counting candidate is frozen for a test on 12-26..12-28 (QUEUE S1).
- 12-21 13Z (9539e17): `forecast.days` in the feed: temperature, wind chill, wind, rain or snow from 9 am to 4 pm for 7 days, from the page already read (QUEUE S12, data request SC6). Collect 50810581296: green, 113 of 113, 82 published.
- 12-21 17Z (9d5ef8e): forecast points of Lookout Pass, Powderhorn, Sandia Peak, Mount Peter sat in valley cells (up to 961 ft under the base); moved, and a moved point is fetched at once. Collect 50855832682: green, 113 of 113, 82 published.

- 12-21 21Z (a47a3ef): weekly frozen-cam re-check found a new live stream at Pebble Creek (ID); added unpublished. Collect 50902463312: green, read by the student, forecast cell on the mountain, 114 resorts, 82 published.
- 12-22 01Z (94576b8): re-scan of 133 unregistered resorts found 6 with live cams: Tahoe Donner, Saddleback, Plattekill, Royal Mountain, Ski Apache, Hatley Pointe (13 cams, unpublished). Collect 50945098584: green, all fetched, 120 resorts, 82 published. Stevens Pass cams frozen on its side since 12-20.
- 12-22 05Z: Summit at Snoqualmie (published): both YouTube stills served one pre-dawn frame 12-21 12:18Z..12-22 03:18Z (resort side); live again by 05:10Z (2 fetches 4 min apart differ). yt-scan: no new IDs (page HTML lists none). Reads resume with WA daylight.
- 12-22 09Z (6f10e4e): a trail/summit cam held alone for 3 h on a dry day (other cams pass, NWS 20% or less) is no fog witness: Snowbird's whited-out cam blanked "clear" most of 12-20. Replay 20 of 1,045 witnesses freed. Collect 51019724038: green, 82 published.
- 12-22 17Z (90dd76e): a daylight frame with no clear-day reference and contrast < 18, edges < 6 is held like one with a reference (Saddleback caza0 crusted lens had published "fog up top"). Collect 51119775683: green, 82 published.
- 12-22 21Z (5703c5b): apt timed out installing ffmpeg on the 19:22Z and 20:17Z passes (11 stream cams, 6 published resorts dark); now a cached static ffmpeg from PyPI. Collect 51171273654: step 2 s, all 11 fetched, 82 published.
- 12-23 05Z: lab/forecast_skill.py: 1-day-ahead outlook vs same morning, 12-22, 113 resorts: highs all within 3 F, wind chill 90% (QUEUE S12).
- 12-23 01Z: storm 12-22 (Snowbird 7.6 in.): published "not snowing" in wet hours eyeballed, 15 of 17 clear calls right; no rule change (QUEUE S1).

## Owner
- FEED_TOKEN expired 2026-12-15: no longer urgent, it only writes the backup copy of the feed. Renew when convenient. LAB_TOKEN: 2027-11-24.
- API credits: off since 12-04; the student reads alone, so no accuracy checks, no stake reads, and 31 resorts cannot qualify for the pages until topped up.
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
