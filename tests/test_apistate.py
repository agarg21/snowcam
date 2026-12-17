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
