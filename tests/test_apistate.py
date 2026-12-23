import json
import sqlite3

import numpy as np
from PIL import Image

from snowcam import apistate, cli, store, student, verify
from snowcam.config import Cam


def test_billing_errors_switch_api_off_and_back(tmp_path, monkeypatch):
    con = sqlite3.connect(tmp_path / "t.db")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("SNOWCAM_API", raising=False)
    assert apistate.off(con) == (False, "")
    assert apistate.is_billing_error(Exception("Error code: 400 - Your credit balance is too low to access the Anthropic API"))
    assert not apistate.is_billing_error(TimeoutError("read timed out"))
    apistate.mark_off(con, "credit balance is too low")
    off, why = apistate.off(con)
    assert off and "credit balance" in why
    apistate.mark_on(con)
    assert apistate.off(con)[0] is False
    monkeypatch.setenv("SNOWCAM_API", "off")
    assert apistate.off(con) == (True, "SNOWCAM_API=off")
    monkeypatch.delenv("SNOWCAM_API")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert apistate.off(con)[0] is True


def test_fallback_stores_sure_fields_any_role_and_skips_stakes_and_night(tmp_path, monkeypatch):
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    p = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), "white").save(p)
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(student, "EMB_DIR", tmp_path / "emb")

    class Fake:
        version, backbones = "v3", ["x"]
        def read_path(self, cam_id, path):
            return ({"snow_cover": {"value": "good", "conf": 0.95}, "fresh_snow": {"value": "none", "conf": 0.55}},
                    {"snow_cover": True, "fresh_snow": False}, [np.zeros(4)])
    monkeypatch.setattr(student, "solo_reader", lambda: Fake())
    cli._SOLO_STATE.clear()
    mk = lambda role: Cam(id=f"c-{role}", name="C", feed="x", role=role, resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC")
    day = json.dumps({"metrics": {"sun_elevation": 20}})
    row = lambda i, g=day: {"id": i, "ts": "2099-01-01T15:00:00+00:00", "path": str(p), "gates": g}
    assert cli._student_fallback(con, mk("base"), row(1), "test")       # base cams too, unlike calm solo reads
    assert cli._student_fallback(con, mk("trail"), row(2), "test")
    assert not cli._student_fallback(con, mk("stake"), row(3), "test")  # no stake reads without the API
    assert not cli._student_fallback(con, mk("trail"), row(4, json.dumps({"metrics": {"sun_elevation": -10}})), "test")
    r = con.execute("select model, fields, notes from readings where cam='c-base'").fetchone()
    f = json.loads(r["fields"])
    assert r["model"] == "student-v3" and set(f) == {"snow_cover"} and "API off" in r["notes"]  # unsure fields left out
    cli._SOLO_STATE["no_run"] = {"c-trail"}  # 12-17: no ski run in view, and cover was the only sure field: nothing stored
    n = con.execute("select count(*) from readings").fetchone()[0]
    assert not cli._student_fallback(con, mk("trail"), row(5), "test")
    assert con.execute("select count(*) from readings").fetchone()[0] == n


def test_v5_fields_crowds_only_on_base_and_solo_reads_unblocked():
    f = {"snow_cover": {"value": "good", "conf": 0.95}, "fresh_snow": {"value": "some", "conf": 0.9},
         "base_busyness": {"value": "busy", "conf": 0.9}}
    sure = {k: True for k in f}
    out = student.fallback_fields(f, sure)
    assert out["fresh_snow"]["value"] == "light" and out["base_busyness"]["value"] == "busy"
    calm = {"snow_cover": f["snow_cover"], "fresh_snow": {"value": "none", "conf": 0.9}, "base_busyness": f["base_busyness"]}
    assert set(student.solo_fields(calm, sure)) == {"snow_cover", "fresh_snow"}  # crowds ignored, not blocking


def test_describe_new_skips_low_sun_frame_without_crashing(tmp_path, monkeypatch):
    """12-06: describe_new read row["ts"] for the sun floor but did not select it (IndexError killed a pass)."""
    from datetime import datetime, timezone
    from snowcam.config import Registry
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.delenv("SNOWCAM_API", raising=False)
    p = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), "white").save(p)
    ts = datetime.now(timezone.utc).isoformat()
    con.execute("insert into frames(cam, ts, path, gate_status, gates) values (?,?,?,?,?)",
                ("new-cam", ts, str(p), "pass", json.dumps({"metrics": {"sun_elevation": 4.0}})))
    cam = Cam(id="new-cam", name="N", feed="x", role="trail", resort_id="r", resort_name="R", lat=40.0, lon=-75.0, tz="America/New_York")
    called = []
    monkeypatch.setattr("snowcam.describe.call", lambda *a, **k: called.append(1))
    cli.describe_new(Registry(cams=[cam], resorts={}), con)
    assert called == []  # 4 deg is under the 10 deg floor where the December sun climbs past 12 deg


def test_describe_new_runs_before_the_read_and_stops_at_a_billing_error(tmp_path, monkeypatch):
    """12-19: profiled after the read, every cam with a reset reference went dark for a pass."""
    from datetime import datetime, timezone
    from pathlib import Path
    from snowcam.config import Registry
    steps = (Path(__file__).parents[1] / ".github/workflows/collect.yml").read_text()
    order = [steps.index(f"python -m snowcam.cli {c}") for c in ("reference-missing", "describe-new", "read --since")]
    assert order == sorted(order)
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.delenv("SNOWCAM_API", raising=False)
    p = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), "white").save(p)
    cams = [Cam(id=f"new-{i}", name="N", feed="x", role="trail", resort_id="r", resort_name="R", lat=39.0, lon=-106.0,
                tz="America/Denver", url="http://x") for i in range(3)]
    for c in cams:
        con.execute("insert into frames(cam, ts, path, gate_status, gates) values (?,?,?,?,?)",
                    (c.id, datetime.now(timezone.utc).isoformat(), str(p), "pass", json.dumps({"metrics": {"sun_elevation": 30.0}})))
    calls = []
    def broke(req):
        calls.append(1)
        raise RuntimeError("Error code: 400 - Your credit balance is too low to access the Anthropic API")
    monkeypatch.setattr("snowcam.describe.call", broke)
    cli.describe_new(Registry(cams=cams, resorts={}), con)
    assert len(calls) == 1 and apistate.off(con)[0]  # one failed call, then the student reads this pass
    apistate.mark_on(con)
    monkeypatch.setattr("snowcam.describe.call", lambda req: {"describe": "A run.", "usable": True})  # a reply without a role
    cli.describe_new(Registry(cams=cams, resorts={}), con)
    assert con.execute("select count(*) from cam_profiles").fetchone()[0] == 3


def test_cleared_profile_cams_read_before_stay_student_readable(tmp_path):
    """12-08: a moved-view reset clears the profile; while the API is off the student keeps reading a cam it or
    Haiku read before, but never a stake or a cam only Sonnet read. 12-11: a hand-added view cam never read or profiled
    counts too (nobody rejected the view)."""
    from types import SimpleNamespace
    from snowcam import describe
    con = sqlite3.connect(tmp_path / "t.db")
    con.row_factory = sqlite3.Row
    con.execute("create table cam_profiles(cam text primary key, profile text, model text, created text)")
    con.execute("create table readings(id integer primary key, cam text, model text)")
    con.executemany("insert into readings(cam, model) values (?,?)", [
        ("cleared", "claude-haiku-5-5"), ("cleared2", "student-v5-2026-12-04"), ("stakey", "claude-haiku-5-5"),
        ("sonnet-only", "claude-sonnet-5-5"), ("profiled", "claude-haiku-5-5")])
    describe.save(con, "profiled", {"role": "base", "describe": "Base lodge.", "usable": True}, "m")

    def mk(cid, role="trail", desc=""):
        return Cam(id=cid, name=cid, feed="still", role=role, resort_id="r", resort_name="R", lat=40.0, lon=-105.0,
                   tz="America/Denver", describe=desc, url="http://x")
    cams = [mk("cleared"), mk("cleared2", "summit"), mk("stakey", "stake"), mk("sonnet-only"), mk("new"),
            mk("profiled"), mk("handwritten", desc="Hand-written.")]
    describe.apply(SimpleNamespace(cams=cams), con)
    got = {c.id: c.read_before for c in cams}
    assert got == {"cleared": True, "cleared2": True, "stakey": False, "sonnet-only": False, "new": True,
                   "profiled": False, "handwritten": False}
    assert all(not c.describe for c in cams[:5])  # Haiku still waits for describe-new


def test_unsure_busy_is_a_lean_and_blanks_only_quiet():
    f = {"base_busyness": {"value": "busy", "conf": 0.85}}
    out = student.fallback_fields(f, {"base_busyness": False})
    assert out["base_busyness"] == {"value": "busy", "conf": 0.0, "lean": 0.85}
    assert student.fallback_fields({"base_busyness": {"value": "busy", "conf": 0.45}}, {"base_busyness": False}) is None
    from snowcam import fusion
    base = lambda v, c=0.95: ("base", {"base_busyness": {"value": v, "conf": c}})
    crowd = lambda *r: fusion.fuse("R", list(r), []).fused["base_busyness"]
    assert crowd(("base", out), base("light")) is None    # not "quiet" over a possible crowd
    assert crowd(("base", out), base("normal")) == "normal"
    assert crowd(("base", out)) is None
    assert crowd(base("busy"), base("light")) == "busy"


def test_no_crowds_from_cams_without_a_base_area():
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    n = 0
    for cam, unknown, total in (("golf", 12, 12), ("base", 2, 12), ("few", 5, 5)):
        for i in range(total):
            n += 1
            con.execute("insert into verifications(id, reading_id, cam, ts, model, fields) values (?,?,?,?,?,?)",
                        (n, n, cam, f"2026-12-02T{i:02d}:00:00+00:00", "claude-sonnet-x",
                         json.dumps({"base_busyness": {"value": "unknown" if i < unknown else "light", "conf": 0.9}})))
    assert student.no_base_cams(con) == {"golf"} | student.NO_BASE_CAMS
    f = {"base_busyness": {"value": "light", "conf": 1.0}, "snow_cover": {"value": "good", "conf": 1.0}}
    assert set(student.drop_no_run("golf", f, set(), {"golf"})) == {"snow_cover"}
    assert set(student.drop_no_run("base", f, set(), {"golf"})) == set(f)


def test_held_frames_give_only_cover_and_guns_the_student_sees_plainly():
    g = lambda r: json.dumps({"metrics": {"edge_ratio": r}})
    f = {"visibility": {"value": "hazy", "conf": 0.5}, "snow_cover": {"value": "good", "conf": 0.97}, "snowmaking": {"value": "on", "conf": 0.9},
         "fresh_snow": {"value": "some", "conf": 0.99}, "precip_now": {"value": "snow", "conf": 0.99}, "base_busyness": {"value": "busy", "conf": 0.8}}
    sure = {k: True for k in f}
    assert set(student.held_fields(f, sure, g(0.25))) == {"snow_cover", "snowmaking"}
    assert set(student.held_fields(f, {**sure, "snowmaking": False}, g(0.25))) == {"snow_cover"}
    assert student.held_fields(f, sure, g(0.15)) is None
    assert student.held_fields(f, sure, None) is None
    assert student.held_fields({**f, "visibility": {"value": "poor", "conf": 0.5}}, sure, g(0.25)) is None
    # Smooth snow in plain view (Buck Hill 12-18): its visibility says "poor", so a sure cover and edges across the view decide.
    poor = {**f, "visibility": {"value": "poor", "conf": 0.97}}
    assert set(student.held_fields(poor, sure, g(0.15), lambda: 0.12)) == {"snow_cover", "snowmaking"}
    assert student.held_fields(poor, sure, g(0.15), lambda: 0.05) is None  # fog: few edges
    assert student.held_fields({**poor, "snow_cover": {"value": "good", "conf": 0.94}}, sure, g(0.15), lambda: 0.5) is None
    assert student.held_fields(poor, {**sure, "snow_cover": False}, g(0.15), lambda: 0.5) is None


def test_a_held_read_in_fog_still_blanks_clear(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from snowcam import cli
    from snowcam.config import Registry
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    cams = [Cam(id=c, name=c, feed="still", role=role, resort_id="r", resort_name="R", lat=40.0, lon=-105.0, tz="America/Denver",
                url="http://x") for c, role in (("top", "summit"), ("low", "trail"))]
    cover = {"snow_cover": {"value": "good", "conf": 0.99}}
    for i, (cid, st, f) in enumerate((("top", "fail", cover), ("low", "pass", {**cover, "visibility": {"value": "clear", "conf": 0.99}})), 1):
        con.execute("insert into frames(id, cam, ts, gate_status) values (?,?,?,?)", (i, cid, ts, st))
        store.insert_reading(con, i, cid, ts, "student-x", "student-x", f, store.HELD_NOTE if st == "fail" else "", {})
    reg = Registry(cams=cams, resorts={"r": {"name": "R"}})
    assert cli.fuse_all(reg, con)[0].fused["visibility"] == "clear"
    con.execute("insert into fog_held(frame_id, cam, ts, conf) values (1,'top',?,0.99)", (ts,))
    st = cli.fuse_all(reg, con)[0]
    assert st.fused["visibility"] is None and st.fused["snow_cover"] == "good"


def test_held_read_stands_for_its_pass_but_is_never_carried(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from PIL import Image
    from snowcam import cli
    from snowcam.config import Registry
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    now = datetime.now(timezone.utc)
    img = tmp_path / "a.jpg"; Image.new("RGB", (64, 36)).save(img)
    held = json.dumps({"status": "fail", "metrics": {"edge_ratio": 0.25, "sun_elevation": 20}, "checks": {"visibility": {"status": "fail"}}})
    mk = lambda cid: Cam(id=cid, name=cid, feed="still", role="trail", resort_id="r", resort_name="R", lat=40.0, lon=-105.0,
                         tz="America/Denver", describe="A run.", url="http://x")
    ts = (now - timedelta(minutes=5)).isoformat()
    for i, cid in enumerate(("a", "b"), 1):
        con.execute("insert into frames(id, cam, ts, path, gate_status, gates) values (?,?,?,?,?,?)", (i, cid, ts, str(img), "fail", held))
    old = (now - timedelta(hours=2)).isoformat()
    con.execute("insert into frames(id, cam, ts, gate_status) values (3,'a',?,'pass')", (old,))
    store.insert_reading(con, 3, "a", old, "student-x", "student-x", {"visibility": {"value": "clear", "conf": 0.99}}, "student read", {})
    store.insert_reading(con, 2, "b", (now - timedelta(minutes=12)).isoformat(), "student-x", "student-x",
                         {"visibility": {"value": "clear", "conf": 0.99}}, "student read", {})  # read in full minutes ago

    class S:
        version = "x"
        backbones = ["m"]
        def read_path(self, cam, path):
            f = {"visibility": {"value": "clear", "conf": 0.6}, "snow_cover": {"value": "good", "conf": 0.97}, "fresh_snow": {"value": "some", "conf": 0.99}}
            return f, {"visibility": False, "snow_cover": True, "fresh_snow": True}, []
    monkeypatch.setattr(student, "solo_reader", lambda: S())
    monkeypatch.setattr(student, "EMB_DIR", tmp_path / "emb")
    monkeypatch.setattr(cli, "_SOLO_STATE", {})
    reg = Registry(cams=[mk("a"), mk("b")], resorts={})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.setenv("SNOWCAM_API", "")
    cli.fog_held(reg, con, 0.5)
    count = lambda cid: con.execute("select count(*) from readings where cam=?", (cid,)).fetchone()[0]
    assert (count("a"), count("b")) == (1, 1)  # API on: the gate stands
    monkeypatch.setenv("SNOWCAM_API", "off")
    cli.fog_held(reg, con, 0.5)
    assert (count("a"), count("b")) == (2, 1)
    back = lambda **k: (now - timedelta(**k)).isoformat()
    assert set(json.loads(store.current_reading(con, "a", back(minutes=45), back(hours=3))["fields"])) == {"snow_cover"}
    assert store.last_read_frame(con, "a")["id"] == 3
    con.execute("insert into skips(ts, cam, reason) values (?,?,?)", (now.isoformat(), "a", "calm"))
    assert set(json.loads(store.current_reading(con, "a", back(minutes=1), back(hours=3))["fields"])) == {"visibility"}


def test_moved_only_frames_are_read_by_the_student_while_api_off(tmp_path, monkeypatch):
    """12-18: every one of 85 "moved" frames looked at still showed the slope; a second failed gate, a stake or the API on keeps the hold."""
    from datetime import datetime, timedelta, timezone
    from snowcam.config import Registry
    con = sqlite3.connect(":memory:"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    img = tmp_path / "a.jpg"; Image.new("RGB", (64, 36)).save(img)
    g = lambda *bad: json.dumps({"metrics": {"sun_elevation": 20}, "checks": {k: {"status": "fail" if k in bad else "degraded"}
                                                                              for k in ("moved", "visibility", "stale")}})
    assert student.moved_only(g("moved"))
    assert not student.moved_only(g("moved", "visibility")) and not student.moved_only(g()) and not student.moved_only(None)
    mk = lambda cid, role="trail": Cam(id=cid, name=cid, feed="still", role=role, resort_id="r", resort_name="R", lat=40.0, lon=-105.0,
                                       tz="America/Denver", describe="A run.", url="http://x")
    ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    for cid, bad in (("moved", ("moved",)), ("foggy", ("moved", "visibility")), ("stake", ("moved",))):
        con.execute("insert into frames(cam, ts, path, gate_status, gates) values (?,?,?,?,?)", (cid, ts, str(img), "fail", g(*bad)))

    class S:
        version, backbones = "x", ["m"]
        def read_path(self, cam, path):
            return {"snow_cover": {"value": "good", "conf": 0.97}}, {"snow_cover": True}, []
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(student, "solo_reader", lambda: S())
    monkeypatch.setattr(student, "EMB_DIR", tmp_path / "emb")
    monkeypatch.setattr(cli, "_SOLO_STATE", {})
    reg = Registry(cams=[mk("moved"), mk("foggy"), mk("stake", "stake")], resorts={})
    read = lambda: [r[0] for r in con.execute("select cam from readings")]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x"); monkeypatch.setenv("SNOWCAM_API", "")
    cli.read_pending(reg, con, False, 1, 0.5, None)
    assert read() == []
    monkeypatch.setenv("SNOWCAM_API", "off")
    cli.read_pending(reg, con, False, 1, 0.5, None)
    assert read() == ["moved"]


def test_unsure_thin_cover_is_a_lean_and_keeps_its_vote():
    from snowcam import fusion, student
    assert student.CLASS_FLOOR[("snow_cover", "thin")] == 0.90
    read = lambda v, c, sure: student.fallback_fields({"snow_cover": {"value": v, "conf": c}}, {"snow_cover": sure})
    lean = read("thin", 0.85, False)
    assert lean["snow_cover"] == {"value": "thin", "conf": 0.0, "lean": 0.85}
    assert read("thin", 0.65, False) is None and read("good", 0.65, False) is None
    good, thin = (lambda c: read("good", c, True)), read("thin", 0.97, True)
    assert thin["snow_cover"]["conf"] == 0.97
    cover = lambda *r: fusion.fuse("X", [("trail", f) for f in r], []).fused["snow_cover"]
    grade = lambda v: fusion.COVER.get(v)
    assert cover(lean) is None                                        # never published as thin
    assert cover(good(0.8), lean) is None                             # it would have won the vote: say nothing
    assert grade(cover(good(0.99), lean)) == "good"                   # it would have lost it
    assert grade(cover(good(0.8), good(0.8), lean)) == "good"
    assert grade(cover(thin, lean)) == "thin"
    assert "snow_cover" not in fusion.fuse("X", [("trail", lean)], []).fused["conf"]


def test_crowds_shown_only_once_a_changed_class_is_read_twice(tmp_path):
    con = sqlite3.connect(tmp_path / "t.db")
    con.executescript(store.SCHEMA)
    cam = "lookout-pass-x"

    def read(ts, value, conf=0.9, model="student-v5-2"):
        store.insert_reading(con, 1, cam, ts, model, model, {"base_busyness": {"value": value, "conf": conf}}, "", {})
        return {"value": value, "conf": conf}

    first = read("2026-12-22T15:00:00+00:00", "light")
    assert not student.crowds_unsteady(con, cam, "2026-12-22T15:00:00+00:00", first)  # nothing before it
    b = read("2026-12-22T16:00:00+00:00", "normal")
    assert student.crowds_unsteady(con, cam, "2026-12-22T16:00:00+00:00", b)  # quiet -> normal: held
    b = read("2026-12-22T17:00:00+00:00", "normal")
    assert not student.crowds_unsteady(con, cam, "2026-12-22T17:00:00+00:00", b)  # a second read agrees
    b = read("2026-12-22T17:30:00+00:00", "light")  # normal -> quiet: held
    assert student.crowds_unsteady(con, cam, "2026-12-22T17:30:00+00:00", b)
    b = read("2026-12-22T21:00:00+00:00", "busy")  # previous read 3.5 h old: no rule
    assert not student.crowds_unsteady(con, cam, "2026-12-22T21:00:00+00:00", b)
    b = read("2026-12-22T21:30:00+00:00", "light", model="claude-haiku-5-5")  # other readers are judged by the checks
    assert not student.crowds_unsteady(con, cam, "2026-12-22T21:30:00+00:00", b)
    b = read("2026-12-22T22:00:00+00:00", "busy", conf=0.0)  # a lean is never shown anyway
    assert not student.crowds_unsteady(con, cam, "2026-12-22T22:00:00+00:00", b)
