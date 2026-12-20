"""What does holding the student's "no new snow" under a confidence cost the pages? (12-20, no model calls)

Usage: python lab/no_new_snow_floor.py <snowcam.db> <conditions.json> <since> [out.json]
Replays each published pass that said "no new snow" without the reads under weather.NO_NEW_SNOW_MIN. `lost` are the passes where no surer
cam said it; [out.json] gets them in the form of retractions.json. Passes already retracted are counted apart.
"""
import json, sqlite3, sys
from collections import Counter
from datetime import datetime, timezone
sys.path.insert(0, ".")
from snowcam import cli, retract, verify, weather
from snowcam.fusion import fuse

reg, con = cli.load_registry(), sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
pub = {k for k, v in json.load(open(sys.argv[2]))["resorts"].items() if v["publish"]}
blocks, N, where, lost = verify.cam_blocks(con), Counter(), Counter(), {}
done = json.loads(retract.PATH.read_text())["retracted"]
says = lambda rid, reads: fuse(rid, reads, []).fused.get("fresh_snow")
for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (sys.argv[3],)).fetchall():
    rid = r["resort"]
    if rid not in pub or json.loads(r["fused"] or "{}").get("fresh_snow") != "none":
        continue
    at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
    key = at.isoformat(timespec="seconds")
    if "fresh_snow" in done.get(rid, {}).get(key, []):
        N["already retracted"] += 1
        continue
    then = retract._readings(reg, con, rid, at, blocks)
    if says(rid, then) != "none":
        N["replay differs"] += 1
        continue
    weak = lambda role, x: role != "stake" and x.get("value") == "none" and 0 < (x.get("conf") or 0) < weather.NO_NEW_SNOW_MIN
    now = [(role, {**f, "fresh_snow": {**f["fresh_snow"], "conf": 0.0}} if weak(role, f.get("fresh_snow") or {}) else f) for role, f in then]
    if says(rid, now) == "none":
        N["kept"] += 1
    else:
        N["lost"] += 1
        where[rid] += 1
        lost.setdefault(rid, {})[key] = ["fresh_snow"]
print(dict(N), where.most_common(12))
if len(sys.argv) > 4:
    json.dump(lost, open(sys.argv[4], "w"))
