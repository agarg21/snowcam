"""Replay the moved-view reset rule over the frames table: current rule vs. glare-tolerant rule.

Glare-tolerant: frames whose moved gate could not match the reference at all (degraded) say nothing about
whether the view moved, so they leave the share's denominator, like stale repeats. Still needs 6+ matched
daylight frames in the 30 h window, the newest daylight frame failing moved, and the last 3 matched frames
failing nothing but moved/stale. Usage: python lab/moved_replay.py /tmp/s.db 2026-11-24
"""
import json, sqlite3, sys
from collections import defaultdict
from datetime import datetime, timedelta
sys.path.insert(0, ".")
from snowcam import gates
from snowcam.cli import MOVED_SHARE, MOVED_MIN_FRAMES, MOVED_WINDOW_H, MOVED_SUN
from snowcam.config import load_registry

UNMATCHED_CAP = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0

def decide(day, tolerant):
    if len(day) < MOVED_MIN_FRAMES:
        return False
    if not (day[-1][1].get("moved", {}).get("status") == "fail"):
        return False
    pool = [d for d in day if d[1].get("moved", {}).get("status") != "degraded"] if tolerant else day
    if tolerant and len(day) - len(pool) > UNMATCHED_CAP * len(day):
        return False
    if len(pool) < MOVED_MIN_FRAMES:
        return False
    moved = [ch.get("moved", {}).get("status") == "fail" for _, ch in pool]
    only = all(all(v.get("status") != "fail" for k, v in ch.items() if k not in ("moved", "stale")) for _, ch in pool[-3:])
    return sum(moved) / len(pool) >= MOVED_SHARE and only

def main(db, start):
    reg = load_registry(); cams = {c.id: c for c in reg.cams}
    con = sqlite3.connect(db)
    rows = con.execute("select cam, ts, gates from frames where ts>=? and path is not null order by ts",
                       ((datetime.fromisoformat(start) - timedelta(hours=MOVED_WINDOW_H)).isoformat(),)).fetchall()
    by = defaultdict(list)
    for cam, ts, g in rows:
        if cam in cams:
            g = json.loads(g or "{}")
            by[cam].append((datetime.fromisoformat(ts), g.get("metrics", {}).get("sun_elevation"), g.get("checks", {})))
    out = {False: defaultdict(list), True: defaultdict(list)}
    for cam_id, fr in by.items():
        cam = cams[cam_id]
        for tol in (False, True):
            last_reset = None; lo = 0
            for i, (t, _, _) in enumerate(fr):
                if t.isoformat() < start:
                    continue
                since = t - timedelta(hours=MOVED_WINDOW_H)
                if last_reset and last_reset > since:
                    since = last_reset
                if since >= t:
                    continue
                floor = gates.daylight_floor(cam, t, MOVED_SUN)
                while fr[lo][0] <= since:
                    lo += 1
                day = [(x[0], x[2]) for x in fr[lo:i + 1] if (x[1] or -90) >= floor]
                if not day or day[-1][0] != t:  # live, the reset copies the newest frame, which must be this pass's
                    continue
                if decide(day, tol):
                    out[tol][cam_id].append(t.strftime("%m-%d %H")); last_reset = t
    for tol in (False, True):
        print("tolerant" if tol else "current ", sum(map(len, out[tol].values())), "resets")
    for cam_id in sorted(set(out[True]) | set(out[False])):
        a, b = out[False].get(cam_id, []), out[True].get(cam_id, [])
        if a != b:
            print(f"{cam_id:28s} current {a}  tolerant {b}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
