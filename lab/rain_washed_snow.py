"""Student "new snow" after a warm rain day with only a trace of forecast snow since (12-24, no model calls).

Usage: python lab/rain_washed_snow.py <snowcam.db> [labels.json]
Lists student v5 published fresh_snow dusting/light/heavy reads since 12-04 with a 24 h high above 5 C, 5 mm+ of rain and
under 6 mm of forecast snow since the last hour above 5 C (the wider net), marks those weather.new_snow_doubt() now holds
as "rain day" (HELD), and with labels.json ({"<cam>|<ts16>": "n" no new snow | "s" new snow | "u" can't tell};
snowcam-lab labels/rain-washed-eye-2026-12-24.json) scores held and kept.
"""
import json, sqlite3, sys
from collections import Counter
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
from snowcam import weather

con = sqlite3.connect(sys.argv[1])
resorts = sorted((r[0] for r in con.execute("select distinct resort from weather_hours")), key=len, reverse=True)
resort = lambda cam: next((r for r in resorts if cam.startswith(r + "-")), None)
labels = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
score = Counter()
for cam, ts, val, conf in con.execute(
        "select cam, ts, json_extract(fields,'$.fresh_snow.value'), json_extract(fields,'$.fresh_snow.conf') from readings"
        " where ts>='2026-12-04' and model like 'student%' and json_extract(fields,'$.fresh_snow.value') in ('dusting','light','heavy')"
        " and json_extract(fields,'$.fresh_snow.conf')>0 order by ts").fetchall():
    r = resort(cam)
    if not r:
        continue
    at = datetime.fromisoformat(ts)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select snow_mm, temp_c, qpf_mm from weather_hours where resort=? and hour>? and hour<=? order by hour",
                       (r, (h0 - timedelta(hours=24)).isoformat(), h0.isoformat())).fetchall()
    warm = [i for i, x in enumerate(rows) if x[1] is not None and x[1] > weather.TOO_WARM_C]
    rain = sum(x[2] or 0 for x in rows if x[1] is not None and x[1] > 0 and not x[0])
    if len(rows) < 22 or not warm or rain < weather.WASHED_RAIN_MM or sum(x[0] or 0 for x in rows[warm[-1] + 1:]) >= 6:
        continue
    why = weather.new_snow_doubt(con, r, at, val, conf, student=True) or ""
    held = "rain day" in why
    lab = labels.get(f"{cam}|{ts[:16]}")
    score[("held" if held else "kept", lab)] += 1
    print("HELD" if held else "kept", cam, ts[:16], val, round(conf, 2), f"{rows[-1][1]:.0f} C at the frame", f"rain {rain:.1f} mm", lab or "")
print(dict(score))
