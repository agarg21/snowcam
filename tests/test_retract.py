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
