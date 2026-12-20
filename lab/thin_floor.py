"""What does asking 0.90 of the student's "thin" snow cover change on the pages? (12-20, no model calls)

Usage: python lab/thin_floor.py <snowcam.db> <conditions.json> <since> [out.json]
First the evidence: the student's cover against Sonnet's checks, by value and confidence (v3, out of sample). Then each published pass
since <since> is replayed with the "thin" reads under the line (student.CLASS_FLOOR) as leans. [out.json] gets the passes whose "thin" does not
stand, in the form of retractions.json. Passes already retracted are counted apart.
"""
import json, sqlite3, sys
from collections import Counter
from datetime import datetime, timezone
sys.path.insert(0, ".")
from snowcam import cli, retract, verify
from snowcam.fusion import COVER, fuse

LINE = 0.90
reg, con = cli.load_registry(), sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
bad, n = Counter(), Counter()
for r in con.execute("select p.fields p, v.fields v from student_preds p join verifications v on v.reading_id=p.reading_id "
                     "where p.version like 'v3%' and v.model like '%sonnet%'"):
    p, y = json.loads(r["p"]).get("snow_cover"), COVER.get((json.loads(r["v"]).get("snow_cover") or {}).get("value"))
    if p and y and p["conf"] >= 0.7:
        k = (p["value"], "0.70-0.90" if p["conf"] < LINE else "0.90+")
        n[k] += 1
        bad[k] += p["value"] != y
for k in sorted(n):
    print(f"{k[0]} {k[1]}: wrong {bad[k]} of {n[k]}")

pub = {k for k, v in json.load(open(sys.argv[2]))["resorts"].items() if v["publish"]}
allowed = {r[0]: json.loads(r[1] or "[]") for r in con.execute("select resort, fields from publish_state")}
blocks, N, where, lost = verify.cam_blocks(con), Counter(), Counter(), {}
done = json.loads(retract.PATH.read_text())["retracted"]
says = lambda rid, reads: COVER.get(fuse(rid, reads, []).fused.get("snow_cover"))
weak = lambda x: COVER.get(x.get("value")) == "thin" and 0 < (x.get("conf") or 0) < LINE
for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (max(sys.argv[3], retract.API_OFF_SINCE),)).fetchall():
    rid = r["resort"]
    if rid not in pub or "snow_cover" not in allowed.get(rid, []):
        continue
    was, at = COVER.get(json.loads(r["fused"] or "{}").get("snow_cover")), datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
    key = at.isoformat(timespec="seconds")
    then = retract._readings(reg, con, rid, at, blocks)
    N["passes"] += 1
    if not any(weak(f.get("snow_cover") or {}) for _, f in then):
        continue
    if "snow_cover" in done.get(rid, {}).get(key, []):
        N["already retracted"] += 1
        continue
    if says(rid, then) != was:
        N["replay differs"] += 1
        continue
    now = says(rid, [(role, {**f, "snow_cover": {"value": "thin", "conf": 0.0, "lean": f["snow_cover"]["conf"]}}
                      if weak(f.get("snow_cover") or {}) else f) for role, f in then])
    N[f"{was} -> {now}"] += 1
    if was == "thin" and now != "thin":
        where[rid] += 1
        lost.setdefault(rid, {})[key] = ["snow_cover"]
print(dict(N), where.most_common(12))
if len(sys.argv) > 4:
    json.dump(lost, open(sys.argv[4], "w"))
