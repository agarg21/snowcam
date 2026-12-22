"""Replay a faster covered-lens rule (QUEUE S1, 12-22). A trail/summit cam whose daylight frames all fail the visibility gate for
WINDOW_H hours while every other trail/summit cam of the resort passes it on all of theirs is called "covered", not fog.
Prints firings per cam-day with the held cam's metrics (a covered lens is flat: low contrast, near-constant brightness).
No model calls. Usage: python lab/lens_fast.py /tmp/s.db [since] [window_h]"""
import json, sqlite3, sys, collections
from datetime import datetime, timedelta
sys.path.insert(0, ".")
from snowcam import config

db, since = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "2026-12-04")
WINDOW_H = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
reg = config.load_registry()
con = sqlite3.connect(db)
rows = collections.defaultdict(list)  # resort -> [(ts, cam, vis, contrast, brightness, edge_ratio)]
cam_res = {}
for rid in reg.resorts:
    for c in reg.by_resort(rid):
        if c.usable and c.role in ("trail", "summit"):
            cam_res[c.id] = rid
for cam, ts, g in con.execute("select cam, ts, gates from frames where ts>=? order by ts", (since,)):
    if cam not in cam_res:
        continue
    g = json.loads(g or "{}") or {}
    m = g.get("metrics") or {}
    if (m.get("sun_elevation") or -1) < 5:
        continue
    v = ((g.get("checks") or {}).get("visibility") or {}).get("status")
    rows[cam_res[cam]].append((ts, cam, v, m.get("contrast"), m.get("brightness"), m.get("edge_ratio")))

pop = {}
for r, h, p in con.execute("select resort, hour, pop from weather_hours where hour>=?", (since,)):
    pop[(r, h[:13])] = p
def popmax(rid, ts, back=3):
    t = datetime.fromisoformat(ts)
    v = [pop.get((rid, (t - timedelta(hours=k)).strftime("%Y-%m-%dT%H"))) for k in range(back + 1)]
    v = [x for x in v if x is not None]
    return max(v) if v else None
fires = collections.defaultdict(list)
for rid, fr in rows.items():
    cams = {r[1] for r in fr}
    if len(cams) < 2:
        continue
    for i, (ts, cam, v, *_ ) in enumerate(fr):
        if v != "fail":
            continue
        t = datetime.fromisoformat(ts)
        lo = (t - timedelta(hours=WINDOW_H)).isoformat()
        win = [r for r in fr if lo <= r[0] <= ts]
        mine = [r for r in win if r[1] == cam]
        others = [r for r in win if r[1] != cam]
        if len(mine) < 3 or mine[0][0] > (t - timedelta(hours=WINDOW_H - 1)).isoformat():
            continue
        if any(r[2] != "fail" for r in mine) or not others or any(r[2] not in ("pass", "degraded") for r in others):
            continue
        fires[(cam, ts[:10])].append(mine[-1] + (popmax(rid, ts),))
for (cam, d), v in sorted(fires.items()):
    if not all(r[3] is not None and r[4] is not None and r[5] is not None for r in v):
        print(f"{d} {cam:42s} n={len(v):2d} (no metrics)"); continue
    cs = [r[3] for r in v if r[3] is not None]; bs = [r[4] for r in v if r[4] is not None]; es = [r[5] for r in v if r[5] is not None]
    print(f"{d} {cam:42s} n={len(v):2d} contrast {min(cs):5.1f}-{max(cs):5.1f} bright {min(bs):5.0f}-{max(bs):5.0f} edge {min(es):.2f}-{max(es):.2f} pop {[r[6] for r in v]}")
print(len(fires), "cam-days")

# Second part: the shipped rule (student.lone_fog + weather.pop_past) at every resort pass since fog_held began (12-17 13Z),
# per pass where a cam counted as a fog witness. Prints the passes that would no longer count it.
from snowcam import student, weather
held = collections.defaultdict(list)
for cam, ts in con.execute("select cam, ts from fog_held"):
    held[cam].append(ts)
n_w = 0; freed = collections.Counter()
for rid, ts, f in con.execute("select resort, ts, fused from resort_state where ts>='2026-12-17T13:30' order by ts").fetchall():
    t = datetime.fromisoformat(ts); lo = (t - timedelta(minutes=70)).isoformat()
    uppers = [c.id for c in reg.by_resort(rid) if c.usable and c.role in student.SOLO_ROLES]
    for cam in uppers:
        if not any(lo <= x <= ts for x in held[cam]):
            continue
        n_w += 1
        p = weather.pop_past(con, rid, t, student.LONE_POP_H)
        if p is not None and p <= student.LONE_POP and student.lone_fog(con, cam, uppers, ts):
            freed[(rid, cam, ts[:10])] += 1
print(f"fog witnesses at resort passes since 12-17 13Z: {n_w}; no longer witnesses: {sum(freed.values())}")
for k, v in sorted(freed.items()):
    print(" ", k, v)
