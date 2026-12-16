"""Weather at each resort from the US National Weather Service (api.weather.gov; free, public domain).

Used for three things (owner, 2026-11-28: "don't wait for a storm, use the weather forecast"):
  * snowy(): did snow fall in the last 24 h, or is snow forecast in the next 24 h? On snowy resorts the
    first reader stays Haiku; elsewhere the student can read alone (snowcam/student.py).
  * storm checks: extra Sonnet checks on frames from snowy resorts (phase "storm" in verifications),
    to collect the snow-day cases the student is short of. They never count toward publishing.
  * a cross-check: a cam that reads fresh snow when the forecast had none (or the reverse) is listed.

The gridpoint forecast gives snowfall and precipitation in time blocks ("2026-11-28T12:00/PT6H").
Each block is spread evenly over its hours and stored per hour; a newer forecast overwrites the
hours it covers, so past hours keep the last forecast made for them (a short-range estimate, not a
measurement). One forecast fetch per resort at most every FETCH_EVERY_H hours.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

API = "https://api.weather.gov"
UA = "snowcam/0.1 (research prototype; https://github.com/agarg21/snowcam)"
FETCH_EVERY_H = 3
SNOWY_CM = 0.5  # 24 h snowfall at or above this, past or forecast, makes a resort "snowy"
STORM_PER_RESORT = 2  # storm checks per snowy resort per pass
STORM_PER_PASS = 10
STORM_PER_DAY = 40  # 12-03: 461 collected; a trickle keeps the snow-day yardstick

SCHEMA = """
create table if not exists weather_points (resort text primary key, grid_url text, fetched text);
create table if not exists weather_hours (resort text, hour text, snow_mm real, qpf_mm real, pop real,
    temp_c real, fetched text, primary key (resort, hour));
create table if not exists weather_fetch (resort text primary key, fetched text, ok integer, note text);
"""


def ensure(con) -> None:
    con.executescript(SCHEMA)


def _dur_hours(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?", iso)
    if not m:
        return 1
    return int(m.group(1) or 0) * 24 + int(m.group(2) or 0) or 1


def _hourly(series: dict, total: bool) -> dict[str, float]:
    """{'values': [{'validTime': 'start/PTnH', 'value': x}]} -> {hour iso: value}; totals are spread."""
    out = {}
    for v in (series or {}).get("values", []):
        if v.get("value") is None:
            continue
        start, dur = v["validTime"].split("/")
        t0 = datetime.fromisoformat(start).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        n = _dur_hours(dur)
        for k in range(n):
            out[(t0 + timedelta(hours=k)).isoformat()] = v["value"] / n if total else v["value"]
    return out


def _get(url: str) -> dict:
    r = requests.get(url, headers={"User-Agent": UA, "Accept": "application/geo+json"}, timeout=20)
    r.raise_for_status()
    return r.json()


def refresh(reg, con, now: datetime | None = None) -> None:
    """Fetch forecasts for resorts not fetched in the last FETCH_EVERY_H hours (4 at a time)."""
    ensure(con)
    now = now or datetime.now(timezone.utc)
    due_before = (now - timedelta(hours=FETCH_EVERY_H)).isoformat()
    last = dict(con.execute("select resort, fetched from weather_fetch where ok=1"))
    resorts = [(rid, r) for rid, r in reg.resorts.items() if r.get("lat") is not None and r.get("lon") is not None
               and (last.get(rid) or "") < due_before]
    if not resorts:
        print("weather: all forecasts fresh")
        return
    grids = {rid: (con.execute("select grid_url from weather_points where resort=?", (rid,)).fetchone() or [None])[0]
             for rid, _ in resorts}

    def one(item):  # network only; database writes stay on this thread's connection below
        rid, r = item
        try:
            return rid, _fetch_only(r, grids[rid]), None
        except Exception as e:
            return rid, None, f"{type(e).__name__}: {str(e)[:100]}"

    with ThreadPoolExecutor(4) as ex:
        results = {rid: (data, err) for rid, data, err in ex.map(one, resorts)}
    ok = 0
    for rid, (data, err) in results.items():
        if err:
            con.execute("insert or replace into weather_fetch values (?,?,0,?)", (rid, now.isoformat(), err))
            continue
        grid, hours = data
        con.execute("insert or replace into weather_points values (?,?,?)", (rid, grid, now.isoformat()))
        con.executemany("insert or replace into weather_hours values (?,?,?,?,?,?,?)",
                        [(rid, h, *v, now.isoformat()) for h, v in hours.items()])
        con.execute("insert or replace into weather_fetch values (?,?,1,'')", (rid, now.isoformat()))
        ok += 1
    con.commit()
    bad = {rid: err for rid, (_, err) in results.items() if err}
    print(f"weather: {ok} forecasts fetched, {len(bad)} failed" + (f" {dict(list(bad.items())[:5])}" if bad else ""))


def _fetch_only(resort: dict, grid: str | None):
    """Network part of a fetch (no database): returns (grid url, {hour: (snow, qpf, pop, temp)})."""
    if not grid:
        grid = _get(f"{API}/points/{float(resort['lat']):.4f},{float(resort['lon']):.4f}")["properties"]["forecastGridData"]
    g = _get(grid)["properties"]
    snow = _hourly(g.get("snowfallAmount"), True)
    qpf = _hourly(g.get("quantitativePrecipitation"), True)
    pop = _hourly(g.get("probabilityOfPrecipitation"), False)
    temp = _hourly(g.get("temperature"), False)
    return grid, {h: (snow.get(h), qpf.get(h), pop.get(h), temp.get(h)) for h in sorted(set(snow) | set(qpf))}


def summary(con, resort_id: str, now: datetime | None = None) -> dict | None:
    """Snowfall (cm) in the 24 h before and after now, from stored hours; None if we have no forecast."""
    ensure(con)
    now = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    lo, mid, hi = (now - timedelta(hours=24)).isoformat(), now.isoformat(), (now + timedelta(hours=24)).isoformat()
    rows = con.execute("select hour, snow_mm, qpf_mm, pop from weather_hours where resort=? and hour>=? and hour<?",
                       (resort_id, lo, hi)).fetchall()
    if not rows:
        return None
    past = [r for r in rows if r[0] < mid]
    nxt = [r for r in rows if r[0] >= mid]
    return {"snow_past24_cm": round(sum(r[1] or 0 for r in past) / 10, 1),
            "snow_next24_cm": round(sum(r[1] or 0 for r in nxt) / 10, 1),
            "precip_next24_mm": round(sum(r[2] or 0 for r in nxt), 1),
            "pop_next24_max": max((r[3] or 0 for r in nxt), default=0),
            "hours_past": len(past), "hours_next": len(nxt)}


FEED_MAX_AGE_H = 12


def forecast(con, resort_id: str, resort: dict, now: datetime | None = None) -> dict | None:
    """The feed's forecast block (owner 11-29: show expected snow on the resort pages). Inches, from
    the NWS gridpoint forecast for the resort's map point (a 2.5 km cell; base and summit can differ).
    None when the latest fetch is older than FEED_MAX_AGE_H hours, so a page never shows a stale one."""
    ensure(con)
    now = (now or datetime.now(timezone.utc))
    row = con.execute("select fetched from weather_fetch where resort=? and ok=1", (resort_id,)).fetchone()
    if not row or datetime.fromisoformat(row[0]) < now - timedelta(hours=FEED_MAX_AGE_H):
        return None
    h0 = now.replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select hour, snow_mm, pop from weather_hours where resort=? and hour>=? and hour<?",
                       (resort_id, h0.isoformat(), (h0 + timedelta(hours=72)).isoformat())).fetchall()
    if len(rows) < 60:  # need (nearly) the whole 3 days
        return None
    inch = lambda mm: round(mm / 25.4, 1)
    nxt24 = [r for r in rows if r[0] < (h0 + timedelta(hours=24)).isoformat()]
    lat, lon = float(resort["lat"]), float(resort["lon"])
    return {"snow_next24_in": inch(sum(r[1] or 0 for r in nxt24)),
            "snow_next72_in": inch(sum(r[1] or 0 for r in rows)),
            "precip_chance_next24_pct": int(max((r[2] or 0 for r in nxt24), default=0)),
            "fetched_at": datetime.fromisoformat(row[0]).isoformat(timespec="seconds"),
            "source": "US National Weather Service forecast",
            "source_url": f"https://forecast.weather.gov/MapClick.php?lat={lat:.4f}&lon={lon:.4f}",
            "basis": "forecast for the resort's map point; snow at the base and summit can differ"}


def snowy(con, resort_id: str, now: datetime | None = None) -> bool | None:
    """True when snow fell (per forecast) in the last 24 h or is forecast in the next 24 h; None if unknown."""
    s = summary(con, resort_id, now)
    if s is None:
        return None
    return s["snow_past24_cm"] >= SNOWY_CM or s["snow_next24_cm"] >= SNOWY_CM


NEAR_BEFORE_H, NEAR_AFTER_H = 2, 3  # "snow near": forecast snow in the 2 h before this hour through the 3 h after it


def snow_near(con, resort_id: str, now: datetime | None = None) -> bool | None:
    """True when the stored forecast has any snow from NEAR_BEFORE_H hours before this hour through NEAR_AFTER_H
    hours after it (snow falling now or about to); None if those hours are not all known (12-04, S0d routing)."""
    ensure(con)
    h0 = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select snow_mm from weather_hours where resort=? and hour>=? and hour<=?",
                       (resort_id, (h0 - timedelta(hours=NEAR_BEFORE_H)).isoformat(),
                        (h0 + timedelta(hours=NEAR_AFTER_H)).isoformat())).fetchall()
    if len(rows) < NEAR_BEFORE_H + NEAR_AFTER_H + 1:
        return None
    return any((r[0] or 0) > 0 for r in rows)


TOO_WARM_C = 5.0
# What the first readers may not claim when it is this warm at the resort's map point (12-16). Eyeballed, NWS hours
# above 5 C: student "guns on" 12-04..12-15, 0 of 16 right (drops on the lens, fog, hotel steam, low sun); Haiku "guns
# on" 11-29 + 12-01, about 3 of 43 right (Keystone's upper mountain x2, Beech at dawn), and Sonnet agreed with
# several wrong ones (Winterplace: mown grass at 10 C). Student "snowing" there (41 reads) is fog or
# rain, some over bare grass; only one (Snoqualmie 12-10) could be snow. At 3-5 C real cases
# exist (Winterplace guns, Keystone and Telluride snow on cams above the map point), so the line is not lower.
WARM_FALSE = {"snowmaking": "on", "precip_now": "snow"}


def too_warm(con, resort_id: str, at: datetime) -> bool:
    """True when the stored forecast is above TOO_WARM_C in the hour before, of and after `at` (all three known)."""
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select temp_c from weather_hours where resort=? and hour>=? and hour<=?",
                       (resort_id, (h0 - timedelta(hours=1)).isoformat(), (h0 + timedelta(hours=1)).isoformat())).fetchall()
    return len(rows) == 3 and all(r[0] is not None and r[0] > TOO_WARM_C for r in rows)


def hold_warm(con, resort_id: str, ts: str, fields: dict) -> dict:
    """A read's fields with "guns on" / "snowing" held as unsure (conf 0, `held` keeps the old one) when it is too
    warm for either. Held, never flipped: a held value is neither published nor scored, like a stale-clock read."""
    hit = [k for k, v in WARM_FALSE.items() if isinstance(fields.get(k), dict) and fields[k].get("value") == v]
    if not hit or not too_warm(con, resort_id, datetime.fromisoformat(ts)):
        return fields
    return {k: ({**v, "conf": 0.0, "held": v.get("conf")} if k in hit else v) for k, v in fields.items()}


def report(reg, con) -> str:
    """Snowy resorts now, and cams whose fresh-snow reads disagree with the forecast (last 24 h)."""
    ensure(con)
    lines, snowing = [], []
    for rid in reg.resorts:
        s = summary(con, rid)
        if s and (s["snow_past24_cm"] >= SNOWY_CM or s["snow_next24_cm"] >= SNOWY_CM):
            snowing.append(f"{rid} (past 24 h {s['snow_past24_cm']} cm, next 24 h {s['snow_next24_cm']} cm)")
    lines.append(f"weather: {len(snowing)} snowy resorts: " + ", ".join(snowing[:40]))
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    odd = []
    for row in con.execute("select cam, ts, fields from readings where ts>=? and model like 'claude-haiku%'", (since,)):
        try:
            cam = reg.cam(row[0])
        except KeyError:
            continue
        fresh = (json.loads(row[2] or "{}").get("fresh_snow") or {})
        v = fresh.get("value") if isinstance(fresh, dict) else fresh
        if v in (None, "unknown"):
            continue
        s = summary(con, cam.resort_id, datetime.fromisoformat(row[1]))
        if s is None or s["hours_past"] < 20:  # no forecast history yet for the day before this read
            continue
        if v != "none" and s["snow_past24_cm"] == 0:
            odd.append(f"{row[0]} fresh={v} but forecast had no snow")
        elif v == "none" and s["snow_past24_cm"] >= 5:
            odd.append(f"{row[0]} fresh=none but forecast had {s['snow_past24_cm']} cm")
    lines.append(f"weather cross-check, last 24 h: {len(odd)} reads disagree with the forecast")
    lines += [f"  {x}" for x in sorted(set(odd))[:25]]
    return "\n".join(lines)
