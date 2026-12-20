"""Is "new snow" old snow where NOAA's analysis and the forecast both have none for the last 24 h? (12-20, no model calls)

Usage: python lab/old_snow.py <snowcam.db with snow_obs backfilled> <conditions.json> <reports.json> <since>
reports.json: {"<resort>|<read_at>": [new_24, new_48]}, from the git history of family-tripwise tools/page-generation/resort-status.json.
1. resort-days with a report at resorts whose reports ever change: what the cams said from 5 h before to 3 h after it, by NOAA x forecast;
2. the published "new snow" passes the rule holds, and what the page says instead. An analysis is used from 2.5 h after its end.
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
from snowcam import cli, retract, verify, weather
from snowcam.fusion import fuse

con = sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
pub = {k for k, v in json.load(open(sys.argv[2]))["resorts"].items() if v["publish"]}
by = defaultdict(list)
for k, (day, _) in json.load(open(sys.argv[3])).items():
    by[k.split("|")[0]].append((datetime.fromisoformat(k.split("|")[1].replace("Z", "+00:00")), day))


def past(rid, at):
    """(NOAA has snow, the forecast had snow) for the 24 h before `at`, or None when either is unknown."""
    o, d = weather.observed(con, rid, at - timedelta(hours=2.5)), weather.snow_past(con, rid, at, 24)
    return (o[0] >= weather.OBS_TRACE_IN, d[0] >= weather.DRY_SNOW_MM) if o and d else None


C = defaultdict(Counter)
for rid, reps in by.items():
    if len({day for _, day in reps}) < 2:
        continue
    for at, day in reps:
        if (k := past(rid, at)) is None:
            continue
        said = {json.loads(r[0] or "{}").get("fresh_snow") for r in con.execute(
            "select fused from resort_state where resort=? and ts>=? and ts<=?",
            (rid, (at - timedelta(hours=5)).isoformat(), (at + timedelta(hours=3)).isoformat()))}
        cams = "cams new" if said & set(weather.NEW_SNOW) else "cams none" if "none" in said else "cams blank"
        C[k][cams, "reported snow" if day else "reported 0"] += 1
for (noaa, fc), c in sorted(C.items()):
    print(f"NOAA {'some' if noaa else 'none'}, forecast {'some' if fc else 'none'}:", dict(c))

reg, blocks, N, where = cli.load_registry(), verify.cam_blocks(con), Counter(), Counter()
for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (sys.argv[4],)).fetchall():
    rid, at = r["resort"], datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
    if rid not in pub or json.loads(r["fused"] or "{}").get("fresh_snow") not in weather.NEW_SNOW:
        continue
    N["new snow passes"] += 1
    if past(rid, at) != (False, False):
        continue
    then = retract._readings(reg, con, rid, at, blocks)
    now = [(role, {**f, "fresh_snow": {**x, "conf": 0.0, "held": x["conf"]}} if role != "stake" and (x := f.get("fresh_snow") or {}).get("value")
            in weather.NEW_SNOW and x.get("conf") else f) for role, f in then]
    N[f"held, page says {fuse(rid, now, []).fused.get('fresh_snow')}"] += 1
    where[rid] += 1
print(dict(N), len(where), "resorts", where.most_common(10))
