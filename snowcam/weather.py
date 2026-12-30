"""Weather at each resort from the US National Weather Service (free, public domain).

12-21 (data request SC5): api.weather.gov's robots.txt says "Disallow: /", so it is no longer read. The same forecast comes from
two public NWS services without a robots.txt (robots_ok() asks again before every refresh and stops if that changes):
  * forecast.weather.gov, the page each resort's forecast link opens, in its XML form: hourly precipitation, chance of
    precipitation and temperature for a week, one request per resort;
  * digital.weather.gov, the National Digital Forecast Database's XML service: snowfall per 6 h for about 2.5 days, one request
    per ND_POINTS resorts.
Held against the API values stored 2 h earlier, 113 resorts: temperature, chance and precipitation the same on 98% of 15,000 hours.
Snow after the last NDFD block is worked out from precipitation and temperature: see SNOW_RATIO.

Used, with NOAA's observed-snow analysis (refresh_observed), for three things (owner, 2026-11-28: "don't wait for a storm, use the weather forecast"):
  * snowy(): did snow fall in the last 24 h, or is snow forecast in the next 24 h? On snowy resorts the
    first reader stays Haiku; elsewhere the student can read alone (snowcam/student.py).
  * storm checks: extra Sonnet checks on frames from snowy resorts (phase "storm" in verifications),
    to collect the snow-day cases the student is short of. They never count toward publishing.
  * a cross-check: a cam that reads fresh snow when the forecast had none (or the reverse) is listed.

Snowfall comes in 6 h blocks. Each is spread evenly over its hours and stored per hour; a newer forecast overwrites the
hours it covers, so past hours keep the last forecast made for them (a short-range estimate, not a
measurement). One forecast fetch per resort at most every FETCH_EVERY_H hours.
"""
from __future__ import annotations

import json
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

PAGE_URL = "https://forecast.weather.gov/MapClick.php"
ND_URL = "https://digital.weather.gov/xml/sample_products/browser_interface/ndfdXMLclient.php"
ND_POINTS = 50  # points per request; the service answers for the first 100 only and drops the rest without a word (12-21)
UA = "snowcam/0.1 (research prototype; https://github.com/agarg21/snowcam)"
FETCH_EVERY_H = 3
SNOWY_CM = 0.5  # 24 h snowfall at or above this, past or forecast, makes a resort "snowy"
STORM_PER_RESORT = 2  # storm checks per snowy resort per pass
STORM_PER_PASS = 10
STORM_PER_DAY = 20  # 12-03: 461 collected; a trickle keeps the snow-day yardstick (12-19: 40 -> 20, S0d step 4)

SCHEMA = """
create table if not exists weather_points (resort text primary key, grid_url text, fetched text);
create table if not exists weather_hours (resort text, hour text, snow_mm real, qpf_mm real, pop real,
    temp_c real, fetched text, primary key (resort, hour));
create table if not exists weather_fetch (resort text primary key, fetched text, ok integer, note text);
create table if not exists weather_ski (resort text primary key, fetched text, elev_ft integer, hours json);
create table if not exists snow_obs (resort text, valid text, inches real, fetched text, primary key (resort, valid));
create table if not exists snow_obs_file (valid text primary key, modified text, fetched text);
"""


def ensure(con) -> None:
    con.executescript(SCHEMA)


# mm of snow per mm of forecast precipitation, by temperature (C, 2 degree bins named by their lower edge), from the 20,606
# hours of 11-30..12-29 where NWS gave both. Used only where NDFD gives no snowfall (after its last block, 60 to 72 h out). On the
# same hours in 12 h blocks with 0.5 in. or more, this misses NWS's own snowfall by 0.28 in. (median; 1.3 at the 90th percentile);
# leaving those hours at zero would miss 2.2 in. on average.
SNOW_RATIO = {-16: 15.8, -14: 16.5, -12: 16.8, -10: 17.0, -8: 15.8, -6: 14.3, -4: 12.2, -2: 10.0, 0: 4.6, 2: 0.8, 4: 0.1, 6: 0.0}


def snow_from_precip(qpf_mm: float | None, temp_c: float | None) -> float | None:
    if qpf_mm is None or temp_c is None:
        return None
    return qpf_mm * SNOW_RATIO[max(-16, min(6, int(temp_c // 2) * 2))]


def _get(url: str, params: dict) -> bytes:
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    return r.content


def _utc_hour(iso: str) -> datetime:
    return datetime.fromisoformat(iso.strip()).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _values(e) -> list[float | None]:
    return [float(v.text) if v.text and v.text.strip() else None for v in e.findall("value")]


def _page_hours(xml: bytes) -> dict[str, tuple]:
    """{hour iso: (precipitation mm, chance %, temperature C)} from one resort's forecast page in XML. Raises when a series is
    missing or does not line up with the hours: a shifted series would be worse than none."""
    root = ET.fromstring(xml)
    hours = [_utc_hour(t.text) for t in root.iter("start-valid-time")]
    par = root.find(".//parameters")
    temp = next((e for e in par.findall("temperature") if e.get("type") == "hourly"), None) if par is not None else None
    qpf, pop = (par.find("hourly-qpf"), par.find("probability-of-precipitation")) if par is not None else (None, None)
    if temp is None or qpf is None or pop is None:
        raise ValueError("forecast page without hourly temperature, precipitation or chance")
    if qpf.get("units") != "inches":
        raise ValueError(f"forecast page precipitation in {qpf.get('units')}")
    t, q, p = _values(temp), _values(qpf), _values(pop)
    if not hours or not len(hours) == len(t) == len(q) == len(p):
        raise ValueError(f"forecast page series do not line up: {len(hours)} hours, {len(t)}, {len(q)}, {len(p)}")
    return {h.isoformat(): (None if b is None else b * 25.4, c, None if a is None else (a - 32) / 1.8)
            for h, a, b, c in zip(hours, t, q, p)}


# 12-21: how cold and windy the ski day will be, from the same page (no extra request). Wind is in mph: the page's own wind chill
# follows from its temperature and wind only in that unit.
SKI_HOURS = range(9, 16)  # hours starting 9 am to 3 pm local, i.e. 9 am to 4 pm
OUTLOOK_REFETCH_LOCAL = SKI_HOURS[-1] + 1  # 4 pm local: a fetch from then on covers the 7th day's 3 pm hour (168 h ahead)
PRECIP_KINDS = {"rain": "rain", "rain showers": "rain", "drizzle": "rain", "thunderstorms": "rain", "snow": "snow", "snow showers": "snow",
                "blowing snow": None, "freezing rain": "freezing rain", "freezing drizzle": "freezing rain", "ice pellets": "sleet",
                "sleet": "sleet"}


def _ski_hours(xml: bytes, tz: str) -> tuple[int | None, dict[str, list]]:
    """(elevation in ft of the forecast cell, {hour iso: [temperature F, wind chill F, wind mph, gust mph, chance %, [kinds]]}) for the
    ski hours of each day in the page. Raises when a series is missing or does not line up; a gust or wind chill NWS leaves blank is None."""
    zone, root = ZoneInfo(tz), ET.fromstring(xml)
    hours = [_utc_hour(t.text) for t in root.iter("start-valid-time")]
    par = root.find(".//parameters")
    pick = lambda tag, kind: _values(next(e for e in par.findall(tag) if e.get("type") == kind))
    kinds = [sorted({k for v in w.findall("value") if (k := PRECIP_KINDS.get(v.get("weather-type") or ""))})
             for w in par.find("weather").findall("weather-conditions")]
    series = (pick("temperature", "hourly"), pick("temperature", "wind chill"), pick("wind-speed", "sustained"), pick("wind-speed", "gust"),
              _values(par.find("probability-of-precipitation")), kinds)
    if not hours or any(len(x) != len(hours) for x in series):
        raise ValueError(f"ski hours do not line up: {len(hours)} hours, {[len(x) for x in series]}")
    high = root.findtext(".//location/height")
    return (int(float(high)) if high else None,
            {h.isoformat(): list(v) for h, *v in zip(hours, *series) if h.astimezone(zone).hour in SKI_HOURS})


def _store_ski(con, rid: str, elev: int | None, hours: dict, now: datetime) -> None:
    """Hours already past keep the last forecast made for them, so today's numbers still cover the whole ski day."""
    old = con.execute("select hours from weather_ski where resort=?", (rid,)).fetchone()
    first, since = min(hours, default=""), (now - timedelta(hours=12)).isoformat()
    kept = {h: v for h, v in json.loads(old[0]).items() if since <= h < first} if old else {}
    con.execute("insert or replace into weather_ski values (?,?,?,?)", (rid, now.isoformat(), elev, json.dumps(kept | hours, separators=(",", ":"))))


def ski_days(con, resort_id: str, tz: str, now: datetime) -> dict | None:
    """The feed's day-by-day outlook: up to 7 ski days from today (from tomorrow once today's lifts are about to stop), each only when
    all its hours are known. None when the latest fetch is older than FEED_MAX_AGE_H."""
    ensure(con)
    row = con.execute("select fetched, elev_ft, hours from weather_ski where resort=?", (resort_id,)).fetchone()
    if not row or datetime.fromisoformat(row[0]) < now - timedelta(hours=FEED_MAX_AGE_H):
        return None
    zone, by = ZoneInfo(tz), {}
    for h, v in json.loads(row[2]).items():
        by.setdefault(datetime.fromisoformat(h).astimezone(zone).date(), []).append(v)
    here = now.astimezone(zone)
    first = here.date() + timedelta(days=here.hour >= SKI_HOURS[-1])
    snow_until = datetime.fromisoformat(row[0]) + timedelta(hours=72)
    days = []
    for d in sorted(by):
        v = by[d]
        if d < first or len(v) != len(SKI_HOURS) or any(x[0] is None or x[2] is None for x in v):
            continue
        temps, pops = [x[0] for x in v], [x[4] for x in v if x[4] is not None]
        # NWS gives no wind chill in mild or still air: the temperature stands for it
        day = {"date": d.isoformat(), "temp_high_f": round(max(temps)), "temp_low_f": round(min(temps)),
               "wind_chill_low_f": round(min(min(x[0], x[1]) if x[1] is not None else x[0] for x in v)),
               "wind_max_mph": round(max(x[2] for x in v))}
        if gusts := [x[3] for x in v if x[3] is not None]:
            day["gust_max_mph"] = round(max(gusts))
        if len(pops) == len(v):
            day["precip_chance_pct"] = round(max(pops))
        if kinds := sorted({k for x in v for k in x[5]}):
            day["precip"] = kinds
        lo = datetime(d.year, d.month, d.day, tzinfo=zone).astimezone(timezone.utc)
        hi = (datetime(d.year, d.month, d.day, tzinfo=zone) + timedelta(days=1)).astimezone(timezone.utc)
        snow = con.execute("select snow_mm from weather_hours where resort=? and hour>=? and hour<? and snow_mm is not null",
                           (resort_id, lo.isoformat(), hi.isoformat())).fetchall()
        if hi <= snow_until and len(snow) == round((hi - lo).total_seconds() / 3600):
            day["snow_in"] = round(sum(r[0] for r in snow) / 25.4, 1)
        days.append(day)
    return {"elev_ft": row[1], "days": days[:7]} if days else None


def _ndfd_snow(xml: bytes, n: int) -> list[dict[str, float]]:
    """Per point asked for, in order: {hour iso: snow mm}, each block spread over its hours; {} for a point without snowfall."""
    root = ET.fromstring(xml)
    layouts = {t.find("layout-key").text: ([_utc_hour(x.text) for x in t.findall("start-valid-time")],
                                           [_utc_hour(x.text) for x in t.findall("end-valid-time")]) for t in root.iter("time-layout")}
    out: list[dict[str, float]] = [{} for _ in range(n)]
    for par in root.iter("parameters"):
        i = int(par.get("applicable-location").removeprefix("point")) - 1
        for e in par.findall("precipitation"):
            if e.get("type") != "snow":
                continue
            if e.get("units") != "inches":
                raise ValueError(f"NDFD snowfall in {e.get('units')}")
            for start, end, v in zip(*layouts[e.get("time-layout")], _values(e), strict=True):
                k = int((end - start).total_seconds() // 3600)
                if v is not None and k > 0:
                    out[i].update({(start + timedelta(hours=j)).isoformat(): v * 25.4 / k for j in range(k)})
    return out


def _snow_for(items: list, now: datetime) -> list[dict[str, float]]:
    day = lambda d: f"{d:%Y-%m-%dT%H:00:00}"
    return _ndfd_snow(_get(ND_URL, {"listLatLon": " ".join(f"{float(r['lat']):.4f},{float(r['lon']):.4f}" for _, r in items),
                                    "product": "time-series", "begin": day(now - timedelta(hours=6)), "end": day(now + timedelta(hours=96)),
                                    "Unit": "e", "snow": "snow"}), len(items))


def _robots_block() -> str | None:
    from .ytscan import robots_ok
    for url in (PAGE_URL, ND_URL):
        ok, why = robots_ok(url, UA)
        if not ok:
            return f"{url.split('/')[2]} closed to us: {why}"
    return None


def _week_ahead_due(r: dict, last: str | None, now: datetime) -> bool:
    """12-25: today leaves the outlook once its lifts are about to stop, and the page covers 168 hours from the hour it is asked, so
    the 7th day's last ski hour is known only from a fetch at OUTLOOK_REFETCH_LOCAL or later. Until then the outlook had 6 days for
    1 to 5 hours every evening (West: 3 pm PT to the 03Z pass). One extra fetch a day per resort, at the first pass after that hour."""
    if not last or not r.get("tz"):
        return False
    here = now.astimezone(ZoneInfo(r["tz"]))
    if here.hour < OUTLOOK_REFETCH_LOCAL:
        return False
    return datetime.fromisoformat(last) < here.replace(hour=OUTLOOK_REFETCH_LOCAL, minute=0, second=0, microsecond=0)


def refresh(reg, con, now: datetime | None = None) -> None:
    """Fetch forecasts for resorts not fetched in the last FETCH_EVERY_H hours, or whose map point moved since (4 at a time)."""
    ensure(con)
    now = now or datetime.now(timezone.utc)
    due_before = (now - timedelta(hours=FETCH_EVERY_H)).isoformat()
    last = dict(con.execute("select resort, fetched from weather_fetch where ok=1"))
    point = lambda r: f"{float(r['lat']):.4f},{float(r['lon']):.4f}"
    asked = dict(con.execute("select resort, grid_url from weather_points"))  # 12-21: the point of the last good fetch (before: an API address)
    resorts = [(rid, r) for rid, r in reg.resorts.items() if r.get("lat") is not None and r.get("lon") is not None
               and ((last.get(rid) or "") < due_before or asked.get(rid) != point(r) or _week_ahead_due(r, last.get(rid), now))]
    if not resorts:
        print("weather: all forecasts fresh")
        return
    if why := _robots_block():
        print(f"weather: nothing fetched, {why}")
        return
    snow, results, ski = {}, {}, {}
    for i in range(0, len(resorts), ND_POINTS):
        part = resorts[i:i + ND_POINTS]
        try:
            for (rid, _), s in zip(part, _snow_for(part, now)):
                snow[rid] = s
                if not s:
                    results[rid] = (None, "no snowfall forecast in NDFD")
        except Exception as e:
            results.update({rid: (None, f"NDFD {type(e).__name__}: {str(e)[:100]}") for rid, _ in part})

    def one(item):  # network only; database writes stay on this thread's connection below
        rid, r = item
        try:
            page = _get(PAGE_URL, {"lat": f"{float(r['lat']):.4f}", "lon": f"{float(r['lon']):.4f}", "FcstType": "digitalDWML"})
            hours = _page_hours(page)
        except Exception as e:
            return rid, None, f"{type(e).__name__}: {str(e)[:100]}"
        try:  # an extra for the pages: a fault here never costs the forecast itself
            ski[rid] = _ski_hours(page, r["tz"])
        except Exception as e:
            ski[rid] = f"{type(e).__name__}: {str(e)[:100]}"
        return rid, hours, None

    with ThreadPoolExecutor(4) as ex:
        results.update({rid: (data, err) for rid, data, err in ex.map(one, [x for x in resorts if x[0] not in results])})
    ok = filled = 0
    for rid, (hours, err) in results.items():
        if err:  # an earlier good fetch keeps its time, so the feed shows it until FEED_MAX_AGE_H
            con.execute("insert into weather_fetch values (?,?,0,?) on conflict (resort) do update set note=excluded.note, "
                        "fetched=case when ok=1 then fetched else excluded.fetched end", (rid, now.isoformat(), err))
            continue
        rows = []
        for h, (qpf, pop, temp) in hours.items():
            mm = snow[rid].get(h)
            if mm is None:
                mm = snow_from_precip(qpf, temp)
                filled += h < (now + timedelta(hours=72)).isoformat() and bool(mm)
            rows.append((rid, h, mm, qpf, pop, temp, now.isoformat()))
        con.executemany("insert or replace into weather_hours values (?,?,?,?,?,?,?)", rows)
        con.execute("insert or replace into weather_fetch values (?,?,1,'')", (rid, now.isoformat()))
        con.execute("insert or replace into weather_points values (?,?,?)", (rid, point(reg.resorts[rid]), now.isoformat()))
        if isinstance(ski.get(rid), tuple):
            _store_ski(con, rid, *ski[rid], now)
        ok += 1
    con.commit()
    bad = {rid: err for rid, (_, err) in results.items() if err}
    print(f"weather: {ok} forecasts fetched, {len(bad)} failed, {filled} snowy hours inside 72 h worked out from precipitation"
          + (f" {dict(list(bad.items())[:5])}" if bad else ""))
    if no_ski := {rid: v for rid, v in ski.items() if isinstance(v, str)}:
        print(f"weather: no ski-day outlook at {len(no_ski)} resorts {dict(list(no_ski.items())[:5])}")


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


# Snow that fell, not forecast: NOAA's National Gridded Snowfall Analysis (NOHRSC; observers' reports, radar and model ratios on a
# 0.04 degree grid, about 4 km; free, public domain). 24 h totals at 00Z and 12Z, in inches, rerun for 5 days as late reports come in.
# robots.txt (read 12-19) closes *.nc and *.png but not the .tif files. Covers the lower 48 only: Alyeska gets none.
OBS_URL = "https://www.nohrsc.noaa.gov/snowfall/data/{v:%Y%m}/sfav2_CONUS_24h_{v:%Y%m%d%H}.tif"
OBS_WEST, OBS_NORTH, OBS_STEP, OBS_SHAPE = -126.0, 55.0, 0.04, (850, 1500)
# 12-29: NOAA reruns each file about hourly (Last-Modified of the 12-29 12Z file 20:17Z, of 12-28 12Z 18:41Z the next day), and the first
# issue can be far off: on 12-29 Hunter 16.1 in. until the 19:19Z refetch, then 5.0 (Windham 11.9 -> 3.5, Killington 10.9 -> 14.6). Feed
# history 12-19..12-29: of 2,345 resort-periods fetched again, 103 moved by 3 in. or more and 106 crossed the 3 in. line that sizes new
# snow (DR5). So the stored analysis is fetched again every 2 h, not 6 (one 390 KB file, about 12 a day, $0).
OBS_REFETCH_H = 2  # a stored analysis is fetched again this often, for its late reports
OBS_MAX_AGE_H = 15  # the 12Z total serves a resort's whole day, until about 10 pm Eastern
# DR6 (12-30): when is a number settled? NOAA's Last-Modified on the file we stored says when NOAA made that version (it reruns about
# hourly, 12-28 12Z still rerun at 22:43Z the next day), so `issued_at` in the feed is that time, not our fetch. A version made 6 h or
# more after the period ended is "settled" (the pages' R11 rule). Feed history 12-18..12-29, 2,345 resort-periods with a first value
# under 6 h and a later one: a first value of 3 in. or more settled at 3+ on 280 of 326 (86%), 6 in. or more on 162 of 165 (98%).
OBS_SETTLED_H = 6
HEAVY_EARLY_IN = 6.0  # before then, the student's "new snow" is sized "heavy" only from this much


def _obs_get(url: str) -> tuple[bytes, str | None] | None:
    """(file, NOAA's Last-Modified as UTC ISO or None), or None when the file is not made yet."""
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    if r.status_code == 404:  # not made yet
        return None
    r.raise_for_status()
    mod = r.headers.get("Last-Modified")
    try:
        mod = parsedate_to_datetime(mod).astimezone(timezone.utc).isoformat() if mod else None
    except (TypeError, ValueError):
        mod = None
    return r.content, mod


def _obs_grid(tif: bytes):
    """The analysis as an array of inches; raises when the file is not the grid we know."""
    import io

    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(tif))
    scale, tie = im.tag_v2.get(33550), im.tag_v2.get(33922)
    a = np.array(im)
    if (a.shape != OBS_SHAPE or not scale or not tie or abs(scale[0] - OBS_STEP) > 1e-6
            or abs(tie[3] - OBS_WEST) > 1e-6 or abs(tie[4] - OBS_NORTH) > 1e-6):
        raise ValueError(f"unexpected snowfall grid {a.shape} {scale} {tie}")
    return a


def obs_at(grid, lat: float, lon: float) -> float | None:
    """Inches in the grid cell that holds this point; None off the grid or where the analysis has no value."""
    row, col = int((OBS_NORTH - lat) // OBS_STEP), int((lon - OBS_WEST) // OBS_STEP)
    if not (0 <= row < grid.shape[0] and 0 <= col < grid.shape[1]):
        return None
    v = float(grid[row, col])
    return round(v, 2) if 0 <= v < 200 else None


def refresh_observed(reg, con, now: datetime | None = None) -> str:
    """Store the newest 24 h snowfall analysis at every resort's map point: the last 12-hourly one, or the one before
    it while that is not out. At most one file is stored per call."""
    ensure(con)
    now = now or datetime.now(timezone.utc)
    last = now.replace(hour=now.hour // 12 * 12, minute=0, second=0, microsecond=0)
    for valid in (last, last - timedelta(hours=12)):
        had = con.execute("select max(fetched) from snow_obs where valid=?", (valid.isoformat(),)).fetchone()[0]
        if had and datetime.fromisoformat(had) > now - timedelta(hours=OBS_REFETCH_H):
            return f"observed snow: {valid:%m-%d %HZ} analysis fresh"
        got = _obs_get(OBS_URL.format(v=valid))
        if got is None:
            continue
        tif, modified = got
        grid = _obs_grid(tif)
        rows = [(rid, valid.isoformat(), v, now.isoformat()) for rid, r in reg.resorts.items()
                if r.get("lat") is not None and r.get("lon") is not None
                and (v := obs_at(grid, float(r["lat"]), float(r["lon"]))) is not None]
        con.executemany("insert or replace into snow_obs values (?,?,?,?)", rows)
        con.execute("insert or replace into snow_obs_file values (?,?,?)", (valid.isoformat(), modified, now.isoformat()))
        con.commit()
        return (f"observed snow: {valid:%m-%d %HZ} analysis stored for {len(rows)} resorts, "
                f"{sum(r[2] >= OBS_SNOW_IN for r in rows)} with {OBS_SNOW_IN:g} in. or more in 24 h")
    return "observed snow: no analysis out yet for the last 24 h"


def observed(con, resort_id: str, at: datetime) -> tuple[float, datetime, str] | None:
    """(inches, end of its 24 h, when fetched) of the latest analysis that ended before `at`, at most OBS_MAX_AGE_H hours
    earlier; None without one."""
    ensure(con)
    at = at.astimezone(timezone.utc)
    r = con.execute("select inches, valid, fetched from snow_obs where resort=? and valid<=? and valid>=? order by valid desc limit 1",
                    (resort_id, at.isoformat(), (at - timedelta(hours=OBS_MAX_AGE_H)).isoformat())).fetchone()
    return (r[0], datetime.fromisoformat(r[1]), r[2]) if r else None


def obs_issued(con, valid: datetime, fetched: str | None) -> tuple[datetime | None, bool]:
    """(when NOAA made the stored version of this period's file, whether that is OBS_SETTLED_H or more after the period
    ended). Without a Last-Modified (files stored before 12-30) our fetch time stands in: never earlier than NOAA's."""
    ensure(con)
    r = con.execute("select modified from snow_obs_file where valid=?", (valid.isoformat(),)).fetchone()
    t = r[0] if r and r[0] else fetched
    if not t:
        return None, False
    t = datetime.fromisoformat(t).astimezone(timezone.utc)
    return t, t - valid >= timedelta(hours=OBS_SETTLED_H)


def observed_block(con, resort_id: str, now: datetime | None = None) -> dict | None:
    """The feed's observed-snow block (12-19), or None without a recent analysis."""
    o = observed(con, resort_id, now or datetime.now(timezone.utc))
    if not o:
        return None
    issued, settled = obs_issued(con, o[1], o[2])
    return {"snow_24h_in": round(o[0], 1), "period_end": o[1].isoformat(timespec="seconds"),
            "fetched_at": datetime.fromisoformat(o[2]).isoformat(timespec="seconds"),
            "issued_at": issued.isoformat(timespec="seconds") if issued else None, "settled": settled,
            "source": "NOAA National Gridded Snowfall Analysis", "source_url": "https://www.nohrsc.noaa.gov/snowfall/",
            "basis": "estimate from observers' reports and radar for a cell 2 to 3 miles across at the resort's map point, for the 24 "
                     "hours up to period_end; not the resort's own report, and the summit can get more"}


FEED_MAX_AGE_H = 12
DAYS_BASIS = ("forecast, not measured: temperature, wind chill, wind and precipitation from 9 am to 4 pm local time; snow_in from midnight to "
              "midnight, first 3 days only (today includes hours already past); all for a 2.5 km cell at elev_ft, and higher up is usually "
              "colder and windier")


def forecast(con, resort_id: str, resort: dict, now: datetime | None = None) -> dict | None:
    """The feed's forecast block (owner 11-29: show expected snow on the resort pages). Inches, from
    the NWS forecast for the resort's map point (a 2.5 km cell; base and summit can differ).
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
    ski = ski_days(con, resort_id, resort["tz"], now) if resort.get("tz") else None
    return {"snow_next24_in": inch(sum(r[1] or 0 for r in nxt24)),
            "snow_next72_in": inch(sum(r[1] or 0 for r in rows)),
            "precip_chance_next24_pct": int(max((r[2] or 0 for r in nxt24), default=0)),
            "fetched_at": datetime.fromisoformat(row[0]).isoformat(timespec="seconds"),
            "source": "US National Weather Service forecast",
            "source_url": f"https://forecast.weather.gov/MapClick.php?lat={lat:.4f}&lon={lon:.4f}",
            "basis": "forecast for the resort's map point; snow at the base and summit can differ; the last hours of the 72 can be "
                     "worked out from the forecast precipitation and temperature",
            **({**ski, "days_basis": DAYS_BASIS} if ski else {})}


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


# 12-24, student only: a cold front's falling temperatures left "snowing" in fog unheld, because too_warm wants all three
# hours above 5 C (Appalachian 16:18Z: 9.4, 7.2, 5.0 C, 16% chance, "snowing now" on the page). Student v5 sure "snowing"
# 12-04..12-24 with the temperature at the frame's minute (between its hour and the next) above 5 C, no snow forecast in
# the hour before, of and after, and too_warm false: 10 reads, eyeballed with the read known (lab/warm_edge.py): fog, rain or gun plume 8,
# could not be told 2 (Cannon summit 12-14, Stratton 12-23 in whiteout), snow 0. Forecast snow in those hours keeps the
# read (Heavenly 12-21 at 5.6 C with 6.8 mm forecast).
def warm_at_frame(con, resort_id: str, at: datetime) -> bool:
    """True when the forecast temperature interpolated to `at` is above TOO_WARM_C and the hour before, of and after
    `at` are all known with no snow forecast."""
    ensure(con)
    at = at.astimezone(timezone.utc)
    h0 = at.replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select hour, snow_mm, temp_c from weather_hours where resort=? and hour>=? and hour<=? order by hour",
                       (resort_id, (h0 - timedelta(hours=1)).isoformat(), (h0 + timedelta(hours=1)).isoformat())).fetchall()
    if len(rows) != 3 or any(r[1] is None or r[2] is None or r[1] > 0 for r in rows):
        return False
    t = rows[1][2] + (rows[2][2] - rows[1][2]) * (at - h0).total_seconds() / 3600
    return t > TOO_WARM_C


# 12-23, blind eyeball audit of student v5 "snowing" (sure) where NWS forecast rain only (precipitation 0.2 mm or more, no
# snow, chance 50%+) at 0-5 C in the hour before, of and after the frame (lab/rain_hours.py, 12-08/09/18/19, Timberline,
# Tamarack, White Pass, Snoqualmie, Stevens, Bogus): drops on the lens or rain 26, nothing falling 1, snow 1, could not
# be told (fog, whiteout) 22. Its "not snowing" there: 27 of 33 clear calls plainly dry, 6 wet (still "not snowing").
# The student has no feel for rain (it said "rain or mix" 14 times in about 30,000 reads since 12-05); the forecast can tell. Student only:
# Haiku's few reads in such hours (11-29..12-03) agreed with Sonnet.
LIQUID_QPF_MM, LIQUID_POP = 0.2, 50.0


def too_liquid(con, resort_id: str, at: datetime) -> bool:
    """True when the stored forecast has rain and no snow above 0 C in the hour before, of and after `at` (all known):
    precipitation LIQUID_QPF_MM+, snow 0, chance LIQUID_POP+."""
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select snow_mm, qpf_mm, pop, temp_c from weather_hours where resort=? and hour>=? and hour<=?",
                       (resort_id, (h0 - timedelta(hours=1)).isoformat(), (h0 + timedelta(hours=1)).isoformat())).fetchall()
    return len(rows) == 3 and all(None not in r and r[0] == 0 and r[1] >= LIQUID_QPF_MM and r[2] >= LIQUID_POP
                                  and r[3] > 0 for r in rows)


# 12-16, blind eyeball audit, NWS chance of precipitation at most DRY_POP in all five hours around the frame: student
# "snowing" 3 of 56 clearly right (45 plainly fog, low cloud or a clear view; 8 could not be told), incl. 24 from days
# not looked at before (1 right); Haiku 2 of 16 right, 10 wrong. At 11-30% a quarter or more is real, so the line is 10.
DRY_POP = 10.0
DRY_SPAN_H = 2


def too_dry(con, resort_id: str, at: datetime) -> bool:
    """True when the stored chance of precipitation is at most DRY_POP in every hour from DRY_SPAN_H before to
    DRY_SPAN_H after the hour of `at` (all known)."""
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select pop from weather_hours where resort=? and hour>=? and hour<=?",
                       (resort_id, (h0 - timedelta(hours=DRY_SPAN_H)).isoformat(),
                        (h0 + timedelta(hours=DRY_SPAN_H)).isoformat())).fetchall()
    return len(rows) == 2 * DRY_SPAN_H + 1 and all(r[0] is not None and r[0] <= DRY_POP for r in rows)


# 12-16, blind eyeball of frames where student v5 leans "snowing" but is not sure (P 0.5-0.9), by the NWS chance of
# precipitation in that hour, clear calls snow / none: above 60% 13 / 17, 31-60% 4 / 28, at most 30% 0 / 24. Above this
# line the lean is kept as a doubt, so other cams' "none" can't make the resort say "not snowing".
WET_POP = 60.0


def snow_lean(con, resort_id: str, ts: str, pred: dict | None, sure: bool) -> dict | None:
    """The unsure "snowing" to store beside a student read (conf 0, so never published or scored; `lean` keeps the
    probability), or None when it is sure, not a lean to snow, too warm, or the forecast makes it unlikely or is unknown."""
    if sure or not pred or pred.get("value") != "snow" or (pred.get("conf") or 0) < 0.5:
        return None
    at = datetime.fromisoformat(ts)
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat()
    r = con.execute("select pop from weather_hours where resort=? and hour=?", (resort_id, h0)).fetchone()
    if not r or r[0] is None or r[0] <= WET_POP or too_warm(con, resort_id, at):
        return None
    return {"value": "snow", "conf": 0.0, "lean": pred["conf"]}


# 12-17, "new snow" (about the last 24 h) against the snow NWS had forecast for those hours. Two looks: 261 API-off
# frames labelled blind by eye (clear calls), and Sonnet's checks of 11-28..12-03 (student / Haiku reads). right / wrong:
#   "new snow" under conf 0.90, none forecast in 24 h:    eye 10 / 16   Sonnet 4 / 11, 6 / 10
#   "new snow" under conf 0.90, some forecast:            eye 19 / 7    Sonnet 52 / 2, 43 / 0
#   "new snow" at 0.90+, none forecast in 72 h and above 5 C in the last 24 h: eye 0 / 3
#   "new snow" at 0.90+, none forecast in 72 h, chance of precipitation at most 35% in the last 24 h (12-19, 29 frames 12-04..12-18
#     beside the same cam a day earlier):                 eye 1 / 17 (frost, grey night images, gun-made snow); above 35% it was 3 / 2
#     The resorts' own reports: 0 in. new on every one of 22 days with no snow forecast in 72 h.
#   "no new snow" with 60 mm or more forecast in 24 h:    eye 11 / 7    Sonnet 4 / 10 (student); at 40-60 mm 16 / 0
# 12-19, "no new snow" against the snow that fell (observed() above). Where the analysis has 1 in. or more the resort's own morning
# report had new snow on 19 of 22 (5 resorts whose reports move, 11-30..12-18); where it has none, the report had none on 57 of 60. On such days "no new snow" still was the page's
# line for hours (Alta 12-13, 8 in.: 6 passes), and the eye agreed from the same frames: groomed runs and wind hide it, so a still can't
# show that none fell.
# 12-19 21Z, the student's "no new snow" where the analysis has some snow but under 1 in. (lab/no_new_snow_conf.py, student v3 out of
# sample, 11-28..12-04; Sonnet said "new" on, of the frames where it could tell):
#   under 0.95 sure: 59 of 133 under 0.25 in., 32 of 57 under 0.5, 20 of 66 under 1; no snow there: 118 of 838
#   0.95 sure or more: 4 of 128, 11 of 35, 2 of 58; no snow there: 10 of 1,460
# Haiku's "no new snow" on the same days: 17 of 211, so its reads keep the 1 in. line only.
# 12-20, the student's "no new snow" under 0.80 sure, whatever the analysis says. No snow there: Sonnet said "new" on 74 of 256 (v3, out
# of sample; 26% and 35% in the halves of 11-28..12-04), at 0.80 to 0.95 on 44 of 582, above on 10 of 1,460. Live v5, 12-08..12-18, one frame per cam,
# labelled blind beside surer ones: new snow on 5 of 18 clear calls under 0.80, 2 of 20 at 0.95 or more (both light dustings).
# 12-20 09Z, "new snow" at any confidence where the analysis has none and none was forecast in the last 24 h (lab/old_snow.py): snow of two
# days ago still sits on the trees (Killington 12-18: 9 in. reported the day before, 0 that day, "new" all day). Resorts' own reports 11-30..12-19:
# 0 in. on 42 of 44 such days, and on all 5 where our cams said "new". Beside the same cam a day earlier, blind: 1 of 11 clear calls had new snow (4 of 6
# where the analysis had 1 in. or more).
# One cam's "new snow" outranks every other cam in fusion, so one wrong read is the whole page's line.
NEW_SNOW = ("dusting", "light", "heavy")
NEW_SNOW_SURE = 0.90
NEW_SNOW_POP = 35.0
DRY_SNOW_MM = 1.0
BIG_SNOW_MM = 60.0
OBS_SNOW_IN = 1.0
OBS_TRACE_IN = 0.05
NO_NEW_SNOW_SURE = 0.95
NO_NEW_SNOW_MIN = 0.80


def snow_past(con, resort_id: str, at: datetime, hours: int) -> tuple[float, float | None] | None:
    """(mm of snow, highest temperature in C) forecast over the `hours` hours up to the hour of `at`; None when more
    than a tenth of those hours are unknown."""
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select snow_mm, temp_c from weather_hours where resort=? and hour>? and hour<=? and snow_mm is not null",
                       (resort_id, (h0 - timedelta(hours=hours)).isoformat(), h0.isoformat())).fetchall()
    if len(rows) < 0.9 * hours:
        return None
    return sum(r[0] for r in rows), max((r[1] for r in rows if r[1] is not None), default=None)


def snow_since(con, resort_id: str, start: datetime, end: datetime) -> float:
    """mm of snow forecast for the hours from `start` to `end` (0 when none are stored)."""
    ensure(con)
    return con.execute("select coalesce(sum(snow_mm), 0) from weather_hours where resort=? and hour>=? and hour<=?",
                       (resort_id, start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat())).fetchone()[0]


def pop_past(con, resort_id: str, at: datetime, hours: int) -> float | None:
    """Highest chance of precipitation over the `hours` hours up to the hour of `at`; None when over a tenth are unknown."""
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    n, top = con.execute("select count(pop), max(pop) from weather_hours where resort=? and hour>? and hour<=?",
                         (resort_id, (h0 - timedelta(hours=hours)).isoformat(), h0.isoformat())).fetchone()
    return top if n >= 0.9 * hours else None


# 12-24, Appalachian (NC) published "light new snow" at 0.94 at 19:18Z after a day of 7-13 C rain (NWS 83 mm in 24 h, NOAA
# 0 in.): the forecast turned to snow at 18Z at 4 C, 1.7 mm by the frame, so "no snow forecast in the last 24 h" no longer
# held it. By eye (operator, read known): fog and a gun plume over made snow, brown grass and bare trees, no new snow; the
# 20:18Z main cam the same. Rain at 5 C+ melts or soaks any earlier new snow off trees and grass, so new snow must have
# fallen since the last warm hour. Replay 12-04..12-24, student v5 (6,080 published new-snow reads; 11 had under 3 mm since a
# warm rain hour), eyeballed with the read known (snowcam-lab labels/rain-washed-eye-2026-12-24.json): no new snow 6, new snow
# 3 (Snoqualmie x2 with snow forecast in its warm hours, Winterplace at -2 C), can't tell 2 (both at -1 C). The extra
# conditions below keep those 5 and hold the 6: fitted on the same 11 frames, so watch the next rain day.
WASHED_SNOW_MM = 3.0


WASHED_RAIN_MM = 5.0


def snow_since_warm(con, resort_id: str, at: datetime, hours: int = 24) -> float | None:
    """mm of snow forecast after the last hour above TOO_WARM_C in the `hours` hours up to the hour of `at`, when those
    hours also had WASHED_RAIN_MM or more of rain (precipitation above 0 C with no snow), the warm hours no snow at all and the
    frame's hour is above 0 C; None otherwise or when unknown. A sunny thaw after a snowy night is not a rain day, snow in a
    warm hour means a mix (snowing higher up: Snoqualmie 12-10), and at 0 C or below the snow can be new (Winterplace 12-15)."""
    ensure(con)
    h0 = at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows = con.execute("select hour, snow_mm, temp_c, qpf_mm from weather_hours where resort=? and hour>? and hour<=? order by hour",
                       (resort_id, (h0 - timedelta(hours=hours)).isoformat(), h0.isoformat())).fetchall()
    if len(rows) < 0.9 * hours or any(r[2] is None for r in rows):
        return None
    warm = [i for i, r in enumerate(rows) if r[2] > TOO_WARM_C]
    rain = sum(r[3] or 0 for r in rows if r[2] > 0 and not r[1])
    if not warm or rain < WASHED_RAIN_MM or rows[-1][2] <= 0 or any(rows[i][1] for i in warm):
        return None
    return sum(r[1] or 0 for r in rows[warm[-1] + 1:])


def new_snow_doubt(con, resort_id: str, at: datetime, value, conf, student: bool = False) -> str | None:
    """Why the forecast or the snow that fell makes this "new snow" / "no new snow" read (the student's, or a first reader's)
    too doubtful to publish, or None."""
    if value != "none" and value not in NEW_SNOW:
        return None
    if value == "none" and student and (conf or 0) < NO_NEW_SNOW_MIN:
        return f"conf under {NO_NEW_SNOW_MIN:g}"
    if value == "none" and (fell := observed(con, resort_id, at)):
        if fell[0] >= OBS_SNOW_IN:
            return f"{OBS_SNOW_IN:g} in. or more of new snow in NOAA's 24 h analysis"
        if student and fell[0] >= OBS_TRACE_IN and (conf or 0) < NO_NEW_SNOW_SURE:
            return f"conf under {NO_NEW_SNOW_SURE:g} with {OBS_TRACE_IN:g} in. or more of new snow in NOAA's 24 h analysis"
    day = snow_past(con, resort_id, at, 24)
    if day is None:
        return None
    if value == "none":
        return f"{BIG_SNOW_MM:g} mm or more of snow forecast in the last 24 h" if day[0] >= BIG_SNOW_MM else None
    if student and (w := snow_since_warm(con, resort_id, at)) is not None and w < WASHED_SNOW_MM:
        return f"under {WASHED_SNOW_MM:g} mm of snow forecast since it was last above {TOO_WARM_C:g} C (rain day)"
    if day[0] >= DRY_SNOW_MM:
        return None
    if (conf or 0) < NEW_SNOW_SURE:
        return f"conf under {NEW_SNOW_SURE:g} with no snow forecast in the last 24 h"
    if (fell := observed(con, resort_id, at)) and fell[0] < OBS_TRACE_IN:
        return f"under {OBS_TRACE_IN:g} in. in NOAA's 24 h analysis and no snow forecast in the last 24 h"
    three = snow_past(con, resort_id, at, 72)
    if three and three[0] < DRY_SNOW_MM:
        if day[1] is not None and day[1] > TOO_WARM_C:
            return f"no snow forecast in 72 h and above {TOO_WARM_C:g} C in the last 24 h"
        if (pop := pop_past(con, resort_id, at, 24)) is not None and pop <= NEW_SNOW_POP:
            return f"no snow forecast in 72 h and a chance of precipitation of at most {NEW_SNOW_POP:g}% in the last 24 h"
    return None


# 12-29 (data request DR5): the student has one "new snow" class, no amount, and API-off mode stored it as "light" (1-3 in.) whatever
# fell: after the 12-28 storm Hunter, Windham, Killington, Mount Snow, Jay Peak, Sugarbush, Bristol and Wildcat said "light" all morning
# while NOAA's 24 h analysis to 12Z had 5 to 16 in. Since 12-19, 1,648 of 4,386 student "light" reads (173 resort-days) had 3 in. or
# more there. So the student's "new snow" takes its size from that analysis when it has 3 in. or more ("heavy", the readers' > 3 in.);
# otherwise it stays "light". A reader that reads the amount itself (Haiku) is never resized.
HEAVY_OBS_IN = 3.0


def size_new_snow(con, resort_id: str, at: datetime, fields: dict) -> str | None:
    """API-off mode: turn the student's "light" (its only new-snow value) into "heavy" when NOAA's latest 24 h analysis has
    HEAVY_OBS_IN or more at the resort; returns the reason, or None when unchanged. Held reads are left as they are."""
    f = fields.get("fresh_snow")
    if not f or f.get("value") != "light" or f.get("held"):
        return None
    o = observed(con, resort_id, at)
    if not o or o[0] < HEAVY_OBS_IN:
        return None
    settled = obs_issued(con, o[1], o[2])[1]
    if not settled and o[0] < HEAVY_EARLY_IN:  # DR6: an early first issue of 3 to 6 in. settles under 3 one time in seven
        return None
    f["value"] = "heavy"
    return f"{o[0]:.1f} in. in NOAA's 24 h analysis to {o[1]:%m-%d %H}Z" + ("" if settled else " (early issue)")


def unlikely(con, resort_id: str, at: datetime, values: dict, confs: dict | None = None, student: bool = False) -> dict[str, str]:
    """Which of `values` (field -> value) the forecast rules out, with the reason: "guns on" / "snowing" when too
    warm, "snowing" when too dry or (student, 12-23) when rain and no snow is forecast above 0 C or (student, 12-24) above
    5 C at the frame's time with no snow forecast, "new snow" / "no new snow" against the snow forecast (new_snow_doubt)."""
    hit = [k for k, v in WARM_FALSE.items() if values.get(k) == v]
    out = {}
    if hit and too_warm(con, resort_id, at):
        out = {k: f"forecast above {TOO_WARM_C:g} C" for k in hit}
    if "precip_now" in hit and "precip_now" not in out and too_dry(con, resort_id, at):
        out["precip_now"] = f"chance of precipitation at most {DRY_POP:g}%"
    if student and "precip_now" in hit and "precip_now" not in out and too_liquid(con, resort_id, at):
        out["precip_now"] = "forecast rain, no snow, above 0 C"
    if student and "precip_now" in hit and "precip_now" not in out and warm_at_frame(con, resort_id, at):
        out["precip_now"] = f"forecast above {TOO_WARM_C:g} C at the frame's time, no snow forecast"
    if why := new_snow_doubt(con, resort_id, at, values.get("fresh_snow"), (confs or {}).get("fresh_snow"), student):
        out["fresh_snow"] = why
    return out


def hold_unlikely(con, resort_id: str, ts: str, fields: dict, student: bool = False) -> tuple[dict, dict[str, str]]:
    """A read's fields with the values the forecast rules out held as unsure (conf 0, `held` keeps the old one), and
    why. Held, never flipped: a held value is neither published nor scored, like a stale-clock read."""
    sure = {k: fields[k] for k in (*WARM_FALSE, "fresh_snow") if isinstance(fields.get(k), dict)
            and (fields[k].get("conf") or 0) > 0}  # an unsure read has nothing to hold
    why = unlikely(con, resort_id, datetime.fromisoformat(ts), {k: v.get("value") for k, v in sure.items()},
                   {k: v.get("conf") for k, v in sure.items()}, student)
    return {k: ({**v, "conf": 0.0, "held": v.get("conf")} if k in why else v) for k, v in fields.items()}, why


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
