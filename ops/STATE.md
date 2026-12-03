# Snowcam operator state

run: none
updated: 2026-12-03T14:45Z (scheduled run: S0d step 2 student v4 retrain, no gain)

## Now
- 106 resorts monitored (341 cams, 330 usable); 74 published in the feed (11-30 01:25Z); every resort carries state/lat/lon/tz (ed73166); familytripwise.com has 31 resort pages
  (the other published resorts wait for the family facts layer, QUEUE S3).
- First reader: Haiku 5.5. Student v3 (CLIP + DINOv2, CPU) in shadow. 11-29 report: random checks
  student >= Haiku on every field; storm checks (146) student behind on visibility 78% vs 88% and
  falling snow 8/11 vs 11/11. Not ready to switch.
- Weather: NWS forecast per resort every 3 h; storm checks 40/day (12-03).
- Spend history 11-27..11-30 in ops/runs/2026-11.md; 7-day recurring avg $2.68/day on 12-02 ($4.22 = $2.60 recurring + $1.62 onboarding; budget $3.00).
- 12-01 17Z (672226c): snowcam.db reached 100.4 MB; GitHub rejected the 16:00Z and 16:17Z saves (their reads and ~$0.3-0.5 of
  calls rows are lost; the 16:27Z feed did publish). Data branch now holds snowcam.db.gz (105 MB -> 14.9 MB); all workflows restore via
  .github/scripts/restore-db.sh, which fails loudly; collect never saves after a failed restore; save fails at 90 MB packed. Collect
  46700882789 green, feed 79 published (was 74). Read the db: `git show origin/data:snowcam.db.gz | gunzip > /tmp/s.db`.
- 12-01 21Z (4aeba80): Haiku fresh_snow at conf 0.6 agrees 84% vs 98% at 0.7+ (unblocked cams). Cam block rule now also runs on each
  cam's conf<0.7 band (`fresh_snow:low`, 43 cams): those reads unpublished + unscored; 7 cams regain confident fresh_snow. Global 0.7 floor
  rejected (sim: A-Basin, Wildcat off). Collect 46746765006 green: Windham +fresh_snow, 79 published. 12-01 to 20Z $3.62 ($2.09 recurring).
- 12-02 01Z (e8775f1): re-checks of the 8 off-page resorts go only to reads that can score a snow field (12-01: 46/128 could);
  replay 117 -> 88/day, all useful. 12-01 $4.68 ($2.59 recurring); 7-day recurring avg $2.56. Off-page snow fields now: Crested Butte
  cover 17/20 at 100%, Park City 11 at 100%, Jackson 10 at 100% (window still ~60% pre-v0.7 checks); Keystone/Deer Valley/Copper/Stevens weak.
- 12-02 05Z (faff0e2): S0c live at 25%: student reads calm resorts' trail/summit cams alone when sure on all fields (model
  "student-v3-..."); base/lift/stake cams and snowy resorts stay Haiku; guard turns it off at 3+ pts below Haiku-read agreement
  (7 days). Since 11-28, all-sure frames vs checks: cover 95.0/88.2 (student/Haiku), snowmaking 95.3/93.2, visibility 82.2/79.8,
  precip 97.6/97.7, fresh 89.7/90.0. Collect 46815693763 green (night: no student reads yet). Verify first daytime pass.
- 12-02 09Z (4cb8c1d): Snowshoe added (2 live streams), feed 106 resorts / 79 published. Mountain Creek cam offline since March; Mt Baker no cams.
  S0c student reads not yet seen (night). Storm checks 386 (S5 gate 400).
- 12-02 13Z (ba53146): S0c live in daytime (12Z: 5 solo reads, 13Z: 2). Bug found: solo reads stored the student's public-scale values
  (cover thin/good), which fusion's verdict ignored (Thin cover verdict/line dropped, cover vote split thin vs patchy). Fusion now votes cover on
  the public grade; solo reads refuse values with several reader equivalents (fresh some, visibility poor, precip wet; 11% of all-sure frames -> Haiku).
  Collect 46889502943 green: Boyne "Thin cover" from a student read; feed 79 published, all values on contract. Stake line refs 1-2/cam (need 3): line gate not yet logging.
- 12-02 17Z (fd5d84f): Vail off the pages 12-02 (spot snow_cover 80%/20; all misses vail-ch21 patchy vs mostly). Cause for the class: 319/327
  cam profiles (11-15) describe that day's bare/brown snow and sit in every read and check; bare-described cams agreed on cover 84% (741) vs 92-95%.
  v0.9 marks profile text layout-only. Lab 46932643892 (141 v0.8 frames): cover 86% -> 98%, hard 76% -> 97%, others flat. Labs before this ran
  without profiles (fixed). Collect 46932851069 green, 78 v0.9 reads, vail-ch21 now 'mostly'; feed 79 published (Mt Ashland back, Vail re-checking).
- 12-02 21Z (4844cae): broken checker replies (tool-call markup as values, 6 checks 11-29..12-02 incl. Killington, Bryce) were scored as
  misses in every field; now unscored, rescored in collect 46972126015 (green, 81 published: Crested Butte back). v0.9 production cover so far
  89% (101) vs v0.8 90%: lab 98% not yet seen; misses Haiku patchy 0.6 vs Sonnet mostly 0.5. Re-checks 12-02: 62, 49 score a snow field.
- 12-03 01Z (5e8d09e): collect 12-02 21:31Z (GitHub backup cron) failed: read re-selected a frame an earlier pass captured (0.5 h window),
  image not on its runner. Read now leaves such rows alone (also ends duplicate skip rows: 6678 for 5490 frames). Collect 47009537880 green, 82 published.
- 12-03 05Z (8bbe33a +1): lab-run spend now metered (kind lab via labcost branch; 12-02 total $6.65 = $2.60 recurring + $1.62 onboarding + $2.43 lab,
  Console $6.46). Storm-hard picks fixed (student shadow before verify); verify first daytime pass. Collect 47040998024 green, 82 published.
- 12-03 09Z (2dc512b): DR3 answered. Fusion majority ties fell to Python set order (random per process): 6% of cover, 8% of visibility
  fusions on 12-02; Vail flipped good/thin hourly (ch11 good vs ch2 thin, ch21 under conf). Ties now go to summed conf, even split = no value.
  vail-ch2 (ridge, mostly forest; Nov-15 profile "bare and brown") reads patchy/bare, Sonnet mostly/full 4/5: block rule needs more checks. Collect 47073816527 green, 82 published.
- 12-03 13Z (lab only): S0d step 2 retrain. Archives 11-27+ carry no check labels; lab/student_v4.py joins verifications. v4 on all days
  (9125 Sonnet labels, 396 snow-day) = v3 within 2 pts except visibility (+1..+11): linear probe saturated, not shipped. Old-day embeddings on
  snowcam-lab branch emb-old. v0.9 production cover 143/147 (97%). 12-03 to 14Z $0.83 (Sonnet stakes $0.37). Collect 6/6 green.
- Health issue #1: 26 findings on 11-29, incl. 9 resorts unpublished (some since 11-17).

## Owner
- FEED_TOKEN expires 2026-12-15 (reminder scheduled for Dec 10).
- S4: the pages side now reads new snow, base depth and open/closed itself (D63). Still move status reads into snowcam? (QUEUE S4)

## Holds
- Stake gate (stakegate.py) stays shadow until 30+ snow-on-board frames with none called clean; change/line gates until 100+
  matched shadow reads with gains <= 1%.
