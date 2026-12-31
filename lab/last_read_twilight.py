"""DR7 (12-31): are cam reads taken after local sunset (civil twilight) as good a "last daylight look" as the last read before
sunset? No model calls, feed database only.

    python lab/last_read_twilight.py <snowcam.db> [since]

For each published resort, field and local day, the day's last value (what `last_read` carries) and the last value read with the
sun above -0.833 deg (before sunset) are compared with the majority of the next morning's first 3 hours of reads. Nights with 10 mm+
of forecast snow (or none stored) are left out, as in lab/last_daylight.py.
"""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import elevation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.last_daylight import FIELDS, vote  # noqa: E402
from snowcam import retract  # noqa: E402
from snowcam.config import load_registry  # noqa: E402
from snowcam.fusion import COVER  # noqa: E402

SUNSET = -0.833


def main(db, since="2026-12-05"):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    reg = load_registry()
    pub = {r["resort"]: set(json.loads(r["fields"] or "[]")) for r in con.execute("select * from publish_state where publish=1")}
    gone = retract.load(datetime.now(timezone.utc), days=60)
    days = defaultdict(list)
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)):
        rr = reg.resorts.get(r["resort"])
        if r["resort"] not in pub or not rr:
            continue
        f, t = json.loads(r["fused"] or "{}"), datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        day = t.astimezone(ZoneInfo(rr.get("tz") or "America/New_York")).date()
        dead = gone.get(r["resort"], {}).get(t.isoformat(timespec="seconds"), [])
        sun = None
        for k in FIELDS:
            v = f.get(k)
            if v is not None and k in pub[r["resort"]] and k not in dead:
                sun = sun if sun is not None else float(elevation(Observer(latitude=rr["lat"], longitude=rr["lon"]), t))
                days[(r["resort"], k, day)].append((t, COVER.get(v, v) if k == "snow_cover" else v if k != "fresh_snow" else ("none" if v == "none" else "new"), sun))
    for k in FIELDS:
        n = after = differ = 0
        score = defaultdict(Counter)
        late_min = []
        for (rid, kk, day), seq in days.items():
            if kk != k:
                continue
            n += 1
            last = seq[-1]
            pre = [s for s in seq if s[2] > SUNSET]
            if last[2] <= SUNSET:
                after += 1
                late_min.append(last[2])
                if pre and pre[-1][1] != last[1]:
                    differ += 1
            nxt = days.get((rid, k, day + timedelta(days=1)))
            if not nxt:
                continue
            snow = con.execute("select sum(snow_mm) m from weather_hours where resort=? and hour>=? and hour<=?",
                               (rid, last[0].isoformat(), nxt[0][0].isoformat())).fetchone()["m"]
            if snow is None or snow >= 10:
                continue
            truth = vote([v for t, v, _ in nxt if t <= nxt[0][0] + timedelta(hours=3)])
            if truth is None or last[2] > SUNSET:
                continue
            for name, v in (("last (now)", last[1]), ("last before sunset", pre[-1][1] if pre else None),
                            ("twilight reads only", vote([v for _, v, s in seq if s <= SUNSET]))):
                score[name]["blank" if v is None else "same" if v == truth else "other"] += 1
        print(f"\n{k}: {n} resort-days; last value after sunset on {after}, differing from the last pre-sunset value on {differ}; "
              f"sun at the last after-sunset read: min {min(late_min, default=0):.1f} deg")
        for name, c in score.items():
            s = c["same"] + c["other"]
            print(f"  {name:20} same {c['same']}/{s} = {c['same'] / max(s, 1):.1%}  blank {c['blank']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
