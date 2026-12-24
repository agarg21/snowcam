"""Student "snowing" above 5 C at the frame's time that weather.too_warm() misses (12-24, no model calls).

Usage: python lab/warm_edge.py <snowcam.db> [labels.json]
Lists student v5 sure precip_now=snow reads since 12-04 that weather.warm_at_frame() holds and too_warm() does not
(falling temperatures on a front: the hour after is 5 C or under). With labels.json ({"<cam>|<ts>": "w" fog, rain or
plume | "s" snow | "u" can't tell}; snowcam-lab labels/warm-edge-eye-2026-12-24.json) it scores them.
"""
import json, sqlite3, sys
from collections import Counter
from datetime import datetime
sys.path.insert(0, ".")
from snowcam import weather

con = sqlite3.connect(sys.argv[1])
resorts = sorted((r[0] for r in con.execute("select distinct resort from weather_hours")), key=len, reverse=True)
resort = lambda cam: next((r for r in resorts if cam.startswith(r + "-")), None)
labels = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
score = Counter()
for cam, ts, conf in con.execute(
        "select cam, ts, json_extract(fields,'$.precip_now.conf') from readings where ts>='2026-12-04' and model like 'student%'"
        " and json_extract(fields,'$.precip_now.value')='snow' and json_extract(fields,'$.precip_now.conf')>0 order by ts").fetchall():
    r = resort(cam)
    at = datetime.fromisoformat(ts)
    if r and weather.warm_at_frame(con, r, at) and not weather.too_warm(con, r, at):
        lab = labels.get(f"{cam}|{ts[:16]}")
        score[lab] += 1
        print(r, cam, ts[:16], round(conf, 2), lab or "")
print(dict(score))
