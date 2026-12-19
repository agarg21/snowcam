"""Should snowy() take the past 24 h from NOAA's observed snow instead of the old forecast? (12-19, no model calls)

Usage: python lab/observed_snowy.py <snowcam.db with snow_obs backfilled over the days asked>
1. resort-hours (14-23Z) by old rule x new rule; 2. at trail/summit reads, student v3 (sure on all fields) and Haiku against
Sonnet's checks, by the same split. An analysis is used from 2.5 h after its end, when it was out on 12-19.
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
sys.path.insert(0, ".")
from snowcam import cli, describe, student, verify, weather

con = sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
reg = cli.load_registry(); describe.apply(reg, con)
role = {c.id: (c.role, c.resort_id) for c in reg.cams}
memo = {}


def rules(rid, t):
    """(old snowy, new snowy) at the hour of t, None when the forecast is unknown or has under 20 past hours."""
    t = t.replace(minute=30, second=0, microsecond=0)
    if (rid, t) not in memo:
        s = weather.summary(con, rid, t)
        o = weather.observed(con, rid, t - timedelta(hours=2.5))
        if not s or s["hours_past"] < 20 or not o:
            memo[rid, t] = None
        else:
            h0 = t.replace(minute=0)
            since = con.execute("select sum(snow_mm) from weather_hours where resort=? and hour>=? and hour<?",
                                (rid, o[1].isoformat(), h0.isoformat())).fetchone()[0] or 0
            nxt = s["snow_next24_cm"] >= weather.SNOWY_CM
            memo[rid, t] = (nxt or s["snow_past24_cm"] >= weather.SNOWY_CM, nxt or o[0] * 2.54 + since / 10 >= weather.SNOWY_CM)
    return memo[rid, t]


name = lambda r: {(1, 1): "both snowy", (0, 0): "both calm", (1, 0): "forecast only", (0, 1): "observed only"}[tuple(map(int, r))]
hours, days = Counter(), defaultdict(set)
for rid in reg.resorts:
    t = datetime.fromisoformat("2026-11-29T14:00:00+00:00")
    while t < datetime.fromisoformat("2026-12-19T00:00:00+00:00"):
        if 14 <= t.hour and (r := rules(rid, t)):
            hours[name(r)] += 1; days[name(r)].add((rid, t.date()))
        t += timedelta(hours=1)
for k, v in hours.most_common():
    print(f"{k:14s} {v:6d} resort-hours  {len(days[k])} resort-days")

acc, reads = defaultdict(lambda: [0, 0]), Counter()
for r in con.execute("select r.*, p.fields pf, p.sure ps, v.phase, v.fields vf, v.model vm from readings r join student_preds p on p.reading_id=r.id "
                     "left join verifications v on v.reading_id=r.id where r.model like 'claude-haiku%' and p.version like 'v3%'").fetchall():
    ro, rs = role.get(r["cam"], (None, None))
    if ro not in ("trail", "summit"):
        continue
    t = datetime.fromisoformat(r["ts"])
    if not (w := rules(rs, t)):
        continue
    near = "dry" if weather.snow_near(con, rs, t) is False else "snow near"
    solo = student.solo_fields(json.loads(r["pf"]), json.loads(r["ps"]))
    k = (name(w), near)
    reads[k, "student sure" if solo else "unsure"] += 1
    if not solo or not r["vf"] or "sonnet" not in (r["vm"] or "") or r["phase"] == "spot":
        continue
    g = json.loads(r["vf"])
    cs, ch = verify.compare(solo, g), verify.compare(json.loads(r["fields"]), g)
    for f in student.SOLO_VALUE:
        if isinstance(cs.get(f), bool) and isinstance(ch.get(f), bool):
            for who, c in (("student", cs), ("haiku", ch)):
                acc[k, f, who][0] += c[f]; acc[k, f, who][1] += 1
print()
for k, v in sorted(reads.items()):
    print(v, *k[0], k[1])
print()
for k, f in sorted({x[:2] for x in acc}):
    (a, n), (c, _) = acc[k, f, "student"], acc[k, f, "haiku"]
    print(f"{k[0]:14s} {k[1]:10s} {f:12s} student {a}/{n} {a/n:.0%}   haiku {c}/{n} {c/n:.0%}")
