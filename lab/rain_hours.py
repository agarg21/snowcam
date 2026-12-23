"""Student "snowing" where NWS forecast rain and no snow above 0 C (12-23, no model calls).

Usage: python lab/rain_hours.py <snowcam.db> [labels.json]
1. student precip_now reads by NWS temperature band x forecast kind (rain only / snow / other) at the frame's hour;
2. with labels.json ({"<cam>|<ts>": "w" wet or rain | "s" snow | "n" nothing falling | "u" can't tell}, labelled blind from
   the snowcam-lab day archives; labels/rain-eye-2026-12-23.json): sure "snowing" in the hours weather.too_liquid() covers;
3. published resort passes since API-off that stored "snowing" the rule now holds.
"""
import json, sqlite3, sys
from collections import Counter
from datetime import datetime
sys.path.insert(0, ".")
from snowcam import weather
from snowcam.retract import API_OFF_SINCE

con = sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
resorts = sorted((r[0] for r in con.execute("select distinct resort from weather_hours")), key=len, reverse=True)
resort = lambda cam: next((r for r in resorts if cam.startswith(r + "-")), None)
labels = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
bands, scored = Counter(), Counter()
for r in con.execute("select cam, ts, fields from readings where model like 'student%'"):
    p = json.loads(r["fields"] or "{}").get("precip_now")
    rid = resort(r["cam"])
    if not p or not rid:
        continue
    w = con.execute("select snow_mm, qpf_mm, pop, temp_c from weather_hours where resort=? and hour=?",
                    (rid, r["ts"][:13] + ":00:00+00:00")).fetchone()
    if not w or w["temp_c"] is None:
        continue
    t = w["temp_c"]
    band = "<=0" if t <= 0 else "0-2" if t <= 2 else "2-5" if t <= 5 else ">5"
    wet = (w["pop"] or 0) >= 50
    kind = "rain only" if wet and (w["qpf_mm"] or 0) >= 0.2 and not w["snow_mm"] else "snow" if wet and w["snow_mm"] else "other"
    bands[(band, kind, p["value"])] += 1
    if p["value"] == "snow" and (p.get("conf") or 0) > 0 and weather.too_liquid(con, rid, datetime.fromisoformat(r["ts"])):
        scored[labels.get(f"{r['cam']}|{r['ts']}", "not labelled")] += 1
for k in sorted(bands):
    print(*k, bands[k])
print("sure 'snowing' in too_liquid hours, by eye:", dict(scored))
held = Counter()
for r in con.execute("select resort, ts, fused from resort_state where ts>=?", (API_OFF_SINCE,)):
    at = datetime.fromisoformat(r["ts"])
    if json.loads(r["fused"] or "{}").get("precip_now") == "snow" and not weather.too_warm(con, r["resort"], at) \
            and not weather.too_dry(con, r["resort"], at) and weather.too_liquid(con, r["resort"], at):
        held[r["resort"]] += 1
print("resort passes now held:", sum(held.values()), dict(held))
