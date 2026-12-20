"""Which rule gives the best "last daylight" read for the feed at night (12-20)? No model calls.

    python lab/last_daylight.py <snowcam.db> [since]

For each published resort and local day, the value a page would carry into the evening is picked by a rule from that day's
passes, and compared with the majority of the next day's first 3 hours of reads. Cover and guns only change so much overnight,
so a rule that carries a stray read shows up here. Nights with 10 mm+ of snow in the forecast (or none stored) are left out.
"""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from snowcam import retract  # noqa: E402
from snowcam.config import load_registry  # noqa: E402
from snowcam.fusion import COVER  # noqa: E402

FIELDS = ["snow_cover", "snowmaking", "fresh_snow"]


def vote(vals):
    c = Counter(vals).most_common()
    return None if not c or (len(c) > 1 and c[0][1] == c[1][1]) else c[0][0]


def rules(seq):
    """seq: [(ts, value)] of one day, oldest first, values only."""
    end = seq[-1][0]
    return {"last": seq[-1][1],
            "vote last 3": vote([v for _, v in seq[-3:]]),
            "vote last 3 h": vote([v for t, v in seq if t >= end - timedelta(hours=3)]),
            "last two agree": seq[-1][1] if len(seq) > 1 and seq[-1][1] == seq[-2][1] else None,
            "vote day": vote([v for _, v in seq])}


def main(db, since="2026-12-05"):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    reg = load_registry()
    pub = {r["resort"]: set(json.loads(r["fields"] or "[]")) for r in con.execute("select * from publish_state where publish=1")}
    gone = retract.load(datetime.now(timezone.utc), days=60)
    days = defaultdict(list)
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)):
        if r["resort"] not in pub or r["resort"] not in reg.resorts:
            continue
        f, t = json.loads(r["fused"] or "{}"), datetime.fromisoformat(r["ts"])
        day = t.astimezone(ZoneInfo(reg.resorts[r["resort"]].get("tz") or "America/New_York")).date()
        dead = gone.get(r["resort"], {}).get(t.astimezone(timezone.utc).isoformat(timespec="seconds"), [])
        for k in FIELDS:
            v = f.get(k)
            if v is not None and k in pub[r["resort"]] and k not in dead:
                days[(r["resort"], k, day)].append((t, COVER.get(v, v) if k == "snow_cover" else v if k != "fresh_snow" else ("none" if v == "none" else "new")))
    score, n_days, hours = defaultdict(Counter), Counter(), defaultdict(list)
    for (rid, k, day), seq in days.items():
        n_days[k] += 1
        nxt = days.get((rid, k, day + timedelta(days=1)))
        hours[k].append(seq[-1][0].astimezone(ZoneInfo(reg.resorts[rid].get("tz") or "America/New_York")).hour)
        if not nxt:
            continue
        snow = con.execute("select sum(snow_mm) m from weather_hours where resort=? and hour>=? and hour<=?",
                           (rid, seq[-1][0].isoformat(), nxt[0][0].isoformat())).fetchone()["m"]
        if snow is None or snow >= 10:
            continue
        truth = vote([v for t, v in nxt if t <= nxt[0][0] + timedelta(hours=3)])
        if truth is None:
            continue
        for name, v in rules(seq).items():
            score[(k, name)]["blank" if v is None else "same" if v == truth else "other"] += 1
    for k in FIELDS:
        h = Counter(hours[k])
        print(f"\n{k}: {n_days[k]} resort-days; local hour of the last value: {dict(sorted(h.items()))}")
        for (kk, name), c in score.items():
            if kk == k:
                s = c["same"] + c["other"]
                print(f"  {name:15} same {c['same']}/{s} = {c['same'] / max(s, 1):.1%}  blank {c['blank']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
