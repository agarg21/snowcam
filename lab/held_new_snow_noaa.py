"""Fresh outside test of the "new snow" holds (12-30, no model calls; QUEUE note 12-19 09Z item (a)).

Usage: python lab/held_new_snow_noaa.py <snowcam.db> <since ISO>
Student "new snow" reads at 0.90 sure or more that a rule held (stored as conf 0 with `held` >= 0.90: the dry-72 h, NOAA-trace and
rain-washed rules; the conf-under-0.90 rule holds below that), per resort-day, against NOAA's 24 h analysis for the period that ends
next after the read (it covers the read's hour) and the one that ended last before it. A hold is "likely wrong" when either has 1 in.+.
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime
sys.path.insert(0, ".")
from snowcam import config, weather

con = sqlite3.connect(sys.argv[1])
cam_res = {c.id: c.resort_id for c in config.load_registry().cams}


def obs(rid, ts, after):
    q = ("select valid, inches from snow_obs where resort=? and valid>=? order by valid limit 1" if after else
         "select valid, inches from snow_obs where resort=? and valid<? order by valid desc limit 1")
    return con.execute(q, (rid, ts)).fetchone()


days, kept = defaultdict(list), defaultdict(list)
for cam, ts, f in con.execute("select cam, ts, fields from readings where ts>=? and model like 'student%'", (sys.argv[2],)):
    x = (json.loads(f or "{}").get("fresh_snow") or {})
    if x.get("value") not in weather.NEW_SNOW or cam not in cam_res:
        continue
    rid = cam_res[cam]
    t = datetime.fromisoformat(ts).astimezone(weather.timezone.utc).isoformat()
    if (x.get("held") or 0) >= weather.NEW_SNOW_SURE:
        days[rid, ts[:10]].append(t)
    elif not x.get("held") and (x.get("conf") or 0) >= weather.NEW_SNOW_SURE:
        kept[rid, ts[:10]].append(t)

C, wrong = Counter(), []
for (rid, d), ts in sorted(days.items()):
    t = ts[len(ts) // 2]
    a, b = obs(rid, t, True), obs(rid, t, False)
    if a is None or b is None:
        C["no analysis"] += 1
        continue
    top = max(a[1], b[1])
    k = "1 in.+" if top >= 1 else "0.05-1 in." if top >= weather.OBS_TRACE_IN else "none"
    C[k] += 1
    if top >= 1:
        wrong.append((rid, d, len(ts), round(b[1], 1), round(a[1], 1)))
print("held resort-days (", sum(len(v) for v in days.values()), "reads ):", dict(C))
print("held with 1 in.+ (resort, day, reads, NOAA before, NOAA after):")
for w in wrong:
    print(" ", w)
K = Counter()
for (rid, d), ts in kept.items():
    t = ts[len(ts) // 2]
    a, b = obs(rid, t, True), obs(rid, t, False)
    if a and b:
        top = max(a[1], b[1])
        K["1 in.+" if top >= 1 else "0.05-1 in." if top >= weather.OBS_TRACE_IN else "none"] += 1
print("for comparison, published 0.90+ new-snow resort-days:", dict(K))
if "-v" in sys.argv:
    for (rid, d), ts in sorted(days.items()):
        if (rid, d) in {(w[0], w[1]) for w in wrong}:
            print("held", rid, d, [t[11:16] for t in ts])
    for (rid, d), ts in sorted(kept.items()):
        t = ts[len(ts) // 2]
        a, b = obs(rid, t, True), obs(rid, t, False)
        if a and b and max(a[1], b[1]) < weather.OBS_TRACE_IN:
            fc = weather.snow_past(con, rid, datetime.fromisoformat(t), 24)
            print("kept, NOAA none", rid, d, len(ts), [t[11:16] for t in ts][:6], "fc24 mm", fc and round(fc[0], 1), "max C", fc and fc[1] and round(fc[1], 1))
