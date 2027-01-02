# Snowcam queue (top to bottom; the health issue and data requests come first)

## S18 last_read after sunset (DR7, 12-31): CLOSED 12-31 22Z, flags live
Pages head `last_read` "Last daylight look"; 907 of 1,674 resort-days' last cover value was read after sunset (sun to -11.8 deg). lab/last_read_twilight.py (12-05..12-31): vs next morning cover 93.9% (after-sunset last) vs 92.8% (pre-sunset last), guns 87.7/87.6, new snow 91.8/92.7; differ on 14 of 907. 7b279c9: kept, `after_sunset: true` per field and on the block. Replay of 12:21Z data: 37 of 51 flagged. Answered (family-tripwise ad11a3e0e).
12-31 22Z CLOSED: feed 22:23Z (collect 53047173619, green): 20 published last_read blocks, 45 values, 6 flagged; each flag checked against the sun at its read_at (astral, -0.833 deg): 45 of 45 right. Blocks flagged: Jay Peak, Attitash, Wildcat (21:21Z reads); Killington/Hunter/Stowe 21:21Z still before sunset. $0.

## S17 Boreal's frozen streams (12-31 05Z): CLOSED 12-31 17Z, both streams live
Health 12-31 03Z: Boreal (published) no read since 12-30 00:18Z; both YouTube stills one image since 12-30 10:18Z. yt-scan saw no IDs: rideboreal.com is a Gatsby site, players load by script; the IDs are in /page-data/<path>/page-data.json. Base-area cam page: Dd2TT1lL36c (same lift-loading view by eye, live) + 2nfHWYFy0O4 (opening-day promo); snowstake page: pL_O2jkZxos (grey, unchanged for 20 min at 05:30Z: snowed lens or frozen).
8a31f3d: ytscan reads Gatsby page-data when the HTML has no IDs; per-cam `cam_page`; resort `yt_ignore`; both Boreal cams `follow: true` on their own pages. 168 tests pass. Collect 52907077165: yt-follow moved vr2d -> Dd2TT1lL36c, ndCC -> pL_O2jkZxos; night, no read yet. $0.
NEXT (first run after 16Z): Boreal reads again from Dd2TT (moved gate passes?); pL_O2 live or stale-held (if frozen, follow re-checks its page every 12 h). Stevens Pass/Crystal forecasts (empty XML) failed again at 06:15Z, fetched fine at 07:19Z: transient, closed.
12-31 17Z CLOSED: frames from Dd2TT and pL_O2 change every pass (phash). Dd2TT by eye 17:15Z: the same lift-loading view in a heavy storm (NOAA 20.5 in. 24 h, 14.5 in. forecast today); pL_O2 a flat grey frame (snowed lens). Both held by the visibility gate (ratios 0.06-0.19 and 0.04); collect 53006833885 feed 17:23Z: Boreal 'no clear view' with observed_snow. Profiles/references are the old views: rebuild when API credits return (S0e). No change, $0.

## S13 Stream cams without apt (12-22): CLOSED, live in collect 51171273654
The 19:22Z and 20:17Z passes lost all 11 HLS stream cams (Appalachian, Massanutten, Ski Cooper, Spirit Mountain, Bryce, Cataloochee: 6 published resorts "no clear view") because `apt-get install ffmpeg` hit the step's 4-min timeout (earlier
passes 12-19..12-21: 11 to 38 s; 12-22 07:17Z 121 s). 5703c5b: the pass takes a static ffmpeg 9.0.2 (https + HLS) from PyPI's imageio-ffmpeg 0.8.2 wheel, kept in the Actions cache (.github/scripts/static-ffmpeg.sh); apt only if that fails.
Collect 51171273654: step 2 s, all 11 stream cams fetched (only fetch failure: Copper terrain park 404, known), 4 of the 6 resorts read again, cache saved. lab-scan-video.yml still uses apt (lab only). NEXT: none; if "trying apt" shows in a log, look.

## S9 Feed without an expiring token: CLOSED 12-20
Pages side wired the second address (8928763e, 12-19); 5 live pages checked 12-20 01:10Z: all fetch this repo's `feed` branch, Alta shows the 00:18Z read. 9a3942d: a refused push to the
backup (snowcam-feed) is a warning; health reports `feed_stale` (pages' copy over 4.5 h old) and `feed_backup` (backup over 24 h old). Collect 50563477291 was the first green pass since 12-15.

## S16 Unsure "new snow" where NOAA has none (12-30 17Z): CLOSED, no change
Asked by the 16:22Z feed (Windham, Wildcat "light" at 0.72-0.88 sure with NOAA 0.0). lab/new_snow_noaa_bands.py, student reads 12-20..12-30 that no rule held: under 0.90 sure with NOAA none 50 reads / 16 resort-days (vs 1,180 / 285 with 1 in.+); every one had 1 mm+ of snow forecast in the 24 h (else the 12-20 rule holds it). By eye, 12 frames of 9 of the 16 days (snowcam-lab day zips, read known): Powderhorn 12-23 (11-14 mm forecast, NOAA 0) and White Pass plainly new; Holiday Valley 12-25 / 12-29, Hatley 12-25 dustings; Cindy's Run can't tell (gun fog). NOAA's cell misses small and upslope snow, so it is no hold signal while snow was forecast. Windham 16:18Z (5 mm forecast overnight): snow on trees and roofs, can't tell new from 12-29's.

## S15 NOAA version time (DR6, 12-30): CLOSED, live in collect 52652414424
- 45c36c2: `issued_at`/`settled` in observed_snow; early-issue heavy from 6 in. Real Last-Modified lands from the next refetch (02Z).

## S14 NOAA snowfall reruns (12-29): CLOSED, live in collect 52615684380
NOHRSC reruns each 24 h file about hourly (Last-Modified of 12-29 12Z: 20:17Z; 12-28 12Z: 18:41Z next day). Feed history 12-19..12-29: 103 of 2,345 refetched resort-periods moved 3 in.+, 106 crossed the 3 in. DR5 sizing line (12-29: Hunter 16.1 -> 5.0, Windham 11.9 -> 3.5). 0322cf4: OBS_REFETCH_H 6 -> 2 (390 KB file, ~12 a day, $0); pages told (SC9). NEXT: none.

## S12 Ski-day outlook (12-21): live in collect 50810581296 (13:28Z), 113 of 113 resorts
12-28 01Z item (b) CLOSED (lab/forecast_skill.py, feed history 12-22..12-27, $0): high within 5 F at 1-day lead 99.4% (713 resort-days), 2-day 99.2% (593), 3-day 97.9% (473; 10 miss by 5 F+, under the 1-in-10 bar), median 1, bias -0.1/-0.4/-0.6 F. Wind chill within 5 F 96/92/89%; wind within 5 mph 97/94/91%. 'Likely rain day' 3 days out: 32 said vs 39 same morning (27 both). Snow per day (first 3 days) 2-day lead: 1 said 0 got 2 in.+, 2 said 2+ got 0. Nothing to tell the pages side; S12 has no open items.
9539e17: `forecast.days` (contract: resort-conditions-pages.md; data request SC6), up to 7 days, 9 am to 4 pm local: temperature, wind chill, wind, gusts, chance, rain or snow; snow per day for the first 3; `elev_ft`. Same page as before, no extra request, $0. A fault in these series never
costs the forecast itself (log line "no ski-day outlook"). Against the NWS daily highs, 12 resorts x 7 days: 77 of 84 within 3 F, never above. Feed 325 -> 536 KB, 22 -> 39 KB gzipped.
Checked on the way: (1) every resort's map point by the forecast cell's elevation against base and summit (operator's knowledge, not looked up): all on the mountain or within about 400 ft of the base, except Sandia Peak (cell 7,717 ft, about 1,000 under its base; unpublished: move the point before it publishes).
(2) `snow_next24_in` in the feed of 12-16..12-20 against NOAA's analysis, 1,008 resort half-days: none forecast 0.05 in. fell on average, 1 to 3 in. 1.65 forecast / 2.04 fell, 6 in.+ 11.8 / 9.3; single storms miss by 5 to 20 in. (Timberline 27 / 6, Bridger Bowl 2 / 18).
12-21 17Z (9d5ef8e) item (a) CLOSED, and (1) above corrected: checked against the base and top in Wikipedia's articles (lab/map_points.py; 96 resorts have both), Sandia Peak was 961 ft under its base, Lookout Pass 445 and Powderhorn 395 (both published), Mount Peter about 220
(base worked out from its top and a 450 ft vertical from the operator's knowledge). Moved to the articles' coordinates: cells now 9,478, 4,738, 9,298 and 850 ft, live in collect 50855832682. Left: Canaan Valley, Appalachian, Pajarito within 130 ft of the base, Caberfae Peaks 92; Afton Alps' flag is a wrong top in the article.
No published base found for 13 others (Hunter, Holiday Valley, Caberfae, Jack Frost checked by hand under other titles: fine); their cells look right from the operator's knowledge only.
NEXT: (a) done; (b) 12-28: daily temperature forecast one and three days out against the later hours; (c) watch that days stay at 7 when a refetch fails.
12-23 05Z item (b) tool built early: lab/forecast_skill.py (feed branch history, no network, $0) compares each day's outlook made 1, 2, 3 days ahead with the last one before 9 am local that day (forecast vs later forecast, not measured).
First day with a 1-day lead, 12-22, 113 resorts: high temp within 3 F at 113 of 113 (median 1, bias -0.15), wind chill within 3 F at 102 (within 5 at 109), wind within 3 mph at 108; rain named 8 and 8, same resorts; "likely rain day" (60%+) 0 vs 2 (Caberfae 47 -> 61%, Lutsen 56 -> 61%: line crossings); snow 0 misses.
NEXT: 12-28 run `python lab/forecast_skill.py` for 2- and 3-day leads (first 3-day lead: 12-24/12-25); if a 3-day high misses by 5 F+ on more than 1 in 10, tell the pages side to say so beside days 3-7.
12-24 01Z early look, 2-day lead (12-23, made 12-21, 113 resorts; feed history only, $0): high within 3 F at 108 (95.6%), within 5 F at 112, median 1; wind chill within 3 F 85%, within 5 F 95%; wind within 3 mph 90%; 'likely rain day' 27 said vs 26 same morning (25 both); snow 0 misses. 1-day lead now 233 resort-days (12-22, 12-23): high within 3 F at all 233. So far nothing to tell the pages side; first 3-day lead (12-24) is complete after its 9 am mornings.
12-25 05Z first 3-day lead (12-24, made 12-21, 113 resorts; lab/forecast_skill.py, feed history, $0): high within 3 F at 83%, within 5 F at 97% (3 of 113 miss by 5 F+, under the 1-in-10 bar), median 2, bias -1.2; wind chill within 5 F 83% (p90 7 F, no bias); wind within 5 mph 89%; 'likely rain day' 29 said vs 31 same morning (26 both) on the Eastern front day. 2-day lead now 233 resort-days: high within 5 F 98.7%. Nothing to tell the pages side yet; 12-28 run as planned.
12-25 09Z item (c) (3a4c5fc): days fell to 6 every evening, not only on a failed refetch: today leaves at 3 pm local and the page covers 168 h from the hour asked, so day 7's 3 pm hour needs a fetch from 4 pm local. Feed 12-24: East 6 days 20:21Z-21:21Z, Mountain 22:22Z-03:20Z, Pacific 23:22Z-03:20Z (Schweitzer's failed 15Z-03Z fetches changed nothing). Now each resort is fetched once more at the first pass after 4 pm local (about 120 extra NWS page requests a day, $0). Collect 51760949260: green, 120 of 120 at 7 days (no resort past 4 pm yet). NEXT: 12-25 21Z-00Z passes: East, then Mountain, Pacific at 7 days by the 21Z/23Z/00Z passes (Alaska waits for 03Z).
12-25 21Z check of (c): East (47 New York + 3 Detroit) 6 days only in the 20:23Z feed, 7 again at 21:23Z (collect 51849271886, 50 of 50 forecasts); Chicago 6 at 21:23Z as expected. NEXT (01Z run): Mountain/Pacific should be back at 7 by the first pass after 4 pm local (was 22:22Z-03:20Z / 23:22Z-03:20Z on 12-24).
12-26 01Z item (c) CLOSED (feed history, $0): after 3a4c5fc each zone shows 6 days for one pass only: East 20:23Z, Chicago 21:23Z, Mountain 22:21Z, Pacific 23:22Z/23:29Z (was 22:22Z-03:20Z / 23:22Z-03:20Z on 12-24), Alaska 6 at 00:22Z (its 4 pm is 01Z, as planned). The remaining hour is 3 pm-4 pm local, when today has left and day 7 is not yet fetched; pages say "up to 7". Left: (b) on 12-28.
12-22 05Z item (c), feed branch 12-21 13:28Z..12-22 03:20Z (20 passes): no refetch failed; every resort had a forecast in every pass. Days drop to 6 for a few hours each evening by design: after 3 pm local today
leaves, and the 7th day's ski hours are complete only from the next 3-hourly fetch (East 20:23Z..00:19Z, all 113 at 23:22Z; Alyeska 6 from 01:33Z, its last ski hour lies past the page's end). Pages say "up to 7": nothing to fix.

## S11 Weather source (data request SC5, 12-21): CLOSED, live in collect 50779057788 (10:20Z): 113 of 113 forecasts, 82 published
api.weather.gov's robots.txt says "Disallow: /": it is no longer read (aaf84e7). Now forecast.weather.gov's XML page (hourly chance, precipitation, temperature; one request a resort) and NDFD's XML service (snowfall in 6 h blocks to about 60 h; 50 resorts a request; it answers
for the first 100 points only). Neither has a robots.txt; both are asked before every refresh and a closed one stops the fetch. Against the API values 2 h older: temperature, chance and precipitation the same on 98% of 15,000 hours; snow in the next 24 h within 0.5 in. at 108 of 113
resorts, 72 h at 97; snowy() differs at 1. Hours 60 to 72: snow worked out from precipitation and temperature (weather.SNOW_RATIO, 20,606 hours; half-days with snow miss by 0.28 in. at the median, 1.3 at the 90th percentile).
A failed fetch now keeps the last good forecast (it used to drop it from the feed at once); health has a `forecast` finding (9 h without a new one; playbook 9).

## S10 Cam reads after dark (12-20)
12-20 05Z (b647cd0): the feed carries `last_read` (cover, guns, new snow of the day's last reads, each with its time) when a published resort has no live field. First in the 05:15Z feed: 81 of 82
published (Targhee frozen), cover 76, guns 68, new snow 45. Rule picked on 12-05..12-19 (lab/last_daylight.py): the last value matches the next morning on 870/917 cover, 729/789 guns, 482/529 new snow; votes over the day do no better.
Data request SC4: wired by the pages side 12-20 (1e23a081). 12-20 13Z CLOSED: (a) daylight passes 13:20Z..13:30Z: 41 resorts with live fields, 40 with `last_read`, none with both, 1 with neither (Targhee, frozen cams);
(b) live pages at 13:17Z (still dark in the West): Alta, Heavenly and Breckenridge show "Last daylight look at the cams ... Not live"; (c) no carry of falling snow, visibility or crowds: they change by the hour.

## S0 Recurring spend under $100/month (owner 11-29)
11-30 13Z: 7-day window math: if days stay at $3.35, the average passes $3.00 on 12-02 (not 12-04) as 11-23/24 drop out.
11-30: 11-29 was $7.07 ($3.35 recurring); 7-day recurring avg $2.32 but crosses $3.00 by ~12-04 if days
stay at $3.35. Re-checks of the 8 resorts taken off the pages cost ~$0.67/day (171 checks); S1 v0.7 targets them.
Stake reads are slot-bound (61 on 11-29 = 31 cams x 2), so the 110-min snowfall cadence saves little;
Haiku on stakes gave no confident stake_inches in the 11-26 lab (0/15): not a drop-in.
Last 24 h on 11-29: $10.39, of which about $7 one-time onboarding checks (58 new resorts, ends in
1-2 days). Recurring about $3.50/day (~$105/month): Sonnet stake reads $1.50 (116 a day: twice a day
plus every 110 min while snowing), Haiku reads $1.29, storm checks $0.67, spot checks $0.05.
Levers, measure each in the lab before shipping: stake snowfall cadence 110 min -> 3 h; Haiku at
1092 px for stakes vs Sonnet on saved stake frames (lab/cost_experiment.py); stake gate (shadow);
fewer reads of cams that rarely change. Target: 7-day recurring average under $2.50/day, leaving room
for growth. 11-30 owner session shipped calm pacing + stake 180 min + $150 month cap: measure them first. Meter (S2 done 11-29, 547265a): the health line now gives real recurring vs onboarding.
11-28: $8.32 = $3.34 recurring + $4.99 onboarding; 7-day recurring average $2.16/day and rising.

## S0e API-off mode (owner 12-04: out of API credits; ends by itself when topped up)
12-19 05Z (9b79ca3) dry run of the API's return: lab/api_return_replay.py replays the 12-16T13Z..12-19T01Z passes through the real code with the API "on" (readers, checker, profiler stubbed, $0). No crash in any
step, pages keep their reads (81 of 84 published with fields at midday 12-16, live 80 of 82), no spend spike. Found and fixed:
(1) profiles were written after the read, so a cam with a cleared profile sat dark for a pass: now before it (12-16 14:19Z pass 53 -> 58 resorts with fields, 16:19Z 75 -> 79). A billing error there stops at the first call.
(2) the stale-reference rule reset 106 times at 82 cams in 3 days, about 35 a day without end (low light loses a fresh reference too): now at most once a week per cam: 70 resets, 70 cams, falling 28 / 25 / 17 a day.
(3) spot checks from before a resort was taken off took it off again after it came back (Jackson Hole, Schweitzer; Vail next): only checks since count, same bar.
(4) S0d step 4 cuts: storm checks 40 -> 20 a day, late top-ups 30 -> 10.
Projected cost a day: before $2.55 / 2.17 / 2.21, after $2.41 / 1.92 / 1.94 (Haiku reads 0.81, batched checks 0.45, stakes 0.37-0.45, spot 0.13, profiles 0.10-0.14 and falling). Inside $3.00, still about twice the $1 target.
Priced at 12-02/03 averages; stub readers always agree with the checker, so it says nothing about quality.
CLOSED idea: letting the student keep trail/summit frames where only its visibility is unsure (381 Haiku calls on 12-17, ~$0.18 a day). lab/visibility_calls.py on 11-27..12-04 checks: equal on frames where both
answer, but the student also answers where Haiku says "can't tell" (calm, random: new snow 81% vs 94%, guns 86% vs 94%). Unsure visibility is the right signal to call Haiku.
NEXT when credits return: confirm "profile" lines before the read, resets under 6 a pass and falling, and real cost vs the above; then the next lever is stakes (S0d step 3) and Haiku's ~1,600 reads.
12-04 05Z (lab/apioff_replay.py, no model calls): 12-03 replayed as if the student v5 had been the only reader (1628 archived
reads, stakes dropped). Published resorts with a conditions line at 14/16/18/20/22Z: real 56/74/73/77/73, API-off 61/75/76/79/74;
public fields 905 -> 1013 over the 5 hours, same value on 859/884 shared. Lost: a few visibility values; no lifts/lift line ever published.
Vs 12-03 Sonnet checks where the checker answered: cover 221/227, fresh none 152/167, light 35/38, visibility 38/38, precip storm 21/21;
most misses are the checker answering unknown where the student is sure. Caveat: v5 trained on every day incl. 12-03 (in-sample).
12-04 13Z: confirmed. 12:21Z pass "API OFF until 18:20Z", 81 fallback reads, 285 fused values at 37 resorts vs 289/38 at 12-03 12Z; 13:15Z 41.
12-04 17Z: midday holds. Feed 16:22Z vs 12-03 16:22Z: 82 published, 56 vs 58 with a cam read, public fields 209 vs 195 (cover 51/49,
guns 48/41, falling 47/42, fresh 31/23, crowds 29/28, visibility 3/12); 16Z pass 129 fallback reads, $0. Visibility loss = student sure on
84 of 401 vs Haiku 126 of 415 (fog/hazy day differs): no fix. 12-04 21Z: 19:21Z probe still billing 400 (off until 01:21Z). Feed 20:48Z 282 fields / 76 published resorts with a read vs 12-03 20:24Z 206 / 62;
visibility 9 vs 15. Return is safe: checks pick only the last 30 min and keep per-day caps. 12-05 01Z: stake-only resorts (Mt Hood Meadows, Brian Head, Bridger, Greek Peak) go dark while off (no student stake reader, S0b); health labels it. Next: when credits return (probe every 6 h), confirm Haiku resumes. Was: confirm "API OFF until", "student fallback reads: N" in the read log and feed fields per published
resort (~200 expected at midday); fix student-side problems only. Checks pause, so nothing measures quality out of sample until credits return.

12-07 13Z eyeball audit (no model calls; day-2026-12-06 archive, frames viewed by the operator): student snowmaking 'on' 8/8 right (plumes at
Jackson, Bogus, Angel Fire, Eldora, Park City, Telluride x2, Jay), 'off' at 16 Eastern morning frames 16/16 right; 16 random reads right on every
stored field (Keystone snow falling, Whitefish/Seven Springs fog). Only gap: 49 Degrees North plume left unsure (no value, not wrong). Student 'on'
share 0.9-3.6%/day vs Haiku 4-12% (12-01..03): warm week in the East, not a bias seen in frames. Note: bare-grass cams publish as 'thin' (bare->thin map).

12-08 17Z (93dc179, a12b549): moved-view and stale-reference resets clear the cam's profile, and describe-new pauses while the API is off, so 16 cams
at 13 resorts had gone dark (A-Basin "No read", Heavenly mid, Northstar x2, Taos base, Park City x2, Vail Eagle's Nest, Jackson Teewinot...). Cams that
Haiku or the student read before (never stakes or Sonnet-only: Monarch 453840c0 stays out) now get student reads while off, also in the probe pass; Haiku
still waits for the new profile. Collect 48117670336: all 15 read; feed 17:28Z 82 published, 81 with fields, 308 fields (16:24Z 80 / 303). Eyeballed 6
new-view frames: A-Basin summit, Taos base, Northstar mid, Killington (bare grass -> thin) right; Heavenly midstation is now a viewing deck (cover "good"
doubtful; re-profile decides usable once credits return); Terry Peak (unpublished) snowmaking plumes read "off". Also: the stale-reference reset runs
in the first pass after off_until lapses (taos-base 17:19Z) because the probe comes later in the pass; harmless now.

12-08 21Z (caa6844): reference resets (moved and stale-reference rules) count only frames gated since the reference was set (set_at in
metrics.json; older refs keep the 30 h window). Fresh references are lost by the matcher within hours (Taos base reset 17:19Z, "could not
match" 19:18Z; Windham reset 14Z, unmatched every frame after), so with credits back a cam could be reset, and its profile cleared, every pass.
Measured (12-05 12Z..12-08 21Z, sun 8+): 108 of 327 cams "could not match" on 60%+ of frames; their visibility gate fails 9.5% of dry hours
(NWS pop <=10) vs 2.6% at matched cams (wet 27% vs 12%): stale/lighting-sensitive references hold some clear frames. Next (daylight): check
whether the edge-ratio visibility gate should use a few references (morning/midday) or the student's visibility; not lifting the API-off
hold on stale-reference resets (a fresh ref doesn't stay matched).
12-09 01Z (db only, no model calls): not a stale-reference artifact. Visibility fails 12-05 12Z..12-08 (sun 10+): unmatched cams 557, matched 378;
median edge ratio 0.19 vs 0.22 (far below the 0.35 bar, not near it). Where a same-cam read (+-90 min) or another cam at the resort (+-45 min)
gave visibility: unmatched fog 157 / clear 53 (75% fog), matched fog 69 / clear 47. Fog stops the matcher too, so often-foggy cams (Schweitzer,
Stevens Pass, Mount Snow summit, 49 North) land in the "unmatched" group; NWS pop <=10 misses inversion/in-cloud fog. No gate change; a
multi-reference gate wouldn't recover more than the ~13 clear-neighbour fails/day it already shares with matched cams. Closed.

## S0f Stake inches without the API: calibrated-ruler pilot (owner 12-05: "let's train a stake model")
Lab 12-05 on 889 Sonnet-labelled stake frames (20 cams, 44% with 1 in+), test days 11-23+/11-27+, all worse than
repeating the previous Sonnet read (83-87% within 1 in): frozen embeddings (lab/stake_student.py, 67-72%), row
profiles + boosted trees (lab/stake_profile.py, 54-64%), per-cam snow-line height + isotonic fit
(lab/stake_line_trial.py, 40-49%; height vs inches correlation 0.05-0.15). Why: white boards barely change
brightness under snow (the ruler's marks vanish instead); the stake_rois.yaml crops were drawn for the clean-board
gate and miss the ruler foot at some cams (Northstar shows marks 11-25 only); every board differs; cams get
re-aimed; Sonnet's labels are noisy (Snowbird "11 in" = snow on the lens).
Pilot (3 cams with clear numbered rulers: okemo-stake, northstar-snowstake, stowe-snowstake):
1. Calibrate each by eye once from a clean daylight frame: the ruler column (x range) and the pixel rows of two
   marks (e.g. 1 and 10 in) -> rows per inch and the 0-in row. Store in snowcam/stake_calib.yaml with the
   reference frame's phash so a re-aimed cam is detected (skip it then).
2. Per frame: along the ruler column, find which inch marks are still visible (periodic tick pattern per inch
   band vs the clean reference, NCC per band); depth = top of the highest covered band from the bottom.
3. Score against Sonnet on all labelled frames of those cams; ship (API-off mode only, labelled as a model
   estimate) only if within 1 in on 85%+ and never worse than the previous read on snow frames. Then extend
   cam by cam. Until then API-off shows no stake number (current behaviour).

12-05 05Z pilot done (lab/stake_ruler.py, snowcam/stake_calib.yaml; no model calls): ruler calibrated by eye, frame aligned to the
reference by scale + shift on the ruler's top end and the board around it (the marks repeat every inch, so matching marks alone
landed whole inches off), band covered = markings gone (NCC < 0.5 and texture < 0.65 of the clean band), depth = covered bands from
the bottom. Northstar PASSES: 42/43 frames (1 skipped: 22 in storm, lens/board buried), 98% within 1 in vs previous read 81%, snow
frames 96% vs 71%; same before 11-27 (96% / 94%) and 11-27+ (100% / 100%), and stable across every setting tried. Okemo and Stowe
FAIL (snow frames 30-74% vs previous read 80-81%): white ruler on a white platform under haze/glare, and their alignment stays
fragile. Next: ship Northstar only, API-off mode only, labelled as a model estimate: the reference must reach the runner (fetch the
reference frame from the snowcam-lab release, or store its ruler crop in the db), run before stake reads are skipped, store as reading
model "ruler-v1"; then try board-style rulers elsewhere (wide bars like Northstar's) before white-on-white ones.

12-05 09Z: shipping ruler-v1 now would change no page: no resort publishes stake_inches (the feed shows it only where it passed
20 checks; Northstar has 1). Northstar's Sonnet stake reads were all zeroed as "stale" (overlay clock is America/Denver, 60 min
"ahead" of Pacific), so its stake checks never accrued; fixed (clock_tz). Revisit S0f when a stake resort nears 20 stake checks
or the API-off spell outlasts a week.
12-11 01Z: the spell passed a week (since 12-04 12Z); still no page change from shipping: stake checks pause while off and no ruler cam is near 20
(Northstar 1; top stake resorts Okemo 17 (ruler fails), Breckenridge 14, Vail 12). Hold until credits return or a ruler-type cam nears 20.

## S0d Under $1/day all-in, Console-measured (owner 12-03), by about 12-10. Work these in order
Console for_snow: 12-02 $6.46 (Sonnet checks $2.50, Haiku reads $0.85 = 1353 trail + 269 base + 160 summit,
Sonnet stakes $0.77, lab runs ~$1.7, rest spot). 12-03 03Z cuts shipped (initial <=150/day, storm 40/day,
stakes morning + snow every 6 h, student calm share 100%) -> expect ~$2/day. Budget to reach:
reads $0.15, stakes $0.20, checks $0.40, lab $0.15 avg.
1. Meter: log lab-run cost into `calls` (kind lab) so `calls` matches the Console; report the Console-equivalent daily total.
2. [12-04: v5 shipped, see runs] Student v4 (S5 unblocked: 461 storm labels): retrain with Sonnet + storm labels; add heads for base_busyness and
   lifts_moving from Sonnet/Haiku labels. 12-03 13Z: retrain done in the lab (lab/student_v4.py): no gain over v3 (held-out 12-01+ within
   2 pts, visibility +1..+11, fresh-snow snow cases 10/17 vs 12/17), so v3 stays; more labels don't help the linear probe. Skip to routing
   with v3 (heads for base_busyness/lifts_moving only if base cams move to the student). Then routing: the student reads every trail/summit/base frame; Haiku is
   called for a cam at most every 3 h, and only when the student is unsure on a published field or snow is falling
   at that resort; unsure fields carry the last confident value (under 3 h) meanwhile. Readers rule still applies
   (random + storm checks; automatic fallback). Target: Haiku reads under 300/day.
   12-03 17Z (8d28767): calm base cams done. Haiku was hourly on base cams (643 of 1846 Haiku reads on 12-02 were calm base).
   Now Haiku reads a calm base cam at most every 3 h (SNOWCAM_BASE_HAIKU_EVERY_H); frames between get a student reading of the
   snow fields (student >= Haiku on base cams, random checks 14 d: cover 97/95, fresh 99/99, guns 98/96, precip 99/99) with
   busyness/lift line/lifts carried from that Haiku read (carried 1-3 h agrees with Sonnet 91.3% vs fresh 91.3-91.8%, n 1856).
   Collect 47160318669: 84 student reads (41 base), 90 Haiku (16Z pass: 1 student, 109 Haiku). Next: 12-04 compare Haiku reads/day
   and base_busyness check agreement on carried reads; then snowy resorts (781 of 1846 on 12-02): Haiku only while snow is
   falling now/next 3 h instead of the 24 h window (student storm accuracy still behind: lab first).
   12-04 01Z (10ea3f0): done for trail/summit. Split of checks 11-20..12-04 at snowy resorts by forecast snow near the frame (2 h before..3 h after):
   dry frames with the student sure on all fields: storm checks student/Haiku fresh 100/100 (21), precip 100/100 (118), cover 98.7/86.7, snowmaking
   97.4/97.4, visibility 96.4/91.7; random checks same picture (n 196-559). Falling frames stay Haiku (student precip snow cases 9/12 vs 12/12).
   Next: 12-04 daytime confirm "N at snowy resorts with no snow forecast near" in the read log and Haiku reads/day (12-03: 1287); then base cams at
   snowy-dry resorts (106 Haiku reads 12-03) on the same split; storm-random picks now skew to falling/unsure frames (student solo reads aren't storm-picked).
3. Stakes: turn the snow-line gate on (skip Sonnet when the board matches the last read; shadow showed 40-46%
   skips at 6-7% off by 1 in+). One batch lab test: Haiku at full size vs Sonnet on 100 saved stake frames; if
   within 1 in on 90%+, Haiku reads stakes and Sonnet checks a 10% sample. Target: stakes under $0.20/day.
4. Checks: as the 11-26/27 resorts finish their first 100, step INITIAL_PER_DAY 150 -> 60; storm 40 -> 20 after
   v4; late top-ups 30 -> 10. Same D49 bar, reached slower. Target: checks under $0.40/day.
   12-03 21Z (c457521): INITIAL_PER_DAY 150 -> 80 (off-page resorts keep all; 12-03 used 65); published-under-100 share shuffled.
   Next: 12-04/05 confirm checks/day ~150 (80 initial + 30 late + 40 storm) and check-batch $ ~$0.6; then storm 40 -> 20, late 30 -> 10.
   Also seen: Sonnet stake reads average 700 output tokens (half over 600, thinking on the auto-tool path): ~half the stake cost; lab a no-thinking variant.
5. Lab: at most $1 a week, via the Batch API (half price) where possible.

## S0c Student reads alone at calm resorts (owner session 12-02; biggest remaining saving)
Haiku reads were $0.74 on 12-01 (1577). Route trail/summit cams at resorts weather.snowy() is False
(and known) to the student when it is sure on every field it reads; Haiku reads the rest, every base
and lift cam, and every snowy resort. Steps: (1) check which fields fusion takes from trail/summit cams
that the student lacks (lifts_moving, base_busyness, others) and keep those cams on Haiku if any is
published; (2) install the student before the read step and write its answer as a reading
(model "student-v3", conf = probability); (3) make sure random and spot checks sample student-read
frames like any other read (the D49 bar then guards quality automatically); (4) ship at 25% of eligible
frames for 2 days, compare student-read vs Haiku-read agreement on random checks, then 100%; fall back
to Haiku automatically if student-read agreement is 3+ points below Haiku's over 7 days. Target: Haiku
reads under 500/day.
12-02 05Z (faff0e2): steps 1-3 done. (1) trail/summit cams publish only student fields (lifts_moving never published;
base_busyness from base cams only). (2) read step: eligible frame -> student; all-sure -> reading model "student-v3-...", else Haiku.
(3) pick() samples every reading; storm picks stay Haiku-only (calm resorts only here). Guard in code (student.solo_guard, 40+ fields).
Share SNOWCAM_STUDENT_SHARE=0.25 (code default). Next: first daytime pass, confirm "student calm reads: N" in the read log and
student-model rows; 12-04 compare `student-report` last line (student-read vs Haiku-read agreement), then default share 1.0.
12-02 13Z (ba53146): verified daytime (12Z 5 solo reads, 13Z 2). Fixed: solo reads now store only values the pipeline knows (cover good/thin,
which fusion now votes on the public grade; fresh "some", visibility "poor", precip "wet" refused -> Haiku). Before 1.0, also confirm the
guard's student-read n reaches 40 (5 fields checked at 13Z).

## S0b Stake reader without Sonnet (owner 12-01: "we should be able to train a model for that")
Data: 797 Sonnet stake_inches labels on archived full-size stake frames, 20 cams, Nov 15-30
(53% zero, max 22 in). Lab 12-01 (lab/stake_student.py, frozen CLIP+DINOv2 on the board ROI + 4
bands, ridge + zero gate): test 11-27+: MAE 0.86 in vs 1.16 for "previous Sonnet read"; test 11-24+:
0.78 vs 0.72, within 1 in 72% vs 88%. Generic embeddings are not enough. Next: per-cam geometry.
Widen each ROI to the whole ruler; per horizontal band (8-16), compare with the cam's clean-board
reference (stakegate.py NCC) to find the snow line; map line height to inches per cam from the
Sonnet labels (monotone fit). Clean labels first (parse "4", "0.5", drop old garbage, prefer v0.5+).
Ship as: Sonnet only at the morning slot (daily truth) + when the snow line moves by 1 in or more;
model value otherwise, labelled as model read. Target: stake Sonnet reads 69/day -> under 15.
12-01 05Z (8e38649): change gate first (lab/stake_change.py on 808 archived reads, 20 cams): skip when the board region
matches the previous Sonnet read's board (stakegate.vec, global >= 0.90), morning read always, never while snowing:
30% of reads skippable, 9.2% of skips 1 in+ off (Sonnet itself 8% on near-identical boards), 2 real missed gains of 239.
Band-min scoring was worse (8-12% skips). Now logged in shadow (stake_gate_log.change_score/prev_inches; `cli stake-gate`).
Switch on (carry value, labelled) once shadow shows 100+ matched reads with gains <= 1%; saves ~$0.25/day. Together with the
clean-board gate (45/79 zeros caught) maybe ~45% of stake reads. Snow-line regression still needed for the <15/day target.
12-01 09Z (78ae299): snow line (lab/stake_line.py, snowcam/stakeline.py): ruler texture vs the cam's clean boards, height tracks
Sonnet (rho >= 0.8) on 7/18 cams but as a value reader loses to previous read (MAE 0.78 vs 0.58 in). As a gate: 46% skips at 6.2%
off on 11-24+, 15% off in the 11-27 storm week. Replay through record(): line + change gate together 40% of daylight reads, 7.3% off
(5 gains/479). Now logged in shadow (line_height, stake_line_refs; needs 3 clean daylight boards per cam first). Next: read shadow
after 2-3 days; a per-cam isotonic value reader only on the 7 cams that track.

## S1 Unpublished resorts (health #1)
12-26 17Z (f9dd9f8): both new streams retired (usable: false): one daytime image each (phash 81705d85, c296203d) every pass from 01:12Z to 16:18Z and by fetch at 17:10Z with lifts running. Collect 51981271458 green: they are no longer fetched; Caberfae read from DYIAd (moved preset, student): good cover, no new snow; 82 published. v9Kx stays (frozen, held at $0; 12-27 frozen re-check).
12-26 01Z (7acbf3c) health 12-25 'no read' at Caberfae Peaks (published, MI): v9Kx frozen since 12-19 17Z (still on the page), DYIAd lens snow-covered in lake-effect snow (NOAA 2.2-2.6 in per 12 h). yt-scan: 2 new streams on its page, added: North Peak (trail) and Arlo's Deck (base). Collect 51875736012 green, both fetched (night, dark gate). Their thumbs showed daylight at 01:10Z and were identical 10 min apart: NEXT first daylight pass 12-26 (13Z+): do they change? If not, frozen-held at $0; check at the 12-27 frozen re-check.
12-25 01Z (811a98a) health: Plattekill's one still has served one image (Last-Modified 12-24 05:18Z, infrared night shot) with HTML pages and timeouts between; those failed fetches made health miss the freeze. Failed fetches now skipped; health 51699623436: 'frozen on the resort's side since 12-24T06:00Z'. NEXT: frozen-cam re-check 12-27 (Plattekill, Pebble Creek, Snowbird db2a).
12-24 21Z (ae42e80) rain-washed "new snow": Appalachian published "light new snow" (0.94) at 19:22Z and 20:21Z after a day of 7-13 C rain (NWS 83 mm, NOAA 0 in.); the forecast turned to snow at 18Z (1.7 mm by the frame), so the "no snow forecast in 24 h" rules let it through. By eye: fog and a gun plume over made snow, brown grass, bare trees. New in weather.new_snow_doubt (student only): held when the 24 h had a warm hour (>5 C) with rain only, 5 mm+ rain, the frame's hour above 0 C and under 3 mm snow forecast since the last warm hour. Replay 12-04..12-24 (lab/rain_washed_snow.py, 6,080 reads): holds 6, all no new snow by eye (snowcam-lab labels/rain-washed-eye-2026-12-24.json, read known); keeps 3 real (Snoqualmie x2 mix, Winterplace -2 C) and 2 unclear (-1 C). Fitted on those 11 frames. The 2 Appalachian passes retracted. Collect 51668305660: green, 82 published; held live at 21:17Z: Okemo roundhouse, Sugarbush, Mad River Glen (all rain by eye, 3 of 3); Appalachian read again at 21:17Z with 3.4 mm since (over the line; by eye flakes falling at 1 C, roof whitening: plausible). NEXT: next Eastern rain day, look at the "rain day" lines and the kept reads at 0-1 C (Cannon, Smugglers' 12-16 unlabelled). 12-25 13Z (snow after the rain, 12:17Z pass, $0): no rain-day hold fired overnight or this morning, so real new snow went through: Killington "light" 0.968 (by eye: dusting on grass, snow on trees, 6 cams), Jay/Windham "light" unsure; Hunter "no new snow" 0.894 right by eye (bare trees, rain-washed) though NWS stored 3.6 cm for the past 24 h. NEXT: unchanged.
12-24 17Z (1a44939) warm-front gap: Appalachian published "snowing now" at 16:18Z in fog at 7.2 C (16% chance): too_warm wants all three hours above 5 C and the next was 5.0. New weather.warm_at_frame (student, precip_now only): temperature interpolated to the frame's minute above 5 C and no snow forecast in the hour before/of/after holds "snowing". Replay since 12-04 (lab/warm_edge.py): 10 reads, eyeballed with the read known (snowcam-lab labels/warm-edge-eye-2026-12-24.json): fog, rain or gun plume 8, can't tell 2, snow 0; forecast snow keeps the read (Heavenly 12-21). Collect 51632744372 on it: green, 82 published, rule idle (Appalachian 4.9 C at 17:18). NEXT: none; on the next Eastern thaw, look for the "at the frame's time" line.
12-24 13Z warm rain day, 13:18Z pass (no code change, $0): 30 published resorts in NWS rain-only hours at 4-18 C, 52 non-stake frames labelled blind (snowcam-lab 4513b73). Student said "snowing" at none (warm and rain rules idle); "not snowing" sure at 32, 7 with drops seen on the lens: true as "not snowing", it cannot tell rain. Snow cover 29 of 34 right; misses 4 bare terrain cams called thin (none by eye: Bristol summit, Canaan 689f, Seven Springs north face, Whitetail 2) and 1 good called thin. 24 resorts' lines say "not snowing" in steady forecast rain; the pages' outlook shows the rain, so nothing asked of them. NEXT: 12-28 labels; bare-terrain "thin" goes with S1's thin-cover work.
12-24 09Z pre-check of item (a) of the 21Z note (stored NWS hours, 8 am-4 pm local 12-24, no code change, $0): 29 of 82 published resorts have rain-only hours (0.2 mm+, chance 50%+, no snow); 19 (VT, NH, NY, PA Poconos) rain all 9 hours and are above 5 C all 9, so the warm rule holds 'snowing' and guns there first; 'forecast rain, no snow, above 0 C' can fire only where it is 0-5 C: about 1-4 hours at Whitetail, Holiday Valley, Bristol, Seven Springs, Wintergreen, Massanutten, Bryce, Canaan, Hidden Valley. NEXT: (a) in the 14Z-21Z passes, count those lines and look at 5 held frames; a sure 'new snow' in an Eastern rain pass is the case to watch (no forecast snow and the 0.90+ rule).
12-23 21Z (dd065aa) rain hours: student "snowing" where NWS forecast rain only (0.2 mm+, no snow, chance 50%+, above 0 C, hour before/of/after) is held (weather.too_liquid, student only). Blind eye, 116 frames 12-08/09/18/19 (snowcam-lab labels/rain-eye-2026-12-23.json, lab/rain_hours.py): sure "snowing" in such hours: drops on the lens or rain 26, snow 1, nothing falling 1, can't tell 22 (fog, whiteout). Since 12-04 it would have held 49 resort passes (Snoqualmie 31, Timberline 11, Tamarack 4, White Pass 3); history not retracted. Collect 51439514646: green, 82 published, rule idle (no such hour yet). NEXT: (a) 12-24 Eastern rain (36 resorts with rain in ski hours): "forecast rain, no snow, above 0 C" lines; most of it is above 5 C (warm rule); (b) the student never says "rain or mix" (14 of ~30,000): v6 wet class from these labels; (c) Haiku: check in rain hours when the API is back.
12-23 17Z item (a) DONE: first daylight holds. 14:17Z..16:17Z passes held 13 changed crowds reads (okemo-roundhouse 14Z; wolf-creek, snowshoe-boathouse 15Z; 10 at 16Z), all light -> normal as Western bases filled; snowshoe-boathouse's 16Z read agreed and showed. 16:18Z frames of the 10 eyeballed by the operator (snowcam-lab day-2026-12-23, $0): 'normal' right at 3 (Jackson gondola, A-Basin base, Whitefish base), wrong at 4 (Timberline pucci 3 people, CB bar 4, Granby 6, Copper villa a handful: light), unclear 3 (Bogus, CB base in sun glare, Monarch). So holding a class change cost a one-hour delay at 3 and kept 4 wrong 'normal' off the pages: the rule works as meant. No code change. NEXT: (b) and (c) of the 09Z note stay (12-28 labels).
12-23 13Z item (a) of the 09Z note: 12:18Z and 13:18Z passes, 55 student crowds reads at 30 cams, all 'quiet' (early morning) except Stratton h-sgi (pans, exempt): no class change, so no 'held: changed' line yet; correct. Saddleback caza0 held at the gate (no-reference low-contrast rule), Saddleback shows no fog. NEXT: (a) look for the line in a busy midday pass (12-26..12-28 with the labelling).
12-23 09Z (b659ca6) item (b) of the 12-20 17Z note, flips after the 12-20 rules (lab/feed_flips.py, feed branch 12-20 17Z..12-23, published resorts; flip = A -> B -> A in a local day): guns 4 of 203 resort-days (CLOSED: Canaan's 5 a day are gone),
cover 3 of 226, new snow 2 of 127, falling snow 26 of 202 (storm showers, real), crowds 37 of 101 (73 flips: Lookout Pass 11, Sugarbush 9, Stratton 7, Taos 6). Frames 12-22: Stratton's main base cam (H-_sGi4Sbtk) cycles 4 views (run, lift corral, park, lodge)
and Ski Santa Fe's cam 3: both now `pans: true` (no page change today: Stratton's Sun Bowl cam still says quiet when the main cam faces away). Lookout Pass: a fixed cam, a handful of skiers, quiet <-> normal at 0.73-0.88 sure: borderline.
Blind eye labels of 12-17 and 12-21 (snowcam-lab labels/crowds-eye-*), student sure 0.8+: a read that agreed with the cam's previous read (within 2.5 h) right on 111 of 112; one that changed class right on 6 of 17 (the previous value on 7).
New: student.crowds_unsteady: such a changed read is not shown until a second read agrees (student reads only; sweeping cams exempt). Replay 12-19..12-22: 182 of 2,364 sure crowd reads held, cam-level flips 124 -> 55.
NEXT: (a) first daylight pass: "crowds ... held: changed since the cam's last read" lines; (b) the 12-28 crowds labelling also scores this rule (17 changed reads is a small sample); (c) Snowshoe's boathouse PTZ shows a long line on every preset while the student leans "busy" unsure (conf 0): a people-count case for 12-28.
12-31 01Z item (b) CLOSED, no change (lab/crowds_hold_score.py, $0): out of sample, the 147 blind labels of 12-26..12-28 (sweeping cams exempt, as live): sure student reads shown right on 59 of 63 (94%); held (changed class) 11, held read right 8, previous value right 5 (between-class labels count for both), neither 0. Showing the held reads would give 67 of 74 (91%): the hold keeps shown crowds more right at the cost of about 1 in 7 sure reads waiting a pass. Keep.
12-23 01Z, storm-day audit (no code change), Rockies storm 12-22 (NOAA 12Z: Snowbird 7.6 in., Alta 6.5, Breck/Keystone 3.1). (a) of the 09Z note: no "alone held for 3 h" line in the 14 passes 15:17Z..00:17Z;
right, every lone hold was on a wet day. Falling snow on published resorts' daylight passes 13Z..02Z, by the NWS hour: wet (chance 60%+, snow 1 mm+) snowing 157, not snowing 48, blank 104; dry (10% or less) not snowing 901, snowing 3.
Student "not snowing" in wet hours below 1 C: 105 reads (Angel Fire 17, Solitude 14, Park City 10); 24 drawn at random and labelled blind: clear calls not snowing 15, snowing 2 (Solitude nsiitcgabfo 20:22Z at 0.92, flakes on the near lens; Angel Fire base at dusk 0.79), 7 unclear.
Showers come and go inside a forecast hour, so a wet-hour hold of "not snowing" would blank about 6 right reads for each wrong one: not done. A-Basin's base cam leaned "snowing" (stored conf 0) all day in flat light: blank, as designed.
NEXT: if Solitude nsiitcgabfo keeps calling flakes on its lens "not snowing", look at it when the API is back (storm checks).
12-22 09Z (6f10e4e) item (a) of the 12-17 13Z note: fog witnesses per cam, 12-17..12-21. 745 held frames at 91 cams, nearly all on wet days (real cloud). On dry days the 24 h lens rule is too slow (and never fires where a resort has no summit-role cam):
Snowbird db2a whited out from 12-20 15Z (edge 0.07, contrast 12, its 3 other cams passing, NWS 0%) and blanked "clear" on 9 of 13 passes. New: student.lone_fog: a cam held on every daylight frame for 3 h while every other trail/summit cam passes and the chance of precipitation
is at most 20% for 7 h is no fog witness. Replay (lab/lens_fast.py): 20 of 1,045 witnesses freed: Snowbird 10, Bristol 4, Sugarbush 4, Bromley 1, Jackson 1; frames seen: white lens, covered lens, gun mist (Bristol, Bromley, Jack Frost). Wet-day lone holds left alone (Jackson Cody Bowl, Tamarack: summit in cloud).
Collect 51019724038 on it: green, 82 published (night). NEXT: (a) first dry daylight pass: "alone held for 3 h" lines in the log; (b) Snowbird db2a has served one image since 12-21 21:25Z (bright at night): frozen-cam re-check 12-27; (c) held frames are not archived (only read ones), so eyeballing needs the live pass.
12-21 09Z item (b) of the 05Z note, v6 crowds head: tried, a retrained head does NOT help (lab/student_crowds_v6.py: v5's scores plus a ridge correction on the 337 eye labels with embeddings). Trained on 12-17 labels, tested on the weekend: "busy" 25 of 29 against v5's 19 of 20;
with cams held out 32 of 37 against 30 of 32. What the embeddings see at 224 px is the limit, not the number of labels.
Counting people works better (lab/crowds_people.py: YOLOX-s, Apache 2.0, CPU, 1 s a frame, $0): median count 1 quiet, 12, 27 normal, 40, 40 busy. Counts read with v5's scores, cams held out: right on 168 of 174 clear calls (busy 32/34, normal 52/55, quiet 84/85), v5 158 of 174.
But trained on 12-17 only and tested on the weekend: 82 of 90 (normal 33/39), v5 80 of 82. So not shipped. Each cam's usual count (1,920 frames) as a yardstick did not help. The candidate is frozen: snowcam-lab models/crowds-people-candidate-2026-12-21.json (b1162cb).
12-28 17Z part 1 ($0, no code change): 100 midday frames of 12-26/27 (random 50 a day, 42 cams, seed 1228) labelled blind (snowcam-lab labels/crowds-eye-2026-12-28.json, c5ff771): candidate busy 8/10, normal 20/22, quiet 29/31, shown 75/99; v5 busy 6/7, normal 20/23, quiet 32/35, shown 74/99. Busy under the 90% bar and +1 shown: failing so far. Misses: Crested Butte base busy read normal x2, Hunter base and Whitefish Hellroaring normal read busy, Holiday Valley and Windham normal read quiet.
12-29 01Z part 2 CLOSED ($0, no code change): 50 midday frames of 12-28 (same draw rules, 46 cams, seed 1228) labelled blind (snowcam-lab labels/crowds-eye-2026-12-28b.json, 38c55d6). 12-28 alone: candidate busy 9/9, normal 10/12, quiet 12/12, shown 37/48 vs v5 39/48. Both files (147 frames): candidate busy 17/19 (89%), normal 30/34 (88%), quiet 41/43, shown 112 vs v5 113 (busy 13/14, normal 29/35, quiet 44/47). Fails the bar (every class 90%+ and more shown): people-count candidate not shipped, v5 stays. Crowds work rests until labels or a new idea.
WAS: 12-28 or 12-29: label about 150 midday base frames of 12-26..12-28 blind (random, not picked by any model), then `lab.crowds_people count` and `test`. Ship only if every class is right on 90%+ of clear calls and it shows more passes than v5; else close.
12-21 05Z (c1bbde9) crowds half of the 12-20 17Z note's item (b) CLOSED: first busy weekend, 12-19 and 12-20, 128 frames at resorts that show crowds, labelled blind (snowcam-lab labels/crowds-eye-2026-12-21.json; f3b4368; one labeller). Clear calls right:
"busy" 19 of 20, "normal" 28 of 29, "quiet" 33 of 33 (borderline: 1, 7, 2; 1 with no base in view). Most hourly changes are real. Two faults: (1) Wintergreen's lift cam sweeps: "busy" (about 60 in line) and "quiet" (empty run) took turns by the hour on 12-20.
A `pans: true` cam's "quiet" is now ignored, "normal" and "busy" stand (fusion.sweep_fields, any reader); 83 Wintergreen values since 12-14 retracted. (2) Northstar's village cam is an ice rink: no crowds from it (Northstar does not show crowds, so no page changes).
Also tried, NOT built: an unsure "busy" (blank on the page) counted as busy within 2.5 h of a sure one on the same cam. 49 more frames blind: 13 busy, 5 between, 4 normal; without a sure one before it 7, 11, 8. About 3 in 4 clear calls right, under the 90% bar. So the page still shows
no crowds on about 3 in 10 midday passes of a busy weekend. A better head (v6) trained on these 177 plus the 177 of 12-17 is the way to fill them.
NEXT: (a) DONE 12-21 13:21Z and 13:28Z: Wintergreen shows no "quiet" (its sweeping lift cam now also swaps good and thin cover by the view, which blanks cover; look at it with the 12-28 crowds work); (b) see the 12-21 09Z note above; (c) guns flips still open (12-27).
Mt Shasta (no read since 12-19 23Z): its lens or the mountain is whited out (edges 1-2% of the clear-day reference all 12-20): real, nothing to fix.
12-21 01Z (be5543f) snow stakes in deep snow were held as fog: snow smooths the frame to about a tenth of its bare-ground reference. Stevens Pass's stake had not been read since 11-25 (board about 14 to 16 in. deep on 11-26 and 12-19, by eye), White Pass's was held at 16 in.
A stake cam now passes (as degraded) when 4% of its tiles hold strong edges: the ruler stays sharp near the lens. Replay on 1,115 stake frames (11-25..12-21 run artifacts): 60 held -> read, all with a clear lens, ruler in view on 58; the 10 of White Pass's snowed-over
lens (12-20 on) stay held; nothing got stricter. Fogged view-cam frames under 0.15 (292) have 0-3% on 197, so a covered lens is held. Live in collect 50706193886. No page changes now: stakes wait for the API. Also: health lists the five stakes with cleared
profiles (Sugarbush gWPi, Mt Bachelor ORl, Telluride powcam, Monarch 453840c0, Ski Cooper) as paused stakes, not broken cams; item (e) of the 12-20 01Z note DONE.
Health 12-21 01:34Z, new: Angel Fire base cam (afbasearea) frozen since about 12-19 (same image on every daylight frame; its 6 other cams read): add to the 12-27 frozen re-check. Mt Shasta (unpublished): no read in 24 h, see its gate reasons if it lasts past 12-22. 12-22 01Z: real fog/storm on the 12-21 daylight frames, nothing to fix. Stevens Pass: all 5 brownrice snapshots return one image (12-20 midday) since 12-20 21:18Z, frozen on its side (the other 120 brownrice cams change; its cam page now answers with an error page, not retried): add to the 12-27 frozen re-check.
NEXT: (a) with the API back, look at the first Stevens and White Pass stake reads (deep board, White Pass shows only the top marks); (b) White Pass's stake lens snowed over since 12-20 15Z: clears by itself.
12-20 17Z (7ad4926) the student's "thin" cover under 0.90 sure no longer shows. Found from same-day flips in the feed 12-12..12-20 (new snow 2+ changes on 32 of 225 resort-days, cover 10 of 378, guns 31 of 339, crowds 43 of 180).
Sonnet checks, v3 out of sample: "thin" at 0.70-0.90 wrong on 76 of 177 (one Snowbasin cam gave 33 of the misses under 0.90), at 0.90+ 19 of 973; "good" at 0.70-0.90 34 of 362. Live v5, 170 frames blind (snowcam-lab labels/thin-eye-2026-12-20.json; one labeller), clear calls wrong:
9 of 30 under 0.90, 2 of 13 at 0.90-0.95, 0 of 15 above; "good" 0 of 20. 60 of the 90 weak "thin" were borderline or showed no run. It is now a lean: never published, but "good" is blank where it would have won. Replay since 12-04 (lab/thin_floor.py): 174 published passes thin -> blank, none -> good; 84 values since 12-12 retracted.
Also tried: pooling a cam's reads over 3-6 h. Accuracy hardly moves (new snow 86.6 -> 87.4%, cover 92.5 -> 92.9%), so not built.
NEXT: (a) DONE 12-20 21Z (9e2714c): 20:40Z feed has "thin" only at 0.977+ (5 resorts); 7 carried passes retracted (Bear Creek 4, Bristol 3, 17:19Z..19:22Z), in the 21:22Z feed; was: by 20:30Z the carried old-code reads are gone (Bear Creek 0.779, Bristol 0.889 at 17:32Z): no "thin" under 0.90 in the feed; then retract those passes: `python lab/thin_floor.py <db> <feed> 2026-12-20T16:30 out.json`; (b) flips left after the 12-20 rules: guns (Canaan 5 a day) and crowds, look at them in a
week (history of the `feed` branch); (c) with the API back, rerun lab/thin_floor.py's first part on v5.
12-20 09Z (1bd7968) SC4 question CLOSED: old snow read as new. "New snow" at any confidence is held when NOAA's 24 h analysis has under 0.05 in. and none was forecast in the last 24 h (this revisits the 12-19 13Z "not used the other way": NOAA's zero
alone is not enough, Killington 12-19 reported 1 in. at NOAA 0.04 with 5 mm forecast; both at zero is). Resort reports 11-30..12-19: 0 in. on 42 of 44 such days, and on all 5 where the cams said "new". Blind frame pairs a day apart: 1 of 11 clear calls had
new snow in the held group, 4 of 6 where NOAA had 1 in.+ (17 of 34 could not be told; one labeller). Cost since 12-04: 326 of 2,568 published "new snow" passes at 44 resorts (233 blank, 93 become "none"); 110 values since 12-13 retracted.
Caveat: those 44 days are five resorts (Killington 16, Diamond Peak 15, Powder Mountain 8, Targhee 3, Brian Head 2); the 2 misses are both Brian Head, whose reports of 12-05..12-08 look stuck (SC2). NEXT: (a) DONE 12-20 12:17Z: 6 such holds; (b) in two weeks rerun lab/old_snow.py on new reports only.
12-20 01Z (cb1eda2) item (d) of the 12-19 21Z note CLOSED: yes, too low. With no snow in NOAA's analysis the student's "no new snow" under 0.80 sure was wrong on 74 of 256 Sonnet checks (v3 out of sample; 26% and 35% in the two halves);
0.80 to 0.95: 44 of 582; above: 10 of 1,460. Live v5 (its line was 0.70), one frame per cam 12-08..12-18 labelled blind in one mix: 5 of 18 clear calls wrong under 0.80, 2 of 20 at 0.95+ (22 and 4 frames could not be told; small sample, one labeller).
Held now for the student at any analysis; Haiku unchanged. Cost: 70 of 4,700 published "no new snow" passes since 12-12 had no surer cam (lab/no_new_snow_floor.py), retracted.
NEXT: (a) first daylight pass: DONE 12-20 12:17Z and 13:17Z: both new holds seen live (Windham, Killington, Bear Creek, Snowshoe old snow; about 5 a pass under 0.8); (b) with the API back, run lab/no_new_snow_conf.py on v5; (c) frozen-cam re-check 12-27; (d) DONE 12-20: in the feed at 15:22Z (no pass ran at 14Z; not yet there at 13:30Z); was: one more morning of the NOAA 12Z
period's first arrival (12-19: in the feed 14:23Z; SC3 answer); (e) DONE 12-21 (be5543f): the push-only exclusion in health.run_findings removed.
12-19 21Z (3e564dd) item (c) of the 13Z note CLOSED, no change to routing: lab/observed_snowy.py with NOAA backfilled 11-26..12-19. Observed snow as the past in snowy() would move 777 resort-hours calm -> snowy and 283 the other
way (of 21,873). On the checked dry-hour frames only observed snow flags, the student already equals or beats Haiku (cover 64/64 vs 42/64, visibility 68/69 vs 58/69, new snow 30/44 both), so it would only buy more Haiku reads.
Found on the way (lab/no_new_snow_conf.py): the student's "no new snow" is weak where the analysis has a little snow (0.05 to 1 in.). Student v3 out of sample, Sonnet said "new": under 0.95 sure 111 of 256 (43%), surer 17 of 221 (8%);
no snow there: 118 of 838 (14%) and 10 of 1,460 (1%). In both halves of 11-28..12-04. Haiku's 17 of 211: left alone. Now held for the student only. 412 of 11,156 published "no new snow" passes since 12-04 (119 resort-days, 55 resorts); 342 values since 12-12 retracted.
Caveats: the 0.95 line was picked on these frames and v3's confidence scale; v5 is live and has had no checks. Resort reports at 0.25 to 1 in.: new snow on 4 of 7 mornings (too few to settle).
NEXT: (a) with the API back, run lab/no_new_snow_conf.py on v5 reads (the version filter is v3) and move the line if needed; (b) and (d) of the 13Z note stay; (c) frozen-cam re-check 12-27; (d) student "no new snow" under 0.80 sure with no snow there was wrong
on 100 of 357: look at whether its sure line for that field is too low.
12-19 17Z (2522d9f) Donner CLOSED: its webcams page moved to a third new stream ID (lvnuU2RQT5Y, same view, live). `follow: true` cams now look the new ID up themselves after 3 frozen daylight frames, at most every 12 h (table yt_follow);
live in collect 50515664590: moved, gate pass against the old reference, read "good cover". yt-scan also counted night frames as fresh, so it had listed none of the frozen cams in December days; fixed.
Weekly frozen-cam re-check (due 12-20) done with it: Grand Targhee and 2 Solitude cams still on their pages, frozen on the resort's side (since 12-09, 11-26); Solitude's 2 new page IDs are a promo clip and a 404: not added.
Sierra-at-Tahoe qTZY frozen since 11-27, page lists no IDs in its HTML. Item (a) of the 13Z note CLOSED: the 12Z analysis was stored at the 14:19Z pass (not at 13:20Z), early enough. NEXT: (b)-(d) of the 13Z note; next frozen re-check 12-27.
12-19 13Z (0b87ad5) item (b) of the 09Z note, "no new snow" half done, with a better yardstick: NOAA's National Gridded Snowfall Analysis (NOHRSC 24 h totals at 00Z and 12Z, .tif, robots allow it; free; lower 48).
Against resort reports that move (11-30..12-18): 1 in.+ there -> reported new snow on 19 of 22 mornings; under 0.05 -> reported none on 57 of 60. The NWS forecast was much lower at times (Targhee 12-01: 1.2-1.9 in. forecast, 9.3 NOAA, 6 reported).
Published passes 12-04..12-18, 14-23Z, with 2 in.+ on the ground by NOAA: cams "new" 539, "none" 368, blank 452. Alta 12-13 said "no new snow" with 8 in. The eye agreed with the cams on many of those frames (23 of 30 clear calls at 1 in.+
"none"): groomed runs and wind hide it, so a still can't show that none fell. "None" is now held at 1 in.+: 757 of 10,622 passes since 12-04, 125 resort-days at 46 resorts; 578 values since 12-12 retracted.
Not used the other way: with none there the eye still saw snow on 35 of 58 clear frames (older snow on trees, or local snow), so a NOAA zero does not rule out "new snow".
NEXT: (a) when does the 12Z analysis come out (`fetched` of valid 12Z in snow_obs)? If after ~16Z, add the 6 h ones; (b) with the API back, "fresh_snow none" checks: Sonnet can agree on the same frame and both miss it; compare with snow_obs,
not only with Sonnet; (c) storm picks, snowy() and the student's "calm" routing still use the forecast for the past 24 h: snow_obs is the better past; (d) snow guns have no outside number: that half of item (b) stays open.
12-19 09Z (4a72ee3) first check against an outside source: the resorts' own daily reports (family-tripwise tools/page-generation/resort-status.json history, 11-27..12-18, reads within 3 h).
Snow cover agrees: "thin" on 0 of 28 resort-days with 60%+ of the trails open and 0 of 73 at 25-60%. New snow: 17 "new" or mixed against a reported 0; part is stale reports (below), part was ours.
After 72 h with no snow forecast the resorts reported 0 on 22 of 22 days, yet the student said "new snow" at 0.90+ in 64 published passes since 12-04. 29 such frames viewed beside the same cam a day earlier (not blind):
wrong 14, gun-made 5, real or likely 4, can't tell 6. With a 35% or lower chance of precipitation in the last 24 h: 17 of 18 clear calls wrong (lost: Crested Butte bar). Now held at any confidence. 51 passes since 12-04, 28 of them "Looks good".
The 35% line was picked on these same frames. NEXT: (a) after two weeks, or the next dry spell, view the new "held" lines at 0.90+ as a fresh test; (b) the same outside check for snow guns and "no new snow" on days a resort reports 3 in.+
(on 5 of 12 days at 2 in.+ the cams mostly read "none": Powder Mountain 12-06 and 12-16, Grand Targhee 12-06, Diamond Peak 12-04, and Sipapu 12-18, whose report is wrong).
12-30 13Z item (a) CLOSED early with an outside number instead of the eye (lab/held_new_snow_noaa.py, $0): student "new snow" held at 0.90+ since 12-20 12Z, 163 reads on 63 resort-days; NOAA's 24 h analysis before and after the read: none 47, 0.05-1 in. 14, 1 in.+ 2 (Bristol 12-28 20-21Z, rain at 3 C turning to snow after 21Z; Sunapee 12-25 14Z rain day, its 1.5 in. fell that evening): holds right at the time on 61-63 of 63. Published 0.90+ new-snow resort-days: 1 in.+ 262, 0.05-1 in. 55, none 23; the 'none' ones are morning reads (12-13Z) of the previous afternoon's snow (00Z analysis 0.1-4.8 in.) that turn 'none' when the 12Z analysis lands (Holiday Valley, Attitash, Bear Creek, White Pass, Boston Mills): as designed. No change.
Reports that do not move, so not truth: Holiday Valley, Mt Ashland (always 0), Brian Head (19), Sipapu (24): data request SC2.
12-19 01Z (2eb68d2) item (c) of the 12-18 17Z note CLOSED, cause corrected: masking the top and bottom 6% does nothing (1 of 11,590 daylight frames changes; ORB already skips the outer 31 px). The wrong
passes came from bigger logos and weather panels burned into a corner: they repeat pixel for pixel while scenery does not, so matches in such a corner are now left out (lab/moved_overlay_replay.py).
Replay 12-16..12-18: 61 of 11,590 verdicts change, 14 cams touched: Cannon summit 34 of 34 pass -> can't tell (really re-aimed), Mt Bachelor Cloudchaser (gaftc) 10 -> can't tell, 7 -> moved (other views), 10 more
at 6 steady cams -> can't tell; no steady cam called moved. Cannon resets its reference when the API is back (that reset waits while it is off).
NEXT: (a) when the API is back: Cannon summit's reset and new profile in the log (its 75% on new snow and guns was judged with the old view's profile); (b) Cloudchaser sweeps between about 4 views: `pans: true` only once
checks of its other views hold (playbook 5d); (c) Donner mkJE still frozen? yt-scan in 12-19 daylight; weekly frozen-cam re-check is due 12-20 ~17Z (S6).
12-18 17Z (381307f) item (b) below done, and a bigger cause found. 8,870 daylight frames 12-16..12-18 matched again (lab/moved_gate_replay.py): the gate failed 196. The shift was measured at the top left corner, so a 4 degree
roll or 10% zoom about the middle held a steady view all day (Alta, Mt Bachelor, Mt Hood stakes, Sandia tram); now at the centre: 83 pass. 25 "zoomed" ones were collapsed fits or under 20 features: now "can't tell".
88 stay moved (Bear Valley, Dodge Ridge, Schweitzer sweeping; Snowbird 5780 really re-aimed); no passing frame became moved. Eyeballed every changed cam: same view, except Jay Peak and Canaan 6911 (re-aimed, both show slopes)
and one Mt Bachelor gaftc frame that matched on its logo. This matters most with the API back: 3 of those cams are snow stakes, whose reads pause while it is off.
Item (c) CLOSED: okemo-sugarhouse "on" on dry 12-17 and 12-18 shows real plumes behind the slope. Item (d) CLOSED: Buck Hill reads since 15:19Z. Live guns "on" at 16:18Z: 9 of 10 cams fine, Killington a0de is a glare frame (0.82).
NEXT: (a) below, when the API returns; (b) CLOSED 12-18 21Z: Snowbird 5780's reference reset at 17:41Z, it passes every pass since; (c) matcher fits on burned-in captions (Canaan 6758, Mt Bachelor) pass a re-aimed view:
mask the top and bottom 6% of the frame, replayed the same way.
12-18 13Z (e0dbca5) frames held by the moved gate alone: 1,175 daylight ones since 12-04 (about 84 a day, all resorts). 136 of the 240 "zoomed" (1.0) holds are isolated matcher slips. 85 frames at 43 cams of
published resorts labelled blind (snowcam-lab labels/moved-eye-2026-12-18.json; 02b4985): every one shows the resort's terrain; student cover 69 right / 0 wrong, guns 73 / 2. While the API is off they are now read in
full like passed frames (stakes excluded). Of 131 published passes 12-15..12-18 with such a frame, 6 were "No read", 13 lacked cover or guns. Live in collect 50305169703: 3 read, Hidden Valley PA back from "No read".
Same run, held "new snow": when its forecast hold left another cam's "no new snow" as the page's line, new snow lay there in 6 of 18 labelled frames. Such a pass now says nothing (fusion.NEW_SNOW_HELD; about 10 passes a day).
Daylight checks due today, done on the 13:17Z pass: guns "on" right on 18 of 18 frames viewed (16 resorts); 6 of 6 held-frame covers right (Mount Snow x2, Bromley, Canaan, Winterplace, Laurel).
Item (b) of the 09Z note CLOSED, no reference change: scoring edges against the cam's own recent snowy frames (3/7/10 days, p50/75/90) on the 301 labelled held frames leaves readable and unreadable ones overlapping
(best: median 0.51 vs 0.27; a cut that frees 75% of the readable also frees about 30% of the unreadable). The ratio drops within one day with the light (Stratton ahch 0.41 at 13Z, 0.18 at 17Z).
NEXT: (a) when the API is back all the API-off reads of held and moved frames stop and Buck Hill goes dark again: decide from its first checks whether Haiku should read frames the student's held rule admits; (b) matcher slips:
raise MOVED_MIN_INLIERS for the zoom branch only, replayed on saved frames, so the gate is right with the API on too; (c) okemo-sugarhouse wet-lens guns, still open; (d) Buck Hill
was really murky at 13:56Z (viewed; held, right): look for it in "held frames read" from the 15Z pass on; (e) Liberty's plaza cam votes "thin" (lawn in front, slopes far behind): agrees with the runs now, watch it after snow.
12-18 09Z (3eb2411) Buck Hill was not "low cloud or wet lens" (12-14 and 12-17 notes): its only cam shows a groomed slope; the reference is bare ground, so smooth snow scored 0.15-0.25 and the student
called it "poor". 678 daylight frames held by visibility alone 12-15..12-17 (113 cams, published); 174 labelled blind: student cover 93 right / 1 wrong of clear calls, 62 not judgeable. Cover 0.95+ and strong edges in
10%+ of the view separates them (4 of the 62 pass); tested on 80 new frames: cover 68 / 0, guns 59 / 1 (snowcam-lab labels/held-eye-2026-12-18b.json; 205095a). Replay: cover none -> good 41, -> thin 4, two flips;
30 "No read" passes filled (Buck Hill 12, Mt Brighton 4, Smugglers 3). A held cam in fog still blanks "clear". Run end to end on saved frames; not yet seen live.
NEXT: (a) first daylight pass (after 14Z): buck-hill in "held frames read for snow cover and snow guns"; (b) the cure is fresh snowy references: 12-08 made cleared profiles harmless while the API is off, so test
on saved frames whether a snowy reference lifts the ratio at the steady cases (Buck Hill, Breckenridge, Stratton) before lifting the hold.
12-18 05Z (9ba05a9) item (b) below done: snow guns vote. Since 12-04 a cam said "on" in 996 passes at published resorts; in 505 the vote said "off" (hunter-mid, Stowe village, Killington, Boyne, Seven Springs...).
232 frames labelled blind, at most 4 a cam (snowcam-lab labels/guns-eye-2026-12-18.json; 368e34d). Outvoted "on", right / wrong / can't tell: 0.90+ 90/4/12, 0.80-0.90 23/7/14, under 0.80 14/7/11. Haiku "on" at 0.90+ vs Sonnet 69 of 69.
Now 0.90+ decides "on"; a weaker outvoted "on" leaves the field blank. 8 cams where Haiku never saw guns and could not tell on 90%+ of 40+ reads give no student guns (Timberline lodge: chimney steam; Sierra 1-ffkh: iced lens).
Replay since 12-04, resorts that publish the field: off -> on 218, off -> none 192, on -> none/off 7, of 11131 passes. 276 stored values retracted since 12-11. "Off" reads beside them: 38 of 42 clear calls right.
NEXT: (a) first daylight pass 12-18 (after 13Z): "no snow guns from 8 cams" line, and look at the frames of 5-10 resorts newly "on"; (b) okemo-sugarhouse said "on" from a wet lens in rain (12-16, 3 of 3 wrong,
one at 0.925): if it repeats on a dry day, block that field there; (c) item (a) of the 01Z note (held frames) is still due in the same pass.
12-18 01Z (0232fb3) held-frame question below answered. 897 daylight frames held by visibility alone (artifacts 12-15..12-17): student clear/hazy with edge ratio 0.20+ on 153 at 46 cams.
107 of them labelled blind, at most 4 a cam (snowcam-lab labels/held-eye-2026-12-18.json; 01712ab), sure student calls: cover 91 right / 1 wrong (Taos ridge, trees only), guns 82 / 1. Now stored, API-off only,
those two fields only (about 4 a pass); a held read stands for its own pass, is never carried and never causes a skip. Replay on 5412 published passes: cover none -> good 38, -> thin 2; guns none -> on 7, -> off 4,
off -> on 3 (Stratton, guns blowing: right), on -> off 1 (Breckenridge 12-16 19Z: one cam "on" outvoted by two "off"). 13 "No read" passes filled.
NEXT: (a) first daylight pass 12-18 (after 13Z): the line "held frames read for snow cover and snow guns: N"; (b) guns: one cam plainly "on" loses a 1-2 vote, though guns on one run are still guns on. Count such passes
since 12-04 and eyeball them before changing the vote; (c) unsure "poor" frames (193) stay held: not judged. Frames of 12-15 leave the artifacts on 12-18.
12-17 21Z (14532c2) "frozen" cams that were live. The stale gate compared a coarse hash only, so overcast slopes and snow stakes looked frozen while clocks, chairs and skiers moved.
456 daylight stale holds 12-14..12-17 with both images kept: 178 byte-identical to the frame before (same edge value), 278 different; 63 of those looked at (one per cam + the closest pairs), all live.
Now stale = same hash AND same edge value (within 0.1%). Replay since 12-10: 1533 of 2525 daylight stale holds released (about 190 a day; 1368 had no other fault), 64 "No read" passes at published resorts
had such a cam (Hidden Valley, Caberfae, Bogus, Crystal, 49 North...). Truly frozen ones stay held (Solitude x2, GT x3, Sierra, Mad River m31, Donner; Wildcat's three since 12-17 03:18Z).
Live: collect 50161560363 vs the pass before: stale 24 -> 11 cams, student reads 136 -> 146. Item (a) below closed: "covered lens, not fog" at Mount Snow fired in 3 passes.
NEXT: the same question for frames held by visibility alone: 609 daylight ones in 27 passes 12-14..12-17 read by the student: sure "poor" 355, sure clear/hazy 13, unsure 241. One frame a cam of the 43 cams it leaned
clear/hazy on: most of 29 seen show the slope plainly (Killington, Monarch, Angel Fire, Stowe midway, Stevens school), a few are smeared or glare (Aspen rsd06c, Sugarbush dr2p, Stratton ahch). Idea: let the student's sure
cover/guns through when it leans clear or hazy and edge ratio >= 0.20 (about 5 frames a pass). Label ~150 blind first (cover right?), frames from the run artifacts (kept 3 days). Buck Hill leans "poor": low cloud or wet lens, leave it.
12-17 17Z (3e24857, c96c029) crowds audited, the 39 published resorts that show it: 177 API-off base frames labelled blind (snowcam-lab labels/crowds-eye-2026-12-17.json; 591cd62).
Clear calls right / wrong: "quiet" (one weekend midday frame a cam) 49 / 2; "normal" 18 / 11, nearly all one step off "quiet" (39 more sit on the line); "busy" under 0.90 3 / 13, at 0.90+ 11 / 1.
Fixed: "busy" needs 0.90; under it a lean that only blanks another cam's "quiet". 13 cams with no base area in view (Sonnet "can't tell" on 80%+ of checks; Stowe's ice rink by hand) give no crowds.
Replay since 12-04 at published resorts: 175 of 5470 passes change (Stowe 148, Stratton 9, 27 of 63 "busy" go); 268 stored values since 12-10 retracted. Stowe shows no crowds now: it has no base cam.
Item (a) below: Mount Snow's Somerset and Sugarbush dr2py9l3md8 are covered lenses, not fog (seen by eye 16Z). lens_covered: held 24 h while a summit cam reads clear = no fog witness.
Item (c) below closed: Copper's sixth cam in daylight is trees, a hut and peaks, no run or lift: not added. Donner mkJE still one image since 12-15 19:18Z (unpublished; its page can't be reached from here).
All six student fields are now audited out of sample. NEXT: (a) next daylight pass: first live "covered lens, not fog" line at Mount Snow (rule is true on the live database 16:18-17:25Z; the 17:29Z frame was held as stale instead, so it has not fired yet);
then covered-lens lines and fog_held per cam (Sugarbush has no summit witness; harmless while nobody votes "clear" there);
(b) "normal" vs "quiet" is the weakest call left: only worth a v6 head if a request asks; (c) Donner: if still frozen 12-19, playbook 5c from a runner.
12-17 13Z (c532ac5) visibility audited, the 21 published resorts that show it: 290 frames labelled blind (snowcam-lab labels/visibility-eye-2026-12-17.json; a8ff8d4).
Student reads: "clear" 101 right, 0 wrong (5 had no distance in view, 1 borderline); "fog" 72 of 80 right, 4 were Boyne's gun plumes, rest borderline. No cut-off change.
The fault was upstream: the edge gate drops fogged frames, so cams below the cloud said "clear" for the mountain (8% of "clear" passes had an upper cam held for fog; part of
those are flat light at Breckenridge, not fog). Now the student looks at held summit/trail frames (about 20 a pass, CPU): sure fog on 63 was 46 fog, 8 covered lens, 2 plume, 7 borderline,
0 clear, so it only blanks "clear" and never claims "fog". Guns on in the same read also drops "fog". 18 published passes since 12-10 retracted (older held frames have no image left).
Daylight checks done: "no snow cover from 16 cams" at 12:17Z and 13:26Z; 16 "no new snow" reads held in VT/NH at 12:17Z, and fresh snow is plainly on the ground there: right.
NEXT: (a) 2-3 days on, count passes blanked per resort from `fog_held`: a cam that is "in fog" on dry days all day is a covered lens (Mount Snow Somerset reads 1.0 on 12-17 13Z: look);
(b) crowds (base_busyness) is the last field not audited out of sample; (c) Copper's sixth cam sheet and Donner's stream, both after 16Z.
12-17 09Z (88f708b) snow cover audited, published resorts: 308 API-off frames labelled blind (snowcam-lab labels/cover-eye-2026-12-17.json; 84d12b7). One daylight frame per cam (200): clear calls
161 of 162 right, 20 near the 70% line or unreadable, 18 with no ski run in view. Under conf 0.90: thin 13 right / 3 wrong, good 10 / 1 (rest can't tell): no cut-off change. Fixed: cover graded on cams with no run. Haiku said
"unknown" there; the student can't. 16 cams by the readers' own answers (student.py no_run_cams); replay 12-04..12-17: Stowe good -> thin on 32 passes, Wisp thin -> none/good 22 (its mini golf), Angel Fire 15, Tamarack 10.
Snow Trails comp: wall and spruce since 12-11 07Z (the moved gate only says "could not match"), `usable: false`; look at it weekly (next 12-24) and put it back when the slope shows.
NEXT: first daylight pass (after 14Z): the "no snow cover from N cams" line, Stowe/Wisp covers in the feed. Left out: cams that show a run at times or far off (Mad River jviq, Sierra 1-ffkh, Boyne plaza, Winter Park town).
Same method next: visibility (published resorts).
12-17 05Z (7d32ef2) "new snow" against the snow forecast, all published resorts. One cam's "new snow" outranks the others, so one wrong read is the page's line and a "Go".
261 API-off frames labelled blind (snowcam-lab labels/fresh-eye-2026-12-17.json; 0d052a7), clear calls, plus Sonnet's checks 11-28..12-03:
  "new snow" under 0.90, none forecast in 24 h: eye 10 right / 16 wrong, Sonnet 4/11 (student) 6/10 (Haiku) -> held. Same with some forecast: 19/7, Sonnet 52/2, 43/0 -> stands.
  "New snow" at 0.90+: 45 random API-off draws 34/2; after three dry days above 5 C 0/3 -> held. "No new snow" with 60 mm+ forecast in 24 h: 11/7, Sonnet 4/10 -> held; 40-60 mm 16/0.
Replay 12-04..12-17: 246 of 1725 "new snow" passes (191 said "Go") and 115 of 9158 "no new snow" dropped; since 12-10 also in `retracted`.
NEXT: first daylight pass (after 14Z): "held: fresh_snow" lines in the collect log, and no loss at resorts where it really snowed. A blanket 0.90 floor was tested and not used: it would
drop 18 right for 7 wrong of the random draws. Not audited out of sample yet: snow_cover, visibility, crowds (crowds: no eye truth; cover next, same method).
12-17 01Z Copper (published): terrain-park poster 404 since 12-09 14:18Z; page scan 49948581661 still embeds the same ID, so it is broken resort-side: leave it ($0), it returns
by itself. Unregistered sixth cam https://img.hdrelay.com/frames/671bcfb507697ecebbaffc13/default/last.jpg: robots allow, new image every ~5 min, 1920x1080. Night sheet
(scan 49951518103): hut, snowy meadow, forest, peaks; no ski run seen. NEXT in daylight (after 16Z): dispatch lab-scan-wide with dir=cam-inventory-2026-12-17-copper, reuse=yes,
tag=-day, look at sheets/copper-mountain.jpg in scan-0-day.zip; add it only if a ski run or lift shows (the student reads it at once on a published resort).
12-16 21Z item (b) CLOSED. 240 more wet-hour frames (NWS chance above 60%) labelled blind (snowcam-lab labels/precip-eye-2026-12-16c.json, c76d3b8): 37 snow, 104 none, 99 can't tell.
By v5 P(snow), clear calls snow/none: <0.1 0/24, 0.1-0.5 8/53, 0.5-0.9 12/25, 0.9+ 17/2 (12-15/16 alone 8/2). The 0.90 cut-off holds; a lean of 0.5-0.9 stays blank, as shipped.
v6 refit (eye labels to 12-14, test 114 labels of 12-15/16, 37 snow): AUC 0.92 at best vs v5 0.90; at 0.90 it finds 9-17 real ones vs v5's 18: not shipped. More eye labels
moved it little twice: don't retry the linear head. A real gain needs flakes the 640 px stills lose (two frames seconds apart, or full-size crops): only worth it if a request asks.
Also donner-ski-ranch mkJEeiPqZfY (unpublished) still one image since 12-15 19:18Z: yt-scan 12-17 daylight if still frozen.
12-16 17Z (ce52a2d) item (b): side effect of the 0.90 cut-off fixed. A dropped "snowing" lean let other cams' "none" win (Stratton 16Z: "not snowing", flakes in 3 of 5 cams).
Unsure leans (P 0.5-0.9), clear eye calls snow/none by NWS chance of precipitation: >60% 13/17, 31-60% 4/28, <=30% 0/24. Above 60% the lean is stored (conf 0, `lean`) and
fusion gives no value instead of "none". Replay: 53 resort passes since 12-04. Live in collect 49859292684: 6 leans, 4 published resorts blank instead of "not snowing".
v6 falling-snow head (lab/student_precip_v6.py; Nov 15-26 frames + eye labels + forecast-dry negatives): AUC 0.93 vs v5 0.91 on 109 later eye labels (45 snow), but at 70% of
real snow caught 3-7 false "snowing" vs v5's 4: no clear gain, not shipped. Don't retry without more labels: about 200 more clear eye calls in hours above 60%, where the doubt is.
Features for the older frames: snowcam-lab branch `emb`; new labels: labels/precip-eye-2026-12-16b.json. First live hold seen (Whitefish 16Z). Ski Cooper's 3 streams back at 16Z: closed.
12-16 13Z: first daylight pass with the new holds (49805668706): 76 student reads, 8 "snowing" stored, all at 0.91+, no "held:" line yet (East only). Re-check
after 17Z. Ski Cooper's 3 streams still 404 at 13:18Z (before sunrise there): look at its cam page if still 404 after 15Z.
12-16 09Z (0b91f1f) item (b), threshold part done: student "snowing" needs 0.90 (other values keep 0.70). Blind eyeball of 288 API-off frames (v5 P(snow) >= 0.5,
NWS chance of precipitation > 10%), clear calls right/wrong at 0.70 37/32 (12-04..12-10) and 38/19 (12-11..12-15); at 0.90 34/19 and 31/6 (about 45% of frames can't be told
from a still). Eye check first: 43 of 45 clear calls agree with Sonnet. Head retrained on the labels + forecast-dry negatives (11-27..12-10): AUC 0.83-0.88 vs v5
0.89, not shipped. Replay of 2759 resort passes: "snowing" 641 -> 481 (142 go blank, 4 "not snowing"), and 60 split votes become "not snowing": spot-check some of those in daylight.
Also check in daylight: all 3 Ski Cooper streams (skicooper.com:8443) gave 404 at the 09:16Z pass 12-16 (night); if still 404 after 15Z, look at its cam page (playbook 4).
NEXT for v6: embed the Nov 15-26 archive too (v5 had those days, this retrain did not), then refit with the labels (snowcam-lab labels/precip-eye-2026-12-16.json).
12-16 05Z (b7b05db) item (b) below, partly done: "snowing" held when the NWS chance of precipitation is <=10% in all of the 5 hours around the frame.
Blind sheets, clearly right / wrong / unclear: student <=10% 3/45/8 (24 from unseen days: 1/19/4), 11-20% 4/7/1, 21-30% 2/5/5, >50% 9/6/13; Haiku <=10% 2/10/4.
NEXT: (a) first daylight pass: confirm "held: precip_now=snow" lines (about 20 a day expected) and no loss on real snow days; (b) 11-50% is still weak: student
fog negatives for v6 remain the cure (use these frames); (c) donner mkJEeiPqZfY one image since 12-15 19:18Z: check in daylight, yt-scan if still frozen.
Slates: snowcam/offline_hashes.txt is the list; add a hash when a new "cam down" picture turns up (12-16 scan of runs held day to night: only Sugarbush's was read).
12-16 01Z (d91f4b0): blind audit of warm reads (no model calls). NWS above 5 C in the hour before, of and after the frame: student "guns on" 0 of 16
right, "snowing" 0-1 of 41 (12-04..12-15); Haiku "guns on" ~3 of 43 (11-29, 12-01), and Sonnet agreed with several wrong ones (Winterplace grass).
Now held as unsure for every reader. NEXT: (a) first warm daylight pass: confirm "held:" lines in the collect log; (b) still open: the student reads fog as
"snowing" below 5 C too (cannon-summit 0.97 in plain fog, killington-2a8b, timberline-palmerbottom): give v6 fog/rain negatives for precip_now and lens-drop/
glare negatives for snowmaking, from these eyeballed frames; (c) Winterplace snowmaking checks from 11-28..12-02 are false agreements.
12-15 21Z (4d7c1c9) done: clear snowy views held as fog. Visibility ratio 0.22-0.35 with strong edges in 40%+ of a 12x8 grid is now `degraded` (read), not
`fail`. Eyeballed on 837 held daylight frames 12-12..12-15: about 2 frames a pass admitted; untouched last sample 7 of 7 readable; Schweitzer fog stays held.
A few lens-smeared frames get in (Smugglers' ktgq, Powder prism112 icicle). NEXT, only when the API is back: (a) read agreement of admitted frames in checks
(gates note 'strong edges in'); (b) the ~20 held reference resets, the real cure: many readable frames still score under 40% (Monarch flats, Vail ch11/ch21, Powderhorn).
12-15 17Z (71c372c) done: panning cams (playbook 5d). Left out, checks of their other views too weak: Mad River Glen wvoq (precip 23/28), Mt Bachelor lyn2
(snowmaking 12/15). Schweitzer 7infy/7vfv/aanm also pan (real fog 12-14); judge them when checks resume.
Killington (visibility 80%), Jackson Hole, Keystone, Schweitzer (snow cover 55-67%), Copper (fresh
snow 76%), Park City, Stevens Pass, Deer Valley, Crested Butte (no snow field at 85% since 11-17/18).
Per playbook 3: find the cam x field that fails most, fix or block it for that cam. Snow cover: prompt
v0.7 shipped 11-30 (4df514f, cover judged on the run surfaces only; lab 77% -> 94%, struggling resorts
56% -> 95%). Next: on 12-01 and 12-02 read v0.7 snow_cover agreement in production checks per resort;
if it holds, these resorts should clear as their re-check windows roll over (~23 checks/day each),
which also ends ~$0.67/day of re-checks (S0). Fresh snow misses are mostly checker 'unknown' vs read 'none'.
11-30 13Z (7bcce9e): off-page resorts now score snow_cover only on v0.7+ reads (same 90%/20 bar, 2+ days), and
cover blocks re-judge on v0.7 checks once a cam has 10, so they can return ~12-02 instead of after the window rolls.
Re-checks counted 220/day on 11-29 (~$0.86/day). On 12-01/12-02 read per-resort v0.7 cover agreement in the collect log.
Also (DR2a): 11-30 d247c84: Sunlight's 3 dead stream-path cams retired (its 3 alias cams remain, incl. the
snow stake); Solitude +5 live page streams (2 stale ones stay, gate-held at no cost); Sierra West Bowl stale on
YouTube's side. Left: Alyeska no read (roundshot dark/pass), Mount Snow 2 cams + Stevens stake held by
visibility: playbooks 4/5. Check 12-01 that the new Solitude cams got profiles and reads.
11-30 21Z (e30170c): Donner no_read fixed (its YouTube stream moved to a new ID, same view); `cli yt-scan` (playbook 5c)
finds frozen YouTube cams and diffs the resort page. Scan 11-30: Boyne (2 stale, 3 new IDs), Caberfae (1 stale, 2 new),
Solitude (2 stale, 2 new), Sugarbush (dr2py9l3md8 off its page but still reads; 10 new IDs) — new IDs are new views (adds
read cost): consider only within S0. Sierra's page lists no IDs in HTML (script players).

12-01 01Z: v0.7 production 11-30: cover 84% overall; Keystone 1/8, Schweitzer 2/9, Deer Valley 1/9, Sunlight 0/5, Killington
22/23, Copper 7/7, Crested Butte 6/6. Misses = Haiku 'patchy' vs Sonnet 'mostly' on thin new snow over grass. v0.8 (c0c912d)
defines stubble through white as thin cover; lab 86% -> 91%, hard 62% -> 76%. Next: 12-01 daytime, per-resort v0.8 cover
agreement (readings.prompt_version='v0.8'); cams still under the bar get blocked by the existing re-judge (10+ checks).

12-01 13Z: 17 new resorts (11-26/28) `stuck:` — health now says why. 16/17 have too few judged snow fields, not low agreement:
Snowbasin 45 checks but fresh_snow 1/20, snow_cover 0/20 (Haiku conf 0.3-0.5 on its far cam, below the publish conf, so not
judged); Beech/Smugglers snow_cover passed on v0.6 but only v0.7+ counts. Single-stake resorts (Hood Meadows, Brian Head,
Bridger, Greek Peak) gain ~2 checks/day: stake_inches 20/20 in ~1 week. Cannon (snow_cover 0/1, precip 38%) and White Pass
(snow_cover 0/1, snowmaking 78%) are the only agreement problems. Mt Shasta no_read 11-30 = rain/fog all day (NWS 95%): nothing to fix.

12-01 17Z: v0.8 production cover 87/93 (94%) to 15:17Z, up from 84% on v0.7. Next: watch unpublished resorts clear (feed 79 published at 17:25Z).
12-01 21Z (4aeba80): per-cam `fresh_snow:low` blocks (reads at conf<0.7 on cams where that band fails the block rule). Unpublished resorts'
snow fields now (window since taken off): Park City cover 14 v0.7+ at 93%, Crested Butte cover 12 at 100%, Jackson cover 6 at 100% -> likely back
as v0.7+ cover reaches 20 over 2 days. Fresh snow stays the weak field: Keystone 14 at 64%, Copper 13 at 54%, Sunlight 11 at 64%; misses are
mostly Sonnet at conf 0.35-0.5 calling dusting/light/unknown vs Haiku none. Next: if they don't clear by 12-03, look at those cams' frames.
12-02 01Z (e8775f1): re-checks now pick only reads confident on a snow field the cam isn't blocked on (or a v0.7 cover block still
under re-judge, <10 checks). Next daytime: confirm re-check count/day drops (~88 vs 128) and every one scores a snow field.
Most absent cover compares are honest: reader conf 0.5 or 'unknown' (Crested Butte 'mostly' 0.5 vs check 'full').

12-02 17Z (fd5d84f): prompt v0.9, cam profile text is layout only (its mid-Nov snow/weather marked out of date) in read and check.
Lab cover 86% -> 98% on v0.8 frames. Next: 12-03/04 read v0.9 production cover agreement per resort (readings.prompt_version='v0.9') and
whether Vail, Keystone, Copper, Deer Valley, Park City, Crested Butte, Jackson return. If profiles still mislead (e.g. role/stake text), consider
re-profiling layout-only (Sonnet ~$0.005/cam, one-time).

12-02 21Z (4844cae): broken checker replies ('<parameter name="value">patchy' in every field, 6 checks) no longer count as misses (rescored).
v0.9 production cover to 20Z: 90/101 (89%), v0.8 90%; by Haiku conf (v0.7-v0.9, unblocked cams) 0.6 band 87% (n 382) vs 0.7+ 99% (n 776).
Off-page misses are mostly Haiku patchy 0.6 vs Sonnet mostly 0.5 (cover) and Haiku none vs checker unknown 0.5 (fresh). Per-cam `snow_cover:low`
(as fresh_snow) would fire on no cam yet (schweitzer 2/9). Next 12-03/04: v0.9 cover by conf band; if the 0.6 band stays <90%, lab the cover
LOW_BAND per cam vs a 0.7 floor (fresh_snow precedent 4aeba80) and count published cover lost.

12-03 09Z (2dc512b): DR3 Vail flip = 1:1 cover ties decided by random set order; fixed (split -> no value). Next daytime: confirm fewer same-day
cover flips (12-02: 49 across 28 resorts; replay suggests most flips are cams entering/leaving the 45-min window or dropping under conf 0.6,
not ties) and watch vail-ch2 cover checks reach the block rule. If flips stay high, consider a 2-pass hold before a cover grade change.

12-05 13Z (2d10e17): Alyeska no_read cause = profile/reference sun floors (10/15 deg) above its December sun peak (6.6 deg); floors now cap at
the day's peak - 2 (min 3). Next: after ~21Z confirm a reference for alyeska-roundshot; when credits return, its profile and first reads (20-23Z).
Then look at killington-48933086 (101 pass frames, no profile) and schweitzer-yt-7infyvwclc0 (3 pass frames).
12-05 17Z: cover flips measured (resort_state, published resorts, snow_cover changes between hourly fusions): 12-02 09:30Z-24Z 68 flips at
38 of 81 resorts; same window 12-03 (after the tie fix, Haiku) 17 at 10 of 78; 12-04 API-off (student) 8 at 6 of 81. Tie fix did it: no 2-pass hold.
killington-48933086 had a profile and 110 Haiku reads to 12-02; its profile was cleared as a new view and it waits for describe-new (API) like Alyeska;
schweitzer-yt-7infyvwclc0 the same. Bogus Basin "No read" mornings = only its stake cam is clear (stake reads pause while API off).

12-05 21Z (60f8bca): stale clear-day references. 37 of 250 cams answered "could not match features to reference" on 90%+ of clear
daylight frames (12-04 05Z..12-05 21Z); the moved refresh only fired on "fail", so they never refreshed. Eyeballed 19 ref/current pairs:
mostly mid-Nov pre-snow refs of the same view; fog or sun-glare refs (3 Killington, Vail Eagle's Nest: visibility gate compares fog
with fog); real view changes: Deer Valley XZjubaPbamE (now lift towers; DV's other cam storm-fogged, so DV gets almost no cover checks),
Taos base re-framed. Now reset from a clear frame + profile cleared, 6 cams a pass, held while API off (dry run on the db: 34 cams).
Deer Valley/Park City/Jackson/Keystone re-check windows (latest 100 since taken off): cover scored on only 4/42/18/10 (Jackson 94% on 18,
Keystone 100% on 10, Park City 88% on 42): they return once checks resume; Deer Valley needs the XZju fix. Next when credits return:
confirm resets + new profiles (~$0.17 one-time), and visibility gate rates at the reset cams (fog refs replaced -> more fog frames held).

12-07 17Z (6a6d952): Windham (published, single cam windham-base) re-aimed to a wider view at 13Z (eyeballed: same base lodge/lifts, zoomed out);
every daylight frame fails moved, and the Brownrice snapshot then repeated itself 14Z-17Z (stale). Stale repeats among the last 3 frames no longer hold the
moved reset. Replay 11-19..12-07: 26 checkpoints at 8 cams would fire earlier (Timberline Pucci, Holiday Valley, Okemo roundhouse...), none new cams.
Next: confirm windham-base "new view: reference reset" in a collect log (needs 6 daylight frames, likely 12-08 morning if the snapshot moves again).

12-09 05Z (6247f3f): Bristol (published, 3 stills) no read since 12-07 20Z: all 3 JPGs frozen on Bristol's side on a night image since 12-07 23:18Z
(same phash every pass, daylight 12-08 'frame too dark' + stale). Health now labels a resort whose every cam repeats one image all day, and never-read
new resorts while API off, as expected. Follow-up: in daylight the feed says no_read 'dark' for such frozen night frames; 'stale' would be truer (check the
no_read order in the feed builder). Bristol reads again when its images update; if still frozen 12-12, look at its cam page.
12-09 09Z (64daec1): done. feed.no_read_reason: stale + dark with sun up -> 'feed frozen'; replay 12-08 daylight: only Bristol changes (22 frames),
night frames unchanged (0 of 650 night dark fails also stale). Collect 48268060373 green, feed 09:14Z (night: Bristol still 'dark', correct).
12-09 17Z (no change): Windham (published, one cam) still 'view moved' since 12-07 13Z: every frame matches the old reference at a steady
0.15 shift (the wider view), but 12-08 14-19Z glare frames were 'could not match' (degraded), so the 30 h window holds the moved share under 90%.
Replayed a looser rule (share of matched frames only, 6+ matched, half the window) 11-24..12-09: 47 resets vs 19, extra ones at preset-toggling cams
(Heavenly mid x4, Bear Valley x5, Stratton, Killington): not shipped. 12-08 frames leave the window tonight, so it should reset at the 12-10 ~14Z
pass if today's 17-19Z frames also fail moved; next run after 14Z 12-10: confirm 'windham-base new view' in the collect log, else look again.
12-09 21Z (db only): playbook 2b on re-check resorts past 100 (current-definition cover checks, blocks applied): Jackson cover 17/18 (94%, needs 20),
Keystone 10/10 (needs 20), Park City 37/42 = 88% (5 misses at cnskibeach/lookoutcabin/mtnvillage, all reader 'patchy' vs checker 'mostly', the thin/good line;
needs 90%), Stevens Pass 18 at 89%, Deer Valley 4. No cam to block (each under BLOCK_MIN misses); all return or not on checks, which wait for the API.
Windham: every 12-09 14-20Z frame fails 'moved' only (shift 0.15), so the 12-10 ~14Z reset expectation holds.
12-10 13Z (1b5ffe7): Powder Mountain's only cam (YouTube) 404 since 12-09 03Z; 4 Prism view cams from its cam page added. Next: once credits return, confirm
profiles/describe for powder-mountain-prism108/109/112/113 and that checks resume (30/100); stake cam prism-cam-00107 can be added when a stake reader runs.
12-10 17Z (60d0906): Windham never reset (12-10 14Z glare frames 'could not match' again: 8/10 moved). Moved share now counts matched frames only while
unmatched are <=25% of the window (replay 11-24..12-10, daylight-pass frames only: 19 -> 34 resets, extras steady new views: Killington 4893 x3, Jay Peak x2, Okemo,
Mt Bachelor, Schweitzer, Stowe stake). Collect 48604112679: windham-base reset 17:28Z. Next: confirm Windham reads + publishes in the feed (18Z+ pass); watch Killington 4893 for churn.
12-10 21Z: confirmed. Feed 20:22Z windham publish true, 5 fields (cover thin 0.97, fresh none, guns off, base quiet, not snowing). Collects 18-20Z: no new resets; killington-4893 PASS every pass. Closed.
12-11 01Z (f473f88): Grand Targhee (published, one cam) 'feed frozen': its YouTube still has served one image since 12-09 16:19Z. Its cam page now also lists
5 seejh.com stills (lazy img data-src, missed by the 11-26 scan). Scan scan-cam-inventory-2026-12-11-gt (48688956192): robots allow, all 200, but same bytes 5 min apart
at night (inconclusive). Added 3 view cams (summit, Habitat/Colter trail, Plaza base; stake + Teton Valley View left out). Collect 48690043839: all 3 ConnectTimeout from the
collect runner (the scan runner fetched them). Next: if the seejh cams still time out at every pass through 12-11 daylight, set usable: false (no workaround); if they
fetch, confirm they change in daylight, then profiles when credits return.
12-11 05Z (9d122ee): the ConnectTimeout was one pass: collects 03:17Z and 05:12Z (48718769971) fetched all 3 (dark). API-off mode now lets the student read
hand-added view cams never read or profiled (16 cams: GT seejh x3, Powder Mtn x4, S6 resorts, Alyeska); only GT is published, the rest stay publish: false.
Next (after ~16Z): collect log 'student fallback reads' > 0 at grand-targhee-seejh-*, frames change in daylight, feed GT has fields; if the student reads a
seejh view badly (e.g. summit infrared), set that cam usable: false.

12-11 17Z (4cbac8a): no student reads at GT: all 3 seejh stills served one image every pass 03-16Z (stale gate, 0 reads). Render 48833298192: the page
asks for them with ?v=<unix time>; probe 48834692878 (bare vs ?v=, 5 min apart): same bytes either way, origin Last-Modified summit 12-09 18:44Z, colter
12-09 18:47Z, plaza 2026-10-24 (pre-season image) -> plaza usable: false. GT's yt + summit + colter all froze 12-09 16-19Z (resort-side outage, likely);
GT stays published with 'feed frozen' / no fields. Same 12-13 rule as the other frozen cams: re-probe Last-Modified; if still 12-09, leave them gate-held ($0).

12-24 05Z GT re-probe (from this session, robots allow, no model calls, $0): all seejh stills still Last-Modified 12-09 18:44-18:47Z (summit, colter, gtrdream, snowstick; plaza and tetonvalley 10-24); YouTube fQiA one phash since 12-09; the channel has no live stream now. The cam page's live views (streams.seejh.com/gtr* -> cams.seejh.ai/embed) play a Cloudflare Stream manifest with a signed, IP-locked token: not usable (sources rule). GT stays published 'No read', the only published resort with neither fields nor last_read; told the pages side (data request SC8, family-tripwise bcd2054). Pebble Creek t_iu (unpublished) also frozen resort-side since 12-23 03Z (one phash day and night). Next: both in the 12-28 weekly re-check.

## S1b DR1 follow-up: stake fields on published resorts
11-30 (39ad4a2): DR1 answered. Vail's "Can't tell" was the field list frozen at its first 100 checks, not
the cam angle; published resorts now gain fields their initial checks pass with current cam blocks (+8
fields at 8 resorts). Left: Vail fresh snow 89% on 36 (needs 90%); stake_inches at Vail has 10 checks
(needs 20) and published resorts get no more initial checks, so stake fields can never qualify late.
11-30 17Z (1b57960): 'late' top-up checks: published resorts past 100 get batched Sonnet checks (4/pass, 30/day,
~$0.12/day recurring) on reads confident on a field under 20 checks, snow fields first; stops at 20 whatever the result.
59 resorts have short fields. Collect 46471096534: 4 late checks batched. Next: 12-01 confirm late results land
(record lines "late") and the first fields join via late_fields; Vail stake ~1 week.

## S3 Family facts drafts for resort pages (owner 11-29) — likely superseded, confirm before working
11-30 21Z: the pages side already keeps dated official facts for all 105 feed resorts in family-tripwise
tools/page-generation/resort-research/*.json (tickets, lessons, opening, getting there; 11-29/30). Drafting a second copy in
snowcam-feed would duplicate it; this session also had no access to agarg21/snowcam-feed (403). Skip unless a data request asks.
33 published resorts have no page because the family layer (lift ticket prices with basis and
date, kids lessons/programs, tubing, opening date, getting there) is researched by hand. Draft it
per resort from official pages (robots, once per URL per week, dated facts, source URLs, "draft,
verify" label) into snowcam-feed `resort-facts.json`; add the contract to the pages spec; tell the
Family Tripwise side through family-tripwise ops/data-requests.md. Never invent a price or fact.

## S4 Official status reads move here (DR2c: open/closed, new snow 24h, base depth where readable)
11-30 21Z: family-tripwise tools/resort-status.mjs now parses new snow 24/48h, base depth and site open/closed (owner D63,
11-30) beside lifts/trails, 81 resorts. Moving it means fetching each status page twice a day until its pages switch; hold
until the owner confirms the move is still wanted (STATE owner:).
Family Tripwise code reads each resort's status page daily (tools/resort-status.mjs ->
resort-status.json: lifts, trails, opening). Move it into snowcam and the feed; Family Tripwise
keeps its own until the feed carries it and its pages switch.

## S5 Student v4 and switch-over (the main lever for scaling within budget)
gate: 400+ storm checks (146 on 11-29 morning, ~150/day while snowy). Storm picks favour frames where
the student and Haiku disagree or the student is unsure (11-29), so each label teaches more. Retrain with Sonnet + storm labels (lab/student_*); add heads for
base_busyness and lifts_moving; then weather-gated routing (student reads alone on non-snowy
resorts when sure; Haiku elsewhere). Switch only by the readers rule in AGENTS.md.

## S6 More resorts
Remaining: Sun Valley, Sugar Bowl, Mt Rose, Bolton Valley, Mountain Creek, Mt Baker, and US resorts
outside the 11-27 list, in search-demand order; stills and unsigned public streams only.
docs/cam-inventory-2026-11-27/ has the scan tools.
12-02 09Z (4cb8c1d): Snowshoe WV added (2 unsigned Wowza streams its own cam pages embed: boathouse base/lift, village trail;
collect 46849932904 grabbed both, dark gate at night; feed 106 resorts). Mountain Creek NJ: one HDRelay cam
(b15.hdrelay.com/camera/6927942e2fc3303fedc919cc/snapshot) serves a 2026-03-17 image, player says offline: re-check weekly.
Mt Baker: no cams on its site. Sun Valley, Sugar Bowl, Mt Rose, Bolton were player-only in the 11-27 scan. Next by demand:
Big Sky/Steamboat/Sunday River/Loon have no public still or stream (11-27); try Holimont, Ski Butternut, Catamount, Thunder Ridge.

12-06 01Z (S6 scan, docs/cam-inventory-2026-12-06, lab-scan-wide 47591815600, no model calls): 60 smaller US resorts (NE day hills near NYC
first, then Midwest/West). 8 robots-refused (403: Trollhaugen, Mt Holly, Middlebury, Alpine Valley, Tenney, Loup Loup, Ski Sawmill, Pine Knob);
most others player-only or no cam page found. Added (fa20455): HoliMont (YouTube), Mount Peter (2 brownrice), Ski Roundtop (3), Laurel (1),
Blacktail (ipcamlive alias), Sandia Peak (2 stills), Pajarito (1): 7 resorts, 12 cams, feed 113 resorts. Not live at scan time (night, re-scan in
daylight): Ski Sundown, Whaleback, Pebble Creek (YouTube frozen), Holimont HDRelay (404). Ski Butternut = rtsp.me (robots disallow). Next when credits
return: profiles (~$0.06) and first-100 checks (~$3, one-time onboarding) for the 7; keep within S0d.
12-06 13Z daylight re-scan (docs/cam-inventory-2026-12-06-day, lab-scan-wide 47653390079, no model calls): Ski Sundown (2zVEuh_7rKk) and
Whaleback (xsYfQH7CTuI) YouTube thumbnails byte-identical 5 min apart in daylight, as at night: streams frozen on their side, nothing to add (re-check
weekly). Holimont page now shows only its YouTube cam (registered); no HDRelay. Pebble Creek left for a Western-daylight scan.
12-06 17Z western daylight re-scan (docs/cam-inventory-2026-12-06-west, lab-scan-wide 47677494580, no model calls): Pebble Creek's two YouTube
cams (jB87-7qoYu4, KjkxXICEIv4) byte-identical 5 min apart at 10am MT: frozen resort-side; Showdown's cam page has no still or stream (player-only).
Nothing to add. 12-06 21Z: of the 12 new cams, 4 were frozen all daylight 12-06 (holimont-yt, mount-peter-top, ski-roundtop-disco/jbar: stale 8-10 of
10 frames, 1-3 distinct hashes); no cost while frozen (stale gate). Re-check with the others weekly; retire if still frozen 12-13. S6 next: onboarding of the 7 new resorts when credits return; re-check frozen YouTube cams (Sundown, Whaleback, Pebble Creek) weekly from 12-13.
12-09 13Z: two published-resort cams also frozen all daylight 12-08 and at 12-09 sunrise (one phash): jay-peak-prism58, mad-river-glen-yt-m31oifdfy-c
(health #1 lists both; stale gate, $0; their resorts read from other cams). Same 12-13 rule: retire if still frozen.
12-12 21Z (db only, 12-12 13-20Z frames): now changing (keep): holimont-yt, ski-roundtop-disco/jbar, jay-peak-prism58. Still one image: mount-peter-top
(since 12-10 00Z), powder-mountain-prism108 (one image since added 12-10), GT yt/summit/colter (12-09). mad-river-glen m31 moved 12-11 21-23Z, then one image again
(stop-start: keep). 12-13 run: retire mount-peter-top and prism108 if still one image in 12-13 daylight; GT re-probe as planned.
12-13 13Z (b21f620): retired mount-peter-top (one phash 12-10 00Z..12-13 12:18Z daylight, mtpeter1 live) and powder-mountain-prism108 (one phash since added, prism109/112/113
change every pass); collect 49114312152 green, neither fetched, feed 13:21Z 82 published / 41 with fields. GT: collect frames same phash to 12:18Z; lab-scan 49113729129
probe ConnectTimeout to copyrighted.seejh.com (robots step), so Last-Modified unread: re-probe once at the 17Z run (GT daylight); if still frozen, leave gate-held.
Next: weekly frozen-YouTube re-check (Sundown, Whaleback, Pebble Creek) in daylight; mad-river-glen m31 one image again 12-12 13Z..12-13 13Z (watch).
12-13 17Z: GT re-probe lab-scan 49138676729 (probe only): all 200, same sha 5 min apart, Last-Modified summit 12-09 18:44Z, colter 12-09 18:47Z, plaza 10-24;
collect frames one phash to 16:18Z (yt too). Still frozen resort-side: gate-held, $0; feed GT publish true, 'No read', fields {}. Re-probe weekly (next 12-20 ~17Z).
12-13 21Z weekly frozen-YouTube re-check (lab-scan-wide 49164304688 day + 49164306946 west, fresh render, tag -1213, robots allow, no model calls): Ski Sundown,
Whaleback, Pebble Creek x2 still byte-identical 5 min apart (frozen resort-side); Showdown page still no still/stream; Holimont yt live (registered). Nothing to add; next re-check 12-20.

12-21 21Z weekly frozen-YouTube re-check (lab-scan-wide 50899810034 day + 50899815249 west, tag -1221, robots allow, no model calls): Ski Sundown, Whaleback and Pebble Creek's jB87 still byte-identical 5 min apart;
Showdown page still no still/stream. NEW: Pebble Creek's page now has a second YouTube stream (t_iuXYcZ9II, base area and lower runs, live) -> added (a47a3ef), publish false. Collect 50902463312: frame passes the gates, student read,
forecast cell 7,457 ft (Wikipedia base 6,360, lift top 8,560: on the mountain), feed 114 resorts, 82 published. Profile and first-100 checks (one-time) wait for credits, with the 7 of 12-06. Next re-check 12-28.

12-22 01Z (94576b8) re-scan of every scanned resort not yet registered (docs/cam-inventory-2026-12-22, lab-scan-wide 50942322368, tag -1222, no model calls, $0): 133 targets, 11 render errors, 6 resorts with live stills.
Added, publish false: Tahoe Donner CA (3 YouTube: 2 runs, lodge; lake and 3 cross-country views left out), Saddleback ME (2 YouTube), Plattekill NY (1 still), Royal Mountain NY (3 ipcamlive aliases), Ski Apache NM (brownrice), Hatley Pointe NC
(ex Wolf Ridge, 3 ipcamlive aliases; the scan found their streams/ paths, the aliases redirect to them). Collect 50945098584: green, all 13 fetched (night: dark gate), forecast cells 7,205 / 2,523 / 2,398 / 1,667 / 10,397 / 3,999 ft (on the slopes or at the base, operator's knowledge),
feed 120 resorts, 82 published. Feed resorts need a page on the pages side (DR2 d). NEXT: (a) first daylight pass: all 13 pass the gates and the student reads them (Royal 6b15 looked like snow on a close lens); (b) profiles and first-100 checks with the 8 waiting (one-time, about $4 for 14 resorts) when credits return.
12-22 13Z (a), Eastern 9 of 13 cams (collect 51055245062, 12:18Z, frames eyeballed by the operator, $0): all pass the gates and the student reads them; Royal 6b15 is a clear view (snow on the stake, not the lens). Right by eye: cover good at all 9; new snow "light" at Royal x2,
Saddleback avmf, Plattekill (NOAA 3.9 / 1.1 / 1.3 in.), "none" at Hatley (NOAA 0.0); Plattekill guns "on" (plume seen), others off. One wrong: Saddleback caza0 is a snow-crusted lens (edges 3.3), read fog 0.98 ("fog up top"); unpublished, and the 6f10e4e lone-held rule
should free it after 3 dry hours (chance 10% or less). NEXT: Tahoe Donner x3, Ski Apache, Pebble Creek in Western daylight (after 16Z); caza0 lens line in the log.
12-22 17Z (a) Western 5 cams (16:19Z and 14:59Z frames eyeballed, $0): Tahoe Donner x3, Ski Apache, Pebble Creek t_iu pass the gates (Western ones from 14:59Z) and the student reads them. Right: cover good at all 5;
visibility (Apache poor in falling snow, Pebble hazy, Tahoe clear); falling snow at Apache and Pebble; Tahoe aqfw guns on. Wrong: Tahoe jc99 guns 'off' 0.93 with one plume up the hill; Tahoe aqfw/jc99 new snow 'none' with NOAA 4.1 in. (snow on trees; the lodge cam says 'some').
Saddleback caza0: not freed by 6f10e4e (its frames were 'degraded', never 'fail': no reference, since it never had a clear frame) and it is the resort's only trail cam, so Saddleback said 'fog up top' all day, dry and clear (NWS 0-3%).
90dd76e: a no-reference frame with contrast < 18 and edges < 6 is held like a referenced one (348 such frames at referenced cams 12-01..12-22: 346 held; 19 of 19 on the 16:19Z pass). Collect 51119775683: green, caza0 held, Saddleback 'good cover, not snowing', 82 published.
NEXT: (b) onboarding when credits return; the two Tahoe misses go to the first-100 checks.

01-01 01Z (88bd08c, health cam findings): Tahoe Donner's webcam page dropped jC99 ("Camera error" black frame since 12-29) and 9c9M (one daytime image since 12-29 16Z);
its deck view is now m2v7qyJfZ28 (same view by eye, dusk frame current). Registered, old two retired. Collect 53067540863: m2v7 PASS, read "good cover, fresh snow" (NOAA 18.4 in.), 82 published.
Hatley hptopofquad 404 since 12-28: page still embeds the same alias, ipcamlive says streamavailable 0 (down resort-side; unpublished, $0). Saddleback caza0 frozen, page JS-rendered.
Both: look again at the 01-04 daylight re-check (lab-scan render for Saddleback).

## S8 Database growth
Raw snowcam.db grows ~7 MB/day (frames.gates JSON 31 of 105 MB). Packed 14.9 MB, so ~2 MB/day: fine for weeks. When packed passes
~60 MB, slim gates JSON on frames older than 3 days to status + sun_elevation/edges (auto_reference and student-shadow need those).

12-09 21Z: packed snowcam.db.gz 26.7 MB (raw 190 MB); ~1.3 MB/day since 12-01 -> 60 MB about 01-03. Slim gates JSON before ~12-28.
12-10 09Z (aaf2dcf): done. `slim-gates` runs every pass (first pass of each UTC day slims frames older than 3 days, then vacuums):
keeps status, sun_elevation/edges/edge_ratio and non-pass checks with values. Collect 48512048057: 97048 slimmed, raw 150 MB, packed 21.6 MB.
Next lever if needed: readings.raw (36 MB table) and resort_state (18 MB).
12-20: packed 33.1 MB, raw 227 MB, +1.2 MB/day since 12-10: 60 MB about 01-11, GitHub's 100 MB in mid February. Biggest: frames 84, readings 46, resort_state 30, student_preds 22 MB. Do the next cut (readings.raw, old resort_state reasons) by 01-05, in a night run.
12-20 13Z (7fc7b40) CLOSED: rows older than 21 days move to the `cold` branch, one file per UTC day, deleted from the live database only after the file is pushed and read back (snowcam/cold.py, .github/scripts/cold-days.sh,
playbook "`cold` lines"). Live: collects 50630126615 and 50631009219 moved 11-16..11-28 (56,256 rows); packed 33.4 -> 29.6 MB. After the first, live + cold held every row of the 12:17Z database; feed, health and checks were identical before and after in a dry run.
It stays well under 100 MB this season: about 0.8 MB a day now leaves as about 1.2 MB comes in (estimate 45-60 MB packed in mid April, mostly readings). NEXT: look at the packed size on 01-15. Lab work older than 21 days needs `python -m snowcam.cold merge`
(the v3 checks of 11-27..12-04 that lab/no_new_snow_conf.py uses go cold 12-18..12-26).

## S7 Weekly (Mondays): retrain from archived embeddings; prune dead cams; cost review
01-02 17Z: Mt Shasta (unpublished, no read since 01-01 00:18Z) by eye, one fetch of its only cam (HTTP 200) at 09Z local, clear sky: the housing glass is iced over (rime blur over the whole frame, sun blob), so the visibility gate is right to hold it. Resort-side, nothing to fix; re-check 01-04.
Each Monday also: `python -m lab.robots_audit` (robots.txt of every host we read; 12-21: 35 hosts, none closed).
12-28 (Mon, 09Z, 3c3b3af): no model calls since 12-03 (API off): no new labels to retrain on, $0 all week (7-day recurring $0.00). robots_audit: 36 hosts, none closed (Alta's bucket 403 on robots.txt, known). Prune: retired Snowbird db2a (one image since 12-21 21:25Z; 6 other Snowbird cams live); collect 52263956465 green, not fetched, 82 published. Caberfae v9Kx changed once (12-26 23Z) since 12-19: kept, re-check 01-03 with Targhee x3, Pebble Creek t_iu, MRG m31. Frozen-YouTube re-check (S6: Sundown, Whaleback, Pebble jB87, Showdown) needs daylight: 12-28 21Z run. NEXT: Monday 01-04.
01-01 05Z (24a7bb1): yt-scan now reads Wix page-data files (Bear Valley's /webcam: empty players, IDs in siteassets.parastorage.com). Bear Valley IjopOQByGiY (published resort, 1 of 2 cams) frozen since 12-30 14:18Z on a 2025-04-04 frame, still on its page, no new ID: resort-side, stale-held ($0); gB2f live. Full scan of 29 YouTube resorts (same run) for 01-04: Tamarack 5 usable IDs and Mt Bachelor 4 not on their pages (frames still change: check by eye before retiring); Sugarbush dR2p gone (10 new IDs); Donner mkjee gone (lvnu new, follow?); Smuggs ktgq gone; Pebble cngg gone (jB87 back). Re-check Bear Valley Ijop 01-04. 01-01 17Z: Boyne Mountain (unpublished) yt:7ZJyX7imL1M 404 since 13:18Z, still on its page (resort-side); its 3 unregistered page IDs are a waterpark, a lit bridge and a selfie bridge, not snow cams; 5 other Boyne cams live. Re-check 7ZJy 01-04, retire if still 404. 01-02 05Z: Mt Shasta Ski Park (unpublished, one cam d398e02c) no read since 01-01 00:18Z: image live (hash changes every pass, HTTP 200) but the visibility gate fails every daylight frame since 12-28 (edge ratio 0.02-0.19; moved: no feature match) and the student stopped passing the held-frame cover rule on 01-01; NOAA 6-10 in. 12-30/31, so fog, snow on the lens or a moved view. Frames are not archived for it; look by eye in daylight 01-04 (check the page for a second cam).
12-28 21Z weekly frozen-YouTube re-check (lab-scan-wide 52386314112 day + 52386317964 west, tag -1228, robots allow, no model calls): Ski Sundown, Whaleback and Pebble Creek's jB87 still byte-identical 5 min apart; Showdown page still no still/stream; Holimont page render found no cam but its registered stream is live (15 images today). NEW: Pebble Creek's page now lists stream cnggDSaCJJM (base area, live) in place of t_iuXYcZ9II (one image since 12-24): 128a4e3 adds cngg, retires t_iu (publish still false). Collect 52388430612 green: cngg PASS, Pebble Creek read 'good cover, no new snow, not snowing', 82 published. Watch: hatley-pointe-hptopofquad 404 since 07:18Z (unpublished). Next re-check 01-04 21Z.
12-21 (Mon): no model calls since 12-03 (API off): no new labels to retrain on, $0 all week (7-day recurring $0.00). Prune: nothing to retire. Dead or frozen on the resort's side: Copper terrain park (404 since 12-09, its page still lists that ID on 12-17), Targhee x3,
Solitude x2, Sierra qTZY; re-check 12-27. Stevens Pass skyline is real fog and storm (it clears between). NEXT: Monday 12-28.
12-27 01Z re-check (database, $0; 34cf54a): retired Copper terrain park (404 since 12-09), Solitude l2X9 + Yblyfl and Sierra qTZY (one image since registered 11-26/27); collect 52036199067 green, not fetched, 82 published. Still frozen, kept: Targhee x3 (SC8, only cams), Pebble Creek t_iu (only cam, since 12-23; replaced 12-28 by cngg, 128a4e3), MRG m31 (since 12-23 03Z; MRG reads from 2 live cams): retire 01-03 if still frozen.
11-30: prune done (d247c84) and health now flags dead/duplicate cams daily. Cost review 11-29 recurring $3.35:
Sonnet checks ~$1.18 (re-checks ~$0.67, storm ~$0.51), Haiku reads $1.13, Sonnet stake reads $0.78, spot $0.10.
Retrain from embeddings not done this week (S5 gate 400 storm checks).
12-07 (Mon): no model calls since 12-03 23:21Z (API off), so no new labels to retrain on (v5 covers to 12-03) and $0 cost all week (7-day recurring
$1.39). Prune: no new dead cams beyond the 4 frozen S6 cams (retire 12-13 if still frozen) and the known stale Solitude/Sierra YouTube cams (gate-held, $0).
12-14 (Mon): still no model calls since 12-03 (API off): no new labels to retrain on, $0 all week (7-day recurring $0.00). Prune: retired mount-peter-top and
powder-mountain-prism108 12-13; GT seejh + yt frozen at origin (gate-held, re-probe 12-20); no other new dead cams. Buck Hill (published, 1 yt cam) 'no read' since
12-12 14Z: 12-13 every daylight frame held by visibility 0.15-0.34 (no precip forecast; 12-12 PM ~1.7 in snow) -> likely snow on lens or low cloud; re-check 12-14 daylight.
