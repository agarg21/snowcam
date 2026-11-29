# Snowcam queue (top to bottom; the health issue and data requests come first)

## S0 Recurring spend under $100/month (owner 11-29)
Last 24 h on 11-29: $10.39, of which about $7 one-time onboarding checks (58 new resorts, ends in
1-2 days). Recurring about $3.50/day (~$105/month): Sonnet stake reads $1.50 (116 a day: twice a day
plus every 110 min while snowing), Haiku reads $1.29, storm checks $0.67, spot checks $0.05.
Levers, measure each in the lab before shipping: stake snowfall cadence 110 min -> 3 h; Haiku at
1092 px for stakes vs Sonnet on saved stake frames (lab/cost_experiment.py); stake gate (shadow);
fewer reads of cams that rarely change. Target: 7-day recurring average under $2.50/day, leaving room
for growth. Meter (S2 done 11-29, 547265a): the health line now gives real recurring vs onboarding.
11-28: $8.32 = $3.34 recurring + $4.99 onboarding; 7-day recurring average $2.16/day and rising.

## S1 Unpublished resorts (health #1)
Killington (visibility 80%), Jackson Hole, Keystone, Schweitzer (snow cover 55-67%), Copper (fresh
snow 76%), Park City, Stevens Pass, Deer Valley, Crested Butte (no snow field at 85% since 11-17/18).
Per playbook 3: find the cam x field that fails most, fix or block it for that cam. Snow-cover misses
are mostly the mostly/patchy boundary (lab 11-27): consider defining cover as cover on the ski runs
in reader and checker prompts (one prompt change for the whole class, re-test in lab first).
Also (DR2a, family-tripwise wants these before its 105-page launch): Sunlight (new 11-29), Alyeska no
read (roundshot dark/pass), Solitude 2 YouTube cams stale 27/41, Mount Snow 2 cams + Stevens stake
held by visibility: playbooks 4/5.

## S1b DR1 (family-tripwise data request, 11-29)
Vail new snow and snow guns read "Can't tell" 5 of 5 days: find whether it is the cam angle (no stake,
no gun in view) or the reader; block or re-crop, or say plainly the field is not visible from Vail's cams.

## S3 Family facts drafts for resort pages (owner 11-29)
33 published resorts have no page because the family layer (lift ticket prices with basis and
date, kids lessons/programs, tubing, opening date, getting there) is researched by hand. Draft it
per resort from official pages (robots, once per URL per week, dated facts, source URLs, "draft,
verify" label) into snowcam-feed `resort-facts.json`; add the contract to the pages spec; tell the
Family Tripwise side through family-tripwise ops/data-requests.md. Never invent a price or fact.

## S4 Official status reads move here (DR2c: open/closed, new snow 24h, base depth where readable)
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

## S7 Weekly (Mondays): retrain from archived embeddings; prune dead cams; cost review
