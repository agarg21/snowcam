import json
from datetime import datetime, timezone

from snowcam import retract


def f(v, c=0.8):
    return {"value": v, "conf": c}


def test_tied_on_public_grade():
    rds = [("trail", {"snow_cover": f("full")}), ("trail", {"snow_cover": f("patchy")}),
           ("summit", {"snow_cover": f("unknown", 0.9)})]
    assert retract.tied(rds, "snow_cover") == {"good", "thin"}
    rds.append(("trail", {"snow_cover": f("bare")}))
    assert retract.tied(rds, "snow_cover") == set()
    assert retract.tied([("trail", {"snow_cover": f("full", 0.5)}), ("trail", {"snow_cover": f("bare")})], "snow_cover") == set()


def test_load_keeps_last_week(tmp_path, monkeypatch):
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"retracted": {"vail": {"2026-12-02T15:20:52+00:00": ["snow_cover"],
                                                    "2026-11-20T15:00:00+00:00": ["visibility"]}}}))
    monkeypatch.setattr(retract, "PATH", p)
    got = retract.load(datetime(2026, 12, 4, tzinfo=timezone.utc))
    assert got == {"vail": {"2026-12-02T15:20:52+00:00": ["snow_cover"]}}
    assert retract.load(datetime(2026, 12, 20, tzinfo=timezone.utc)) == {}
    monkeypatch.setattr(retract, "PATH", tmp_path / "missing.json")
    assert retract.load() == {}


def test_replay_unlikely_and_merge():
    import sqlite3
    from datetime import timedelta
    from snowcam import weather
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    weather.ensure(con)
    con.execute("create table resort_state (resort text, ts text, fused text)")
    at = datetime(2026, 12, 14, 17, 20, 5, tzinfo=timezone.utc)
    for rid, temp in (("warm", 11), ("cold", -4)):
        con.execute("insert into resort_state values (?,?,?)", (rid, at.isoformat(), json.dumps({"snowmaking": "on", "precip_now": "snow"})))
        for k in (-1, 0, 1):
            con.execute("insert into weather_hours values (?,?,0,0,0,?,'')",
                        (rid, (at.replace(minute=0, second=0) + timedelta(hours=k)).isoformat(), temp))
    got = retract.replay_unlikely(con, "2026-12-10")
    assert got == {"warm": {"2026-12-14T17:20:05+00:00": ["falling_snow", "snowmaking"]}}
    old = {"warm": {"2026-12-14T17:20:05+00:00": ["snow_cover"]}, "vail": {"2026-12-02T15:20:52+00:00": ["snow_cover"]}}
    m = retract.merge(old, got)
    assert m["warm"]["2026-12-14T17:20:05+00:00"] == ["falling_snow", "snow_cover", "snowmaking"] and m["vail"] == old["vail"]


def test_replay_lean_retracts_not_snowing_in_a_wet_hour():
    import sqlite3
    from datetime import timedelta
    from types import SimpleNamespace as NS
    from snowcam import student, weather
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    weather.ensure(con)
    con.executescript(student.SCHEMA)
    con.execute("create table resort_state (resort text, ts text, fused text)")
    con.execute("create table readings (id integer primary key, model text)")
    at = datetime(2026, 12, 16, 16, 18, 53, tzinfo=timezone.utc)
    reg = NS(resorts={"wet", "grey", "sure"}, by_resort=lambda rid: [NS(id=rid + "-1", usable=True), NS(id=rid + "-2", usable=True)])
    i = 0
    for rid, pop, p in (("wet", 97, 0.8), ("grey", 40, 0.8), ("sure", 97, 0.95)):
        con.execute("insert into resort_state values (?,?,?)", (rid, (at + timedelta(minutes=3)).isoformat(), json.dumps({"precip_now": "none"})))
        for k in (-1, 0, 1):
            con.execute("insert into weather_hours values (?,?,0,0,?,-2,'')",
                        (rid, (at.replace(minute=0, second=0) + timedelta(hours=k)).isoformat(), pop))
        for cam, v, c in ((rid + "-1", "none", 0.95), (rid + "-2", "snow", p)):
            i += 1
            con.execute("insert into readings values (?, 'student-v5')", (i,))
            con.execute("insert into student_preds values (?,?,?,?,?,'v5',?,'{}')",
                        (i, i, i, cam, at.isoformat(), json.dumps({"precip_now": {"value": v, "conf": c}})))
    assert retract.replay_lean(reg, con, "2026-12-10") == {"wet": {"2026-12-16T16:21:53+00:00": ["falling_snow"]}}


def _no_run_db():
    import sqlite3
    from snowcam import store, verify
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    verify.ensure(con)
    return con


def _read(con, cam, ts, model, pv, value, check=None):
    n = con.execute("select count(*) from readings").fetchone()[0] + 1
    con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields) values (?,?,?,?,?,?,?)",
                (n, n, cam, ts, model, pv, json.dumps({"snow_cover": f(value), "fresh_snow": f("none")})))
    if check:
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields) values (?,?,?,?,?,?,?)",
                    (n, cam, "r", ts, "initial", "claude-sonnet-x", json.dumps({"snow_cover": f(check)})))


def test_no_run_cams_follow_the_readers_unknown():
    from snowcam import student
    con = _no_run_db()
    for i in range(12):
        ts = f"2026-12-02T{i:02d}:00:00+00:00"
        _read(con, "rink", ts, "claude-haiku-x", "v0.9", "unknown", "unknown")
        _read(con, "far", ts, "claude-haiku-x", "v0.9", "unknown", "mostly" if i < 8 else "unknown")  # Sonnet sees a run
        _read(con, "run", ts, "claude-haiku-x", "v0.9", "full" if i < 4 else "unknown")
        _read(con, "old", ts, "claude-haiku-x", "v0.6", "unknown")  # before the runs-only definition
        if i < 5:
            _read(con, "new", ts, "claude-haiku-x", "v0.9", "unknown")  # too few reads
    assert student.no_run_cams(con) == {"rink"}
    got = student.drop_no_run("rink", {"snow_cover": f("good"), "fresh_snow": f("none")}, {"rink"})
    assert got == {"fresh_snow": f("none")}
    assert "snow_cover" in student.drop_no_run("run", {"snow_cover": f("good")}, {"rink"})
    for i in range(40):  # re-aimed at a run: the latest reads decide
        _read(con, "rink", f"2026-12-20T00:{i:02d}:00+00:00", "claude-haiku-x", "v0.9", "full")
    assert student.no_run_cams(con) == set()


def test_replay_no_run_retracts_only_cover_that_leaned_on_the_cam():
    from snowcam.config import Cam, Registry
    con = _no_run_db()
    cams = [Cam(id=i, name=i, feed="still", role="trail", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC", url="x")
            for i in ("rink", "run")]
    for i in range(12):
        _read(con, "rink", f"2026-12-02T{i:02d}:00:00+00:00", "claude-haiku-x", "v0.9", "unknown")
    _read(con, "rink", "2026-12-14T15:18:00+00:00", "student-v5", "student-v5", "good")
    _read(con, "rink", "2026-12-14T17:18:00+00:00", "student-v5", "student-v5", "good")
    _read(con, "run", "2026-12-14T17:18:00+00:00", "student-v5", "student-v5", "good")
    for t in ("2026-12-14T15:20:00+00:00", "2026-12-14T17:20:00+00:00"):
        con.execute("insert into resort_state(resort, ts, fused) values ('r', ?, ?)", (t, json.dumps({"snow_cover": "good"})))
    got = retract.replay_no_run(Registry(cams=cams, resorts={"r": {}}), con, "2026-12-10")
    assert got == {"r": {"2026-12-14T15:20:00+00:00": ["snow_cover"]}}


def test_replay_crowds_retracts_unsure_busy_and_no_base_cams():
    from snowcam import student
    from snowcam.config import Cam, Registry
    con = _no_run_db()
    cam = lambda i, r: Cam(id=i, name=i, feed="still", role="base", resort_id=r, resort_name=r, lat=0, lon=0, tz="UTC", url="x")
    rink = next(iter(student.NO_BASE_CAMS))
    reg = Registry(cams=[cam("a", "ra"), cam(rink, "rb")], resorts={"ra": {}, "rb": {}})
    n = 0
    for c, rid, t, v, p in (("a", "ra", "15", "busy", 0.8), ("a", "ra", "17", "busy", 0.95), ("a", "ra", "19", "light", 0.9),
                            (rink, "rb", "15", "light", 1.0)):
        n += 1
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields) values (?,?,?,?,?,?,?)",
                    (n, n, c, f"2026-12-14T{t}:18:00+00:00", "student-v5", "student-v5", json.dumps({"base_busyness": f(v, p)})))
        con.execute("insert into resort_state(resort, ts, fused) values (?,?,?)",
                    (rid, f"2026-12-14T{t}:20:00+00:00", json.dumps({"base_busyness": v})))
    assert retract.replay_crowds(reg, con, "2026-12-10") == {
        "ra": {"2026-12-14T15:20:00+00:00": ["base_busyness"]}, "rb": {"2026-12-14T15:20:00+00:00": ["base_busyness"]}}


def test_replay_guns_retracts_outvoted_on_and_cams_that_cannot_tell():
    from snowcam import student, weather
    from snowcam.config import Cam, Registry
    con = _no_run_db()
    weather.ensure(con)
    cams = [Cam(id=i, name=i, feed="still", role="trail", resort_id=r, resort_name=r, lat=0, lon=0, tz="UTC", url="x")
            for i, r in (("a", "r"), ("b", "r"), ("c", "r"), ("lodge", "q"))]
    add = lambda c, ts, m, v, p: con.execute(
        "insert into readings(frame_id, cam, ts, model, prompt_version, fields) values (0,?,?,?,?,?)",
        (c, ts, m, m, json.dumps({"snowmaking": f(v, p)})))
    for i in range(40):
        add("lodge", f"2026-12-02T00:{i:02d}:00+00:00", "claude-haiku-x", "unknown", 0.3)
        add("a", f"2026-12-02T00:{i:02d}:00+00:00", "claude-haiku-x", "unknown" if i else "on", 0.3)  # saw them once
    assert student.no_guns_cams(con) == {"lodge"}
    assert student.drop_no_run("lodge", {"snowmaking": f("on")}, set(), set(), {"lodge"}) == {}
    for t, on in (("15", 0.95), ("17", 0.75), ("19", None)):
        ts = f"2026-12-14T{t}:18:00+00:00"
        add("a", ts, "student-v5", "on" if on else "off", on or 0.9)
        add("b", ts, "student-v5", "off", 0.99)
        add("c", ts, "student-v5", "off", 0.99)
        con.execute("insert into resort_state(resort, ts, fused) values ('r',?,?)",
                    (f"2026-12-14T{t}:20:00+00:00", json.dumps({"snowmaking": "off"})))
    add("lodge", "2026-12-14T15:18:00+00:00", "student-v5", "on", 0.95)
    con.execute("insert into resort_state(resort, ts, fused) values ('q','2026-12-14T15:20:00+00:00',?)", (json.dumps({"snowmaking": "on"}),))
    got = retract.replay_guns(Registry(cams=cams, resorts={"r": {}, "q": {}}), con, "2026-12-10")
    assert got == {"r": {"2026-12-14T15:20:00+00:00": ["snowmaking"], "2026-12-14T17:20:00+00:00": ["snowmaking"]},
                   "q": {"2026-12-14T15:20:00+00:00": ["snowmaking"]}}


def test_covered_lens_is_not_fog():
    from datetime import timedelta
    from snowcam import student
    con = _no_run_db()
    at = datetime(2026, 12, 17, 16, 20, tzinfo=timezone.utc)
    gate = lambda s: json.dumps({"checks": {"visibility": {"status": s}}})
    n = 0
    for cam in ("lens", "fog"):
        for h in range(0, 24, 2):
            n += 1
            con.execute("insert into frames(id, cam, ts, gates) values (?,?,?,?)",
                        (n, cam, (at - timedelta(hours=h, minutes=2)).isoformat(), gate("pass" if cam == "fog" and h == 20 else "fail")))
    def clear(cam, k):
        for h in range(k):
            m = con.execute("select count(*) from readings").fetchone()[0] + 1
            con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields) values (?,?,?,?,?,?,?)",
                        (m, m, cam, (at - timedelta(hours=h, minutes=2)).isoformat(), "student-v5", "student-v5", json.dumps({"visibility": f("clear", 0.95)})))
    clear("two", 2); clear("top", 3)
    covered = lambda cam, tops: student.lens_covered(con, cam, tops, at.isoformat())
    assert covered("lens", ["top"])
    assert not covered("lens", ["two"])  # the summit not clear for long enough
    assert not covered("lens", [])       # no summit cam to say so
    assert not covered("lens", ["lens"])
    assert not covered("fog", ["top"])   # it cleared once in the day: real weather


def test_lone_held_cam_on_a_dry_day_is_not_fog():
    from datetime import timedelta
    from snowcam import student
    con = _no_run_db()
    at = datetime(2026, 12, 20, 20, 20, tzinfo=timezone.utc)
    gate = lambda s, sun=20: json.dumps({"checks": {"visibility": {"status": s}}, "metrics": {"sun_elevation": sun}})
    n = 0
    def add(cam, status, hours=(0, 1, 2, 3), sun=20):
        nonlocal n
        for h in hours:
            n += 1
            con.execute("insert into frames(id, cam, ts, gates) values (?,?,?,?)",
                        (n, cam, (at - timedelta(hours=h, minutes=2)).isoformat(), gate(status, sun)))
    add("lens", "fail"); add("ok1", "pass"); add("ok2", "degraded")
    add("fog", "fail"); add("fog2", "fail", hours=(1,)); add("fog2", "pass", hours=(0, 2, 3))
    add("young", "fail", hours=(0, 1)); add("night", "fail", sun=-5)
    lone = lambda cam, others: student.lone_fog(con, cam, others, at.isoformat())
    assert lone("lens", ["lens", "ok1", "ok2"])
    assert not lone("lens", ["lens"])                # nobody else to say so
    assert not lone("lens", ["ok1", "fog"])          # another cam held too: real weather
    assert not lone("fog", ["fog2", "ok1"])          # the other cam was held once in the window
    assert not lone("young", ["ok1"])                # held for under 3 h
    assert not lone("night", ["ok1"])                # no daylight frames


def test_held_new_snow_blanks_another_cams_no_new_snow():
    from snowcam import weather
    from snowcam.fusion import NEW_SNOW_HELD, fuse
    assert NEW_SNOW_HELD == weather.NEW_SNOW_SURE
    fresh = lambda **k: {"fresh_snow": {"conf": 0.0, **k}}
    none = ("trail", {"fresh_snow": f("none", 0.97)})
    got = lambda *r: fuse("r", list(r), []).fused["fresh_snow"]
    assert got(none) == "none"
    assert got(none, ("base", fresh(value="light", held=0.83))) is None
    assert got(none, ("base", fresh(value="light", held=0.95))) == "none"   # held for three warm, dry days: never right
    assert got(none, ("base", fresh(value="none", held=0.83))) == "none"
    assert got(none, ("summit", {"fresh_snow": f("light", 0.95)}), ("base", fresh(value="light", held=0.83))) == "light"


def test_replay_new_snow():
    from snowcam import weather
    from snowcam.config import Cam, Registry
    con = _no_run_db()
    cams = [Cam(id=i, name=i, feed="still", role="trail", resort_id="r", resort_name="r", lat=0, lon=0, tz="UTC", url="x") for i in "ab"]
    for t, a in (("15", {"value": "light", "conf": 0.0, "held": 0.8}), ("19", f("none"))):
        ts = f"2026-12-14T{t}:18:00+00:00"
        for c, v in (("a", a), ("b", f("none", 0.95))):
            con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields) values (0,?,?,'student-v5','student-v5',?)",
                        (c, ts, json.dumps({"fresh_snow": v})))
        con.execute("insert into resort_state(resort, ts, fused) values ('r',?,?)", (f"2026-12-14T{t}:20:00+00:00", json.dumps({"fresh_snow": "none"})))
    weather.ensure(con)
    assert retract.replay_new_snow(Registry(cams=cams, resorts={"r": {}}), con, "2026-12-10") == {"r": {"2026-12-14T15:20:00+00:00": ["fresh_snow"]}}


def test_quiet_from_a_sweeping_cam_is_no_crowds():
    from snowcam.config import Cam, Registry
    from snowcam.fusion import sweep_fields
    crowd = lambda v: {"base_busyness": f(v, 0.95), "snow_cover": f("good", 0.95)}
    assert set(sweep_fields(crowd("light"))) == set(sweep_fields(crowd("empty"))) == {"snow_cover"}
    assert sweep_fields(crowd("normal")) == crowd("normal") and sweep_fields(crowd("busy")) == crowd("busy")
    assert sweep_fields({"snow_cover": f("good", 0.95)}) == {"snow_cover": f("good", 0.95)}
    con = _no_run_db()
    cams = [Cam(id=i, name=i, feed="still", role="base", resort_id=r, resort_name=r, lat=0, lon=0, tz="UTC", url="x", pans=p)
            for i, r, p in (("sweep", "r", True), ("still", "q", False), ("sweep2", "s", True), ("still2", "s", False))]
    for t, v in (("15", "light"), ("19", "busy")):
        for c in cams:
            con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields) values (0,?,?,'student-v5','student-v5',?)",
                        (c.id, f"2026-12-14T{t}:18:00+00:00", json.dumps(crowd(v))))
        for r in "rqs":
            con.execute("insert into resort_state(resort, ts, fused) values (?,?,?)", (r, f"2026-12-14T{t}:20:00+00:00", json.dumps({"base_busyness": v})))
    # only the resort whose "quiet" had no fixed cam behind it
    assert retract.replay_crowds(Registry(cams=cams, resorts={"r": {}, "q": {}, "s": {}}), con, "2026-12-10") == {
        "r": {"2026-12-14T15:20:00+00:00": ["base_busyness"]}}
