# Snowcam queue (top to bottom; the health issue and data requests come first)

## S1 Unpublished resorts (health #1)
Killington (visibility 80%), Jackson Hole, Keystone, Schweitzer (snow cover 55-67%), Copper (fresh
snow 76%), Park City, Stevens Pass, Deer Valley, Crested Butte (no snow field at 85% since 11-17/18).
Per playbook 3: find the cam x field that fails most, fix or block it for that cam. Snow-cover misses
are mostly the mostly/patchy boundary (lab 11-27): consider defining cover as cover on the ski runs
in reader and checker prompts (one prompt change for the whole class, re-test in lab first).

## S2 Health check spend from the calls table
health.yml estimates spend from EST_COST ($18.12 for 11-28 vs $8.32 real). Use the calls table.

## S3 Family facts drafts for resort pages (owner 11-29)
33 published resorts have no page because the family layer (lift ticket prices with basis and
date, kids lessons/programs, tubing, opening date, getting there) is researched by hand. Draft it
per resort from official pages (robots, once per URL per week, dated facts, source URLs, "draft,
verify" label) into snowcam-feed `resort-facts.json`; add the contract to the pages spec; tell the
Family Tripwise side through family-tripwise ops/data-requests.md. Never invent a price or fact.

## S4 Official status reads move here
Family Tripwise code reads each resort's status page daily (tools/resort-status.mjs ->
resort-status.json: lifts, trails, opening). Move it into snowcam and the feed; Family Tripwise
keeps its own until the feed carries it and its pages switch.

## S5 Student v4 and switch-over
Wait for 400+ storm checks. Retrain with Sonnet + storm labels (lab/student_*); add heads for
base_busyness and lifts_moving; then weather-gated routing (student reads alone on non-snowy
resorts when sure; Haiku elsewhere). Switch only by the readers rule in AGENTS.md.

## S6 More resorts
Remaining: Sun Valley, Sugar Bowl, Mt Rose, Bolton Valley, Mountain Creek, Mt Baker, and US resorts
outside the 11-27 list, in search-demand order; stills and unsigned public streams only.
docs/cam-inventory-2026-11-27/ has the scan tools.

## S7 Weekly (Mondays): retrain from archived embeddings; prune dead cams; cost review
