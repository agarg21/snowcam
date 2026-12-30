from datetime import datetime, timedelta, timezone

from snowcam import store, weather


class Reg:
    resorts = {"alta": {"name": "Alta", "lat": 40.59, "lon": -111.64}}


def _page(start, qpf_in, pop, temp_f, units="inches"):
    """One resort's forecast page in XML, hourly from `start`, times in the resort's own zone as NWS writes them."""
    local = start.astimezone(timezone(timedelta(hours=-7)))
    vals = lambda xs: "".join("<value xsi:nil='true'/>" if x is None else f"<value>{x}</value>" for x in xs)
    times = "".join(f"<start-valid-time>{(local + timedelta(hours=k)).isoformat()}</start-valid-time>" for k in range(len(qpf_in)))
    return (f"<dwml xmlns:xsi='http://www.w3.org/2001/XMLSchema-instance'><data><time-layout>{times}</time-layout><parameters>"
            f"<temperature type='dew point'>{vals([0] * len(qpf_in))}</temperature><temperature type='hourly'>{vals(temp_f)}</temperature>"
            f"<probability-of-precipitation>{vals(pop)}</probability-of-precipitation>"
            f"<hourly-qpf units='{units}'>{vals(qpf_in)}</hourly-qpf></parameters></data></dwml>").encode()


def _ndfd(blocks, points=1):
    """NDFD snowfall: blocks of (start, hours, inches); the same for every point."""
    tag = lambda k, t: f"<{k}-valid-time>{t.isoformat()}</{k}-valid-time>"
    lay = "".join(tag("start", s) + tag("end", s + timedelta(hours=n)) for s, n, _ in blocks)
    vals = "".join(f"<value>{v}</value>" for *_, v in blocks)
    return (f"<dwml><data><time-layout><layout-key>k1</layout-key>{lay}</time-layout>" + "".join(
        f"<parameters applicable-location='point{i + 1}'><precipitation type='snow' units='inches' time-layout='k1'>{vals}</precipitation>"
        "</parameters>" for i in range(points)) + "</data></dwml>").encode()


def _serve(monkeypatch, page, ndfd):
    calls = []

    def get(url, params):
        calls.append(url)
        out = ndfd if url == weather.ND_URL else page
        if isinstance(out, Exception):
            raise out
        return out
    monkeypatch.setattr(weather, "_get", get)
    monkeypatch.setattr(weather, "_robots_block", lambda: None)
    return calls


def test_refresh_summary_and_snowy(tmp_path, monkeypatch):
    import sqlite3
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    h = lambda k: now + timedelta(hours=k)
    calls = _serve(monkeypatch, _page(h(-6), [0.01] * 80, [40] * 80, [14] * 80), _ndfd([(h(-6), 6, 1.2), (h(0), 72, 0)]))
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(Reg(), con, now)
    s = weather.summary(con, "alta", now)
    assert s["snow_past24_cm"] == 3.0 and s["snow_next24_cm"] == 0.0 and s["precip_next24_mm"] == 6.1 and s["pop_next24_max"] == 40
    assert con.execute("select temp_c from weather_hours limit 1").fetchone()[0] == -10
    assert weather.snowy(con, "alta", now) is True
    assert weather.snowy(con, "nowhere", now) is None
    assert calls == [weather.ND_URL, weather.PAGE_URL]
    weather.refresh(Reg(), con, now + timedelta(hours=1))  # fresh: no refetch within 3 h
    assert len(calls) == 2
    weather.refresh(Reg(), con, now + timedelta(hours=4))
    assert len(calls) == 4
    assert weather.snowy(con, "alta", now + timedelta(hours=30)) is False


def test_a_moved_map_point_is_fetched_at_once(tmp_path, monkeypatch):
    import copy
    import sqlite3
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    calls = _serve(monkeypatch, _page(now, [0] * 80, [0] * 80, [14] * 80), _ndfd([(now, 72, 0)]))
    con, reg = sqlite3.connect(tmp_path / "s.db"), Reg()
    reg.resorts = copy.deepcopy(reg.resorts)
    weather.refresh(reg, con, now)
    n = len(calls)
    weather.refresh(reg, con, now + timedelta(hours=1))
    assert len(calls) == n
    reg.resorts["alta"]["lat"] += 0.01
    weather.refresh(reg, con, now + timedelta(hours=1))
    assert len(calls) == n + 2
    weather.refresh(reg, con, now + timedelta(hours=2))
    assert len(calls) == n + 2


def test_forecast_block_in_inches_and_never_stale(tmp_path, monkeypatch):
    import sqlite3
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    h = lambda k: now + timedelta(hours=k)
    # 10 in. in the first 24 h, 4 in the next 36; the last 12 h have no NDFD block: 0.05 in. of precipitation an hour at 14 F
    _serve(monkeypatch, _page(now, [0.05] * 90, [90] * 90, [14] * 90), _ndfd([(h(0), 24, 10), (h(24), 36, 4)]))
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(Reg(), con, now)
    fc = weather.forecast(con, "alta", Reg.resorts["alta"], now)
    assert fc["snow_next24_in"] == 10.0 and fc["snow_next72_in"] == round(14 + 12 * 0.05 * weather.SNOW_RATIO[-10], 1)
    assert fc["precip_chance_next24_pct"] == 90
    assert "MapClick.php?lat=40.5900&lon=-111.6400" in fc["source_url"]
    assert weather.forecast(con, "alta", Reg.resorts["alta"], now + timedelta(hours=13)) is None  # stale


def test_a_failed_refresh_keeps_the_last_forecast_and_is_tried_again(tmp_path, monkeypatch):
    import sqlite3
    from snowcam import health
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    page, nd = _page(now, [0.0] * 90, [0] * 90, [14] * 90), _ndfd([(now, 72, 1)])
    con = sqlite3.connect(tmp_path / "s.db")
    assert health.forecast_findings(Reg(), con, now) == []  # no weather table yet
    _serve(monkeypatch, page, nd)
    weather.refresh(Reg(), con, now)
    for bad_page, bad_nd in ((ValueError("x"), nd), (page, ValueError("x")), (page, _ndfd([], points=0)),
                             (_page(now, [0.0] * 90, [0] * 90, [14] * 90, units="mm"), nd), (b"<dwml/>", nd), (b"<html>busy", nd)):
        calls = _serve(monkeypatch, bad_page, bad_nd)
        weather.refresh(Reg(), con, now + timedelta(hours=4))
        assert calls  # each time due again
        assert weather.forecast(con, "alta", Reg.resorts["alta"], now + timedelta(hours=4))["snow_next72_in"] == 0.9
    assert health.forecast_findings(Reg(), con, now + timedelta(hours=8)) == []
    f = health.forecast_findings(Reg(), con, now + timedelta(hours=10))
    assert len(f) == 1 and "1 of 1 resorts (alta)" in f[0].line and "Last error" in f[0].line


def test_robots_are_asked_before_any_forecast(tmp_path, monkeypatch, capsys):
    import sqlite3
    from snowcam import ytscan
    asked = []
    monkeypatch.setattr(ytscan, "robots_ok", lambda url, ua: (asked.append(url), (url != weather.ND_URL, "robots.txt"))[1])
    monkeypatch.setattr(weather, "_get", lambda *a: (_ for _ in ()).throw(AssertionError("fetched")))
    weather.refresh(Reg(), sqlite3.connect(tmp_path / "s.db"), datetime(2026, 12, 21, tzinfo=timezone.utc))
    assert asked == [weather.PAGE_URL, weather.ND_URL] and "digital.weather.gov closed to us" in capsys.readouterr().out


def test_page_series_must_line_up():
    import pytest
    now = datetime(2026, 12, 21, 9, tzinfo=timezone.utc)
    good = _page(now, [0.1, None], [50, 60], [32, 50])
    h = weather._page_hours(good)
    assert h[now.isoformat()] == (0.1 * 25.4, 50.0, 0.0) and h[(now + timedelta(hours=1)).isoformat()] == (None, 60.0, 10.0)
    with pytest.raises(ValueError):
        weather._page_hours(good.replace(b"<value>60</value>", b""))


def test_storm_pick_random_plus_hard(tmp_path, monkeypatch):
    import json, random
    from snowcam import store, student, verify
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    con = store.connect()
    con.executescript(student.SCHEMA)
    verify.ensure(con)
    weather.ensure(con)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for k in range(-3, 3):  # alta: 3 cm/h of snow around now; brighton: dry
        h = (now + timedelta(hours=k)).isoformat()
        con.execute("insert into weather_hours values ('alta',?,30,3,90,-5,?)", (h, now.isoformat()))
        con.execute("insert into weather_hours values ('brighton',?,0,0,0,-5,?)", (h, now.isoformat()))

    class Cam:
        def __init__(self, cid, rid):
            self.id, self.resort_id = cid, rid

    class R:
        cams = {"alta-a": Cam("alta-a", "alta"), "brighton-a": Cam("brighton-a", "brighton")}
        def cam(self, cid):
            return self.cams[cid]

    first = {"snow_cover": {"value": "full", "conf": 0.8}, "fresh_snow": {"value": "none", "conf": 0.8}}
    ids = []
    for cam in ("alta-a", "alta-a", "alta-a", "brighton-a"):
        fid = store.insert_frame(con, cam, now, tmp_path / "x.jpg", "0", (10, 10), "pass", {})
        ids.append(store.insert_reading(con, fid, cam, (now - timedelta(minutes=30)).isoformat(),
                                        "claude-haiku-5-5", "v0.6", first, "", {}))
    agree = {"snow_cover": {"value": "good"}, "fresh_snow": {"value": "none"}}
    for rid in ids[:2]:
        con.execute("insert into student_preds(reading_id, cam, ts, version, fields, sure) values (?,?,?,?,?,?)",
                    (rid, "alta-a", now.isoformat(), "v3", json.dumps(agree), json.dumps({"snow_cover": True, "fresh_snow": True})))
    hard = {"snow_cover": {"value": "good"}, "fresh_snow": {"value": "some"}}  # disagrees on fresh snow
    con.execute("insert into student_preds(reading_id, cam, ts, version, fields, sure) values (?,?,?,?,?,?)",
                (ids[2], "alta-a", now.isoformat(), "v3", json.dumps(hard), json.dumps({"snow_cover": True, "fresh_snow": False})))
    con.commit()
    picks = verify.storm_pick(con, R(), (now - timedelta(minutes=45)).isoformat(), set(), random.Random(1))
    phases = sorted((p[2], p[0]["id"]) for p in picks)
    assert [p for p, _ in phases] == ["storm", "storm-hard"]
    assert dict((p, i) for p, i in phases)["storm-hard"] == ids[2]
    assert all(p[1].resort_id == "alta" for p in picks)


def test_snow_near_needs_known_hours(tmp_path):
    # 12-04 S0d: snowy resorts read by the student alone only when no snow is forecast 2 h before to 3 h after.
    import sqlite3
    con = sqlite3.connect(tmp_path / "s.db")
    weather.ensure(con)
    now = datetime(2026, 12, 4, 15, 20, tzinfo=timezone.utc)
    h0 = now.replace(minute=0)
    for k in range(-24, 24):
        snow = 5.0 if k == -10 else 0.0  # snowed 10 h ago: snowy, but dry near now
        con.execute("insert into weather_hours values ('alta',?,?,0,0,-5,?)", ((h0 + timedelta(hours=k)).isoformat(), snow, now.isoformat()))
    assert weather.snowy(con, "alta", now) is True
    assert weather.snow_near(con, "alta", now) is False
    assert weather.snow_near(con, "alta", now - timedelta(hours=9)) is True   # within 2 h after the snow hour
    assert weather.snow_near(con, "alta", now + timedelta(hours=22)) is None  # forecast runs out: unknown
    assert weather.snow_near(con, "nowhere", now) is None


def _temps(con, at, temps):
    weather.ensure(con)
    h0 = at.replace(minute=0, second=0, microsecond=0)
    for k, t in zip((-1, 0, 1), temps):
        con.execute("insert or replace into weather_hours values ('alta',?,0,0,0,?,'')", ((h0 + timedelta(hours=k)).isoformat(), t))


def test_hold_unlikely_warm_holds_only_guns_on_and_snowing():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 14, 17, 18, tzinfo=timezone.utc)
    f = {"snowmaking": {"value": "on", "conf": 0.87}, "precip_now": {"value": "snow", "conf": 0.9},
         "snow_cover": {"value": "thin", "conf": 0.9}}
    assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})  # no forecast: nothing is held
    _temps(con, at, (9, 11, 11))
    got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f)
    assert got["snowmaking"] == {"value": "on", "conf": 0.0, "held": 0.87} and got["precip_now"]["conf"] == 0.0
    assert got["snow_cover"] == f["snow_cover"] and f["snowmaking"]["conf"] == 0.87
    off = {"snowmaking": {"value": "off", "conf": 0.9}, "precip_now": {"value": "rain_or_mix", "conf": 0.9}}
    assert weather.hold_unlikely(con, "alta", at.isoformat(), off) == (off, {})
    for temps in ((4, 6, 8), (6, 5, 6), (6, 6, None)):  # an hour at 5 C or under, or unknown: the read stands
        _temps(con, at, temps)
        assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})


def test_held_read_is_not_published_or_scored():
    from snowcam import fusion, verify
    held = {"snowmaking": {"value": "on", "conf": 0.0, "held": 0.87}}
    assert fusion.fuse("Alta", [("trail", held)], []).fused["snowmaking"] is None
    assert "snowmaking" not in verify.compare(held, {"snowmaking": {"value": "off", "conf": 0.9}})


def test_hold_unlikely_dry_holds_only_snowing():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 14, 17, 18, tzinfo=timezone.utc)
    f = {"snowmaking": {"value": "on", "conf": 0.87}, "precip_now": {"value": "snow", "conf": 0.9}}

    def pops(vals):
        weather.ensure(con)
        con.execute("delete from weather_hours")
        for k, p in zip(range(-2, 3), vals):
            con.execute("insert into weather_hours values ('alta',?,0,0,?,-5,'')",
                        ((at.replace(minute=0) + timedelta(hours=k)).isoformat(), p))

    pops((0, 5, 10, 10, 2))
    got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f)
    assert got["precip_now"] == {"value": "snow", "conf": 0.0, "held": 0.9} and got["snowmaking"] == f["snowmaking"]
    assert list(why) == ["precip_now"]
    for vals in ((0, 0, 0, 0, 11), (0, 0, None, 0, 0), (0, 0, 0, 0)):  # some chance, or not all known: the read stands
        pops(vals)
        assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})


def test_known_slate_is_held_as_offline():
    from snowcam import store
    assert "9f1f5f6065a58458" in store.offline_hashes() and all(len(h) == 16 for h in store.offline_hashes())


def test_snow_lean_in_a_wet_hour_blanks_not_snowing():
    import sqlite3
    from snowcam import fusion, verify
    con = sqlite3.connect(":memory:")
    weather.ensure(con)
    at = datetime(2026, 12, 16, 16, 18, tzinfo=timezone.utc)

    def wx(pop, temp):
        con.execute("delete from weather_hours")
        for k in (-1, 0, 1):
            con.execute("insert into weather_hours values ('stratton',?,0,0,?,?,'')",
                        ((at.replace(minute=0) + timedelta(hours=k)).isoformat(), pop, temp))
    lean = lambda v, c, sure=False: weather.snow_lean(con, "stratton", at.isoformat(), {"value": v, "conf": c}, sure)
    assert lean("snow", 0.89) is None                       # no forecast: nothing to lean on
    wx(97, 2)
    got = lean("snow", 0.89)
    assert got == {"value": "snow", "conf": 0.0, "lean": 0.89}
    assert lean("snow", 0.95, True) is None and lean("none", 0.6) is None and lean("snow", 0.45) is None
    for pop, temp in ((60, 2), (None, 2), (97, 6)):
        wx(pop, temp)
        assert lean("snow", 0.89) is None
    no, yes = ({"precip_now": {"value": v, "conf": 0.95}} for v in ("none", "snow"))
    fuse = lambda *f: fusion.fuse("Stratton", [("trail", x) for x in f], [])
    st = fuse(no, no, {"precip_now": got})
    assert st.fused["precip_now"] is None and "not snowing" not in st.line and "precip_now" not in st.fused["conf"]
    assert fuse(no, no).fused["precip_now"] == "none"
    assert fuse(yes, {"precip_now": got}).fused["precip_now"] == "snow"
    assert "precip_now" not in verify.compare({"precip_now": got}, no)


def test_new_snow_is_held_against_the_snow_forecast():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 16, 17, 18, tzinfo=timezone.utc)

    def wx(mm_day, mm_before=0.0, temp=-3, hours=72, pop=80):
        weather.ensure(con)
        con.execute("delete from weather_hours")
        for k in range(hours):
            con.execute("insert into weather_hours values ('alta',?,?,0,?,?,'')",
                        ((at.replace(minute=0) - timedelta(hours=k)).isoformat(), (mm_day if k < 24 else mm_before) / 24, pop, temp))

    def held(value, conf):
        f = {"fresh_snow": {"value": value, "conf": conf}, "snow_cover": {"value": "good", "conf": 0.9}}
        got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f)
        assert got["snow_cover"] == f["snow_cover"]
        assert got["fresh_snow"] == ({"value": value, "conf": 0.0, "held": conf} if why else f["fresh_snow"])
        return bool(why)

    assert not held("light", 0.75) and not held("none", 0.95)      # no forecast: every read stands
    wx(0)
    assert held("light", 0.89) and held("dusting", 0.7)            # nothing forecast, not sure
    assert not held("light", 0.90) and not held("none", 0.75)
    wx(5)
    assert not held("light", 0.75)                                 # some snow forecast: the read stands
    wx(0, temp=8)
    assert held("light", 0.97)                                     # three dry days and a thaw: at any confidence
    wx(0, pop=35)
    assert held("light", 0.97) and not held("none", 0.75)          # three dry days, little chance of any: frost or gun-made snow
    wx(0, pop=36)
    assert not held("light", 0.97)                                 # rain or snow was likely: a sure read stands
    wx(0, mm_before=20, pop=5)
    assert not held("light", 0.97)                                 # snow two days ago
    wx(0, mm_before=20, temp=8)
    assert not held("light", 0.97)                                 # snow two days ago: sure reads stand
    wx(61)
    assert held("none", 0.99) and not held("light", 0.75)          # a big fall: "no new snow" is doubtful
    wx(55)
    assert not held("none", 0.99)
    wx(0, hours=20)
    assert not held("light", 0.75)                                 # too few hours known


def test_unsure_new_snow_is_not_marked_held():
    import sqlite3
    con = sqlite3.connect(":memory:")
    weather.ensure(con)
    at = datetime(2026, 12, 16, 17, 18, tzinfo=timezone.utc)
    for k in range(72):
        con.execute("insert into weather_hours values ('alta',?,0,0,0,-3,'')", ((at.replace(minute=0) - timedelta(hours=k)).isoformat(),))
    f = {"fresh_snow": {"value": "light", "conf": 0.0}}
    assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})


def _tif(cells, north=55.0):
    """A snowfall analysis file like NOAA's: LZW, 32-bit inches, -99999 = no value."""
    import io

    import numpy as np
    from PIL import Image, TiffImagePlugin
    a = np.full(weather.OBS_SHAPE, 0.0, dtype="float32")
    for (lat, lon), v in cells.items():
        a[int((55.0 - lat) // 0.04), int((lon + 126.0) // 0.04)] = v
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    for tag, vals in ((33550, (0.04, 0.04, 0.0)), (33922, (0.0, 0.0, 0.0, -126.0, north, 0.0))):
        ifd[tag] = vals
        ifd.tagtype[tag] = 12
    b = io.BytesIO()
    Image.fromarray(a).save(b, "TIFF", compression="tiff_lzw", tiffinfo=ifd)
    return b.getvalue()


def test_observed_snow_fetch_and_block(monkeypatch):
    import sqlite3
    from types import SimpleNamespace

    import pytest
    con = sqlite3.connect(":memory:")
    reg = SimpleNamespace(resorts={"alta": {"lat": 40.588, "lon": -111.638}, "taos": {"lat": 36.596, "lon": -105.454},
                                   "alyeska": {"lat": 60.97, "lon": -149.1}, "nowhere": {}})
    files = {"2026121300": _tif({(40.588, -111.638): 8.04, (36.596, -105.454): -99999})}
    asked, mods = [], {"2026121300": "2026-12-13T02:10:00+00:00"}

    def get(url):
        asked.append(url)
        f = files.get(url.split("_")[-1][:10])
        return (f, mods.get(url.split("_")[-1][:10])) if f else None

    monkeypatch.setattr(weather, "_obs_get", get)
    now = datetime(2026, 12, 13, 13, 20, tzinfo=timezone.utc)
    assert "12-13 00Z analysis stored for 1 resorts, 1 with 1 in." in weather.refresh_observed(reg, con, now)
    assert len(asked) == 2 and asked[0].endswith("202612/sfav2_CONUS_24h_2026121312.tif")  # newest first, not out yet
    b = weather.observed_block(con, "alta", now)
    assert b["snow_24h_in"] == 8.0 and b["period_end"] == "2026-12-13T00:00:00+00:00"
    # DR6: NOAA's own version time, and settled from 6 h after the period ended
    assert b["issued_at"] == "2026-12-13T02:10:00+00:00" and b["settled"] is False
    assert weather.observed_block(con, "taos", now) is None and weather.observed_block(con, "alyeska", now) is None
    # the next pass asks for the newer one only, and does not fetch the stored one again for OBS_REFETCH_H
    assert "fresh" in weather.refresh_observed(reg, con, now + timedelta(hours=1)) and len(asked) == 3
    assert weather.observed_block(con, "alta", now + timedelta(hours=2)) is None  # 15 h after its end it is old
    # after OBS_REFETCH_H (2 h, 12-29) the stored one is asked for again, for NOAA's reruns
    assert "fresh" in weather.refresh_observed(reg, con, now + timedelta(hours=1, minutes=59))
    n = len(asked)
    files["2026121300"] = _tif({(40.588, -111.638): 3.5})
    mods["2026121300"] = "2026-12-13T14:55:00+00:00"
    assert "12-13 00Z analysis stored" in weather.refresh_observed(reg, con, now + timedelta(hours=2, minutes=1))
    assert len(asked) == n + 2 and weather.observed(con, "alta", now)[0] == 3.5
    b = weather.observed_block(con, "alta", now)
    assert b["issued_at"] == "2026-12-13T14:55:00+00:00" and b["settled"] is True
    files["2026121312"] = _tif({}, north=50.0)  # not the grid we know
    with pytest.raises(ValueError):
        weather.refresh_observed(reg, con, now + timedelta(hours=2))


def test_no_new_snow_is_held_when_snow_fell():
    import sqlite3
    con = sqlite3.connect(":memory:")
    weather.ensure(con)
    at = datetime(2026, 12, 13, 18, 18, tzinfo=timezone.utc)

    def held(inches, value="none", valid="2026-12-13T12:00:00+00:00", conf=0.99, student=False):
        con.execute("delete from snow_obs")
        con.execute("insert into snow_obs values ('alta',?,?,?)", (valid, inches, valid))
        got, why = weather.hold_unlikely(con, "alta", at.isoformat(), {"fresh_snow": {"value": value, "conf": conf}}, student)
        return got["fresh_snow"]["conf"] == 0.0 and "NOAA" in why["fresh_snow"]

    assert held(8.0) and held(1.0)
    assert not held(0.9) and not held(8.0, "light")
    assert not held(8.0, valid="2026-12-13T00:00:00+00:00")  # more than 15 h old
    assert not held(8.0, valid="2026-12-14T00:00:00+00:00")  # ended after the read
    # a little snow (12-19): only the student's, and only when it is under 0.95 sure
    assert held(0.05, conf=0.94, student=True) and held(0.9, conf=0.94, student=True)
    assert not held(0.04, conf=0.94, student=True) and not held(0.9, conf=0.95, student=True)
    assert not held(0.9, conf=0.7) and not held(0.9, "light", conf=0.94, student=True)


def test_students_weak_no_new_snow_is_held_anywhere():
    import sqlite3
    con = sqlite3.connect(":memory:")
    weather.ensure(con)  # no forecast and no analysis at all

    def why(conf, student=True, value="none"):
        return weather.hold_unlikely(con, "alta", "2026-12-18T18:18:00+00:00", {"fresh_snow": {"value": value, "conf": conf}}, student)[1]

    assert why(0.79) == {"fresh_snow": "conf under 0.8"}
    assert not why(0.80) and not why(0.79, student=False) and not why(0.79, value="light")


def test_new_snow_is_held_when_noaa_and_the_forecast_had_none():
    import sqlite3
    con = sqlite3.connect(":memory:")
    weather.ensure(con)
    at = datetime(2026, 12, 18, 18, 18, tzinfo=timezone.utc)

    def why(inches, last24=0.0, value="light", before=5.0):
        con.execute("delete from snow_obs"); con.execute("delete from weather_hours")
        for k in range(80):  # snow 24 to 72 h ago, so the dry-spell rule does not apply
            h = (at.replace(minute=0) - timedelta(hours=k)).isoformat()
            con.execute("insert into weather_hours values ('killington',?,?,0,60,-5,'')", (h, last24 / 24 if k < 24 else before))
        if inches is not None:
            con.execute("insert into snow_obs values ('killington','2026-12-18T12:00:00+00:00',?,'')", (inches,))
        return weather.hold_unlikely(con, "killington", at.isoformat(), {"fresh_snow": {"value": value, "conf": 0.99}}, True)[1]

    assert "NOAA" in why(0.0)["fresh_snow"] and why(0.04)
    assert not why(0.05)             # NOAA has a trace
    assert not why(0.0, last24=5.0)  # snow was forecast (Killington 12-19: 1 in. reported, NOAA 0.04)
    assert not why(None)             # no analysis (Alyeska)
    assert not why(0.0, value="none")


def _ski_page(start, n, temp, chill, wind, gust, pop, kinds):
    """_page with the series of the ski-day outlook: each of temp.. is a function of the hour's index."""
    x = _page(start, [0.0] * n, [pop(k) for k in range(n)], [temp(k) for k in range(n)]).decode()
    vals = lambda f: "".join("<value xsi:nil='true'/>" if f(k) is None else f"<value>{f(k)}</value>" for k in range(n))
    cond = "".join("<weather-conditions>" + "".join(f"<value weather-type='{w}' coverage='likely'/>" for w in kinds(k)) + "</weather-conditions>"
                   for k in range(n))
    return x.replace("<parameters>", f"<location><height datum='mean sea level'>9800</height></location><parameters><temperature type='wind chill'>{vals(chill)}"
                     f"</temperature><wind-speed type='sustained'>{vals(wind)}</wind-speed><wind-speed type='gust'>{vals(gust)}</wind-speed>"
                     f"<weather>{cond}</weather>", 1).encode()


class TzReg:
    resorts = {"alta": {"name": "Alta", "lat": 40.59, "lon": -111.64, "tz": "America/Denver"}}


def test_ski_days_cover_nine_to_four_local(tmp_path, monkeypatch):
    import sqlite3
    now = datetime(2026, 12, 21, 13, tzinfo=timezone.utc)  # 6 am in Denver; index k is local hour 6 + k
    hour = lambda k: (6 + k) % 24
    page = _ski_page(now, 120, temp=lambda k: 20 + hour(k), chill=lambda k: None if hour(k) == 9 else hour(k), wind=lambda k: hour(k),
                     gust=lambda k: 40 if k == 6 else None, pop=lambda k: 90 if hour(k) == 20 else 30, kinds=lambda k: ["rain showers", "fog"] if k == 5 else [])
    _serve(monkeypatch, page, _ndfd([(now - timedelta(hours=6), 78, 7.8)]))  # 0.1 in. an hour
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(TzReg(), con, now)
    fc = weather.forecast(con, "alta", TzReg.resorts["alta"], now)
    assert fc["elev_ft"] == 9800 and "days_basis" in fc
    d = fc["days"]
    assert [x["date"] for x in d] == ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25"]
    # 9 am to the hour starting 3 pm; the blank chill at 9 am (29 F) is not a zero; the 8 pm chance and the fog do not count
    assert {k: d[1][k] for k in d[1] if k != "date"} == {"temp_high_f": 35, "temp_low_f": 29, "wind_chill_low_f": 10, "wind_max_mph": 15,
                                                        "precip_chance_pct": 30, "snow_in": 2.4}
    assert d[0]["precip"] == ["rain"] and d[0]["gust_max_mph"] == 40
    assert "snow_in" not in d[0] and "snow_in" not in d[4]  # midnight to 5 am unknown; beyond 72 h


def test_ski_days_today_survives_a_refetch_then_drops(tmp_path, monkeypatch):
    import sqlite3
    morning = datetime(2026, 12, 21, 13, tzinfo=timezone.utc)
    page = lambda start, t: _ski_page(start, 100, lambda k: t, lambda k: t - 5, lambda k: 5, lambda k: None, lambda k: 0, lambda k: [])
    nd = _ndfd([(morning, 90, 0)])
    con = sqlite3.connect(tmp_path / "s.db")
    _serve(monkeypatch, page(morning, 30), nd)
    weather.refresh(TzReg(), con, morning)
    noon = morning + timedelta(hours=6)
    _serve(monkeypatch, page(noon, 20), nd)
    weather.refresh(TzReg(), con, noon)
    today = weather.ski_days(con, "alta", "America/Denver", noon)["days"][0]
    assert today["date"] == "2026-12-21" and (today["temp_low_f"], today["temp_high_f"]) == (20, 30)
    assert weather.ski_days(con, "alta", "America/Denver", morning + timedelta(hours=9))["days"][0]["date"] == "2026-12-22"  # 3 pm
    assert weather.ski_days(con, "alta", "America/Denver", noon + timedelta(hours=13)) is None  # stale


def test_a_page_without_wind_still_gives_the_forecast(tmp_path, monkeypatch, capsys):
    import sqlite3
    now = datetime(2026, 12, 21, 13, tzinfo=timezone.utc)
    _serve(monkeypatch, _page(now, [0.0] * 90, [0] * 90, [14] * 90), _ndfd([(now, 72, 1)]))
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(TzReg(), con, now)
    fc = weather.forecast(con, "alta", TzReg.resorts["alta"], now)
    assert fc["snow_next72_in"] == 1.0 and "days" not in fc and "no ski-day outlook at 1" in capsys.readouterr().out


def test_hold_unlikely_rain_hours_hold_student_snowing_only():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 8, 17, 18, tzinfo=timezone.utc)
    f = {"precip_now": {"value": "snow", "conf": 0.97}, "snowmaking": {"value": "on", "conf": 0.9}}

    def hours(rows):
        weather.ensure(con)
        con.execute("delete from weather_hours")
        for k, (snow, qpf, pop, t) in zip((-1, 0, 1), rows):
            con.execute("insert into weather_hours values ('alta',?,?,?,?,?,'')",
                        ((at.replace(minute=0) + timedelta(hours=k)).isoformat(), snow, qpf, pop, t))

    hours([(0, 1.5, 90, 2.0), (0, 0.4, 80, 1.1), (0, 2.0, 95, 3.3)])
    got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True)
    assert got["precip_now"] == {"value": "snow", "conf": 0.0, "held": 0.97} and list(why) == ["precip_now"]
    assert got["snowmaking"] == f["snowmaking"]
    assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})  # Haiku's read stands
    none = {"precip_now": {"value": "none", "conf": 0.9}}
    assert weather.hold_unlikely(con, "alta", at.isoformat(), none, student=True) == (none, {})
    for rows in ([(0, 1.5, 90, 2.0), (0.5, 0.4, 80, 1.1), (0, 2.0, 95, 3.3)],   # some snow forecast
                 [(0, 1.5, 90, 2.0), (0, 0.4, 80, -0.5), (0, 2.0, 95, 3.3)],   # an hour at 0 C or under
                 [(0, 1.5, 90, 2.0), (0, 0.1, 80, 1.1), (0, 2.0, 95, 3.3)],    # hardly any precipitation
                 [(0, 1.5, 40, 2.0), (0, 0.4, 80, 1.1), (0, 2.0, 95, 3.3)],    # chance under 50%
                 [(0, 1.5, 90, 2.0), (0, None, 80, 1.1), (0, 2.0, 95, 3.3)]):  # unknown
        hours(rows)
        assert weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True) == (f, {})


def test_student_snowing_held_when_warm_at_the_frame_time():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 24, 16, 18, tzinfo=timezone.utc)
    f = {"precip_now": {"value": "snow", "conf": 0.95}, "snowmaking": {"value": "on", "conf": 0.9}}

    def wx(temps, snow=(0, 0, 0)):
        weather.ensure(con)
        con.execute("delete from weather_hours")
        for k, t, s in zip((-1, 0, 1), temps, snow):
            con.execute("insert into weather_hours values ('alta',?,?,0,16,?,'')", ((at.replace(minute=0) + timedelta(hours=k)).isoformat(), s, t))
    wx((9.4, 7.2, 5.0))  # Appalachian 12-24: too_warm is false (the next hour is 5.0 C), 6.5 C at 16:18
    assert not weather.too_warm(con, "alta", at)
    got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True)
    assert got["precip_now"]["conf"] == 0.0 and list(why) == ["precip_now"] and got["snowmaking"] == f["snowmaking"]
    assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})  # Haiku: unchanged
    for temps, snow in (((9.4, 7.2, 5.0), (0, 0, 0.8)), ((5.0, 4.0, 5.0), (0, 0, 0)), ((6, 5.5, 2.0), (0, 0, 0)), ((6, None, 6), (0, 0, 0))):
        wx(temps, snow)  # snow forecast, 4.3 C or 4.5 C at 16:18, or unknown: the read stands
        assert weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True) == (f, {})


def test_student_new_snow_held_after_a_warm_rain_day():
    import sqlite3
    con = sqlite3.connect(":memory:")
    at = datetime(2026, 12, 24, 19, 18, tzinfo=timezone.utc)
    f = {"fresh_snow": {"value": "light", "conf": 0.944}}

    def wx(temps, snow, qpf):
        weather.ensure(con)
        con.execute("delete from weather_hours")
        h0 = at.replace(minute=0)
        for k in range(24):  # oldest first, the frame's hour last
            con.execute("insert into weather_hours values ('alta',?,?,?,60,?,'')",
                        ((h0 - timedelta(hours=23 - k)).isoformat(), snow[k], qpf[k], temps[k]))
    # Appalachian 12-24: 20 h of 7-12 C rain, then snow at 4 and 3 C (1.7 mm): held
    temps = [12] * 18 + [9, 7, 5, 4.4, 3.3, 3.3]
    snow = [0] * 22 + [0.85, 0.85]
    qpf = [2] * 18 + [0] * 6
    wx(temps, snow, qpf)
    got, why = weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True)
    assert got["fresh_snow"]["conf"] == 0.0 and "rain day" in why["fresh_snow"]
    assert weather.hold_unlikely(con, "alta", at.isoformat(), f) == (f, {})  # Haiku: unchanged
    for t2, s2, q2 in ((temps, [0] * 20 + [1, 1, 1, 1], qpf),             # 4 mm since the warm hour: real snow can show
                       (temps[:-1] + [-1], snow, qpf),                     # 0 C or below at the frame: can be new
                       (temps, [0] * 17 + [0.8] + [0] * 4 + [0.85, 0.85], qpf),  # snow in a warm hour: a mix
                       (temps, snow, [0.1] * 24),                          # no rain: a sunny thaw
                       ([2] * 24, snow, qpf)):                             # never above 5 C
        wx(t2, s2, q2)
        assert "rain day" not in weather.hold_unlikely(con, "alta", at.isoformat(), f, student=True)[1].get("fresh_snow", "")


def test_the_week_ahead_is_fetched_again_after_four_pm_local(tmp_path, monkeypatch):
    import sqlite3
    page = lambda start: _ski_page(start, 168, lambda k: 20, lambda k: 15, lambda k: 5, lambda k: None, lambda k: 0, lambda k: [])
    nd = _ndfd([(datetime(2026, 12, 24, 12, tzinfo=timezone.utc), 90, 0)])
    con = sqlite3.connect(tmp_path / "s.db")
    first = datetime(2026, 12, 24, 22, 19, tzinfo=timezone.utc)  # 3:19 pm in Denver: today has left the outlook
    _serve(monkeypatch, page(first.replace(minute=0)), nd)
    weather.refresh(TzReg(), con, first)
    assert len(weather.ski_days(con, "alta", "America/Denver", first)["days"]) == 6  # Dec 31 3 pm not yet on the page
    at4 = datetime(2026, 12, 24, 23, 17, tzinfo=timezone.utc)  # 4:17 pm, only 1 h after the last fetch
    calls = _serve(monkeypatch, page(at4.replace(minute=0)), nd)
    weather.refresh(TzReg(), con, at4)
    assert calls and len(weather.ski_days(con, "alta", "America/Denver", at4)["days"]) == 7
    for later in (at4 + timedelta(hours=1), at4 + timedelta(hours=2)):  # once a day: 5:17 and 6:17 pm are not due again
        calls = _serve(monkeypatch, page(later.replace(minute=0)), nd)
        weather.refresh(TzReg(), con, later)
        assert calls == []
    assert not weather._week_ahead_due({"tz": "America/Denver"}, first.isoformat(), datetime(2026, 12, 25, 21, tzinfo=timezone.utc))  # 2 pm next day
    assert weather._week_ahead_due({"tz": "America/Denver"}, first.isoformat(), datetime(2026, 12, 25, 23, tzinfo=timezone.utc))
    assert not weather._week_ahead_due({"name": "no tz"}, first.isoformat(), at4) and not weather._week_ahead_due(TzReg.resorts["alta"], None, at4)


def test_students_new_snow_is_sized_from_noaa():
    # DR5 (12-29): the student's one new-snow value is "light"; 3 in. or more in NOAA's analysis makes it "heavy".
    import sqlite3
    con = sqlite3.connect(":memory:")
    weather.ensure(con)
    at = datetime(2026, 12, 29, 15, 18, tzinfo=timezone.utc)

    def sized(inches, value="light", valid="2026-12-29T12:00:00+00:00", held=None):
        con.execute("delete from snow_obs")
        if inches is not None:
            con.execute("insert into snow_obs values ('hunter',?,?,?)", (valid, inches, valid))
        f = {"value": value, "conf": 0.9}
        if held:
            f["held"] = held
        fields = {"fresh_snow": f, "snow_cover": {"value": "good", "conf": 0.99}}
        why = weather.size_new_snow(con, "hunter", at, fields)
        return fields["fresh_snow"]["value"], why

    assert sized(16.1)[0] == "heavy" and "16.1 in." in sized(16.1)[1] and "early issue" in sized(16.1)[1]
    # DR6 (12-30): an early issue (made under 6 h after the period ended) sizes "heavy" only from 6 in.
    assert sized(6.0)[0] == "heavy" and sized(5.9) == ("light", None) and sized(3.0) == ("light", None)
    con.execute("insert into snow_obs_file values ('2026-12-29T12:00:00+00:00','2026-12-29T18:05:00+00:00','')")
    assert sized(3.0)[0] == "heavy" and "early" not in sized(3.0)[1]  # settled: 3 in. as before
    con.execute("delete from snow_obs_file")
    assert sized(2.9) == ("light", None) and sized(None) == ("light", None)
    assert sized(8.0, valid="2026-12-28T12:00:00+00:00") == ("light", None)  # too old
    assert sized(8.0, value="none") == ("none", None)
    assert sized(8.0, held="rain day") == ("light", None)
    assert weather.size_new_snow(con, "hunter", at, {"snow_cover": {"value": "good", "conf": 0.9}}) is None
