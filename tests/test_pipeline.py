from datetime import datetime, timezone

from PIL import Image

from snowcam import fusion, gates, reader
from snowcam.cli import clock_lag_minutes
from snowcam.config import load_registry


def test_registry_loads_and_ids_are_unique():
    reg = load_registry()
    ids = [c.id for c in reg.cams]
    assert len(ids) == len(set(ids)) and len(reg.resorts) >= 32
    assert reg.cam("hunter-base").source_url.endswith("/snapshot/hunter1")
    # cams added without a description wait for their one-time profile before being read
    assert all(c.describe or c.resort_id not in ("hunter", "okemo", "mount-snow", "windham") for c in reg.cams)



def test_no_usable_ipcamlive_stream_paths():
    # 11-30 (cam:sunlight-9ec26189, cam:canaan-valley-ab6e523d): sNN.ipcamlive.com/streams/<id> paths
    # rotate (404) or duplicate a registered alias cam; the stable source is player/snapshot.php?alias=.
    reg = load_registry()
    assert not [c.id for c in reg.cams if c.usable and "ipcamlive.com/streams/" in (c.source_url or "")]

def test_clock_lag_handles_12h_and_24h():
    ts = "2026-11-11T09:14:20+00:00"  # 04:14 EST
    assert clock_lag_minutes("04:12", ts, "America/New_York") == 2
    assert clock_lag_minutes("16:14", ts, "America/New_York") == 720
    assert clock_lag_minutes(None, ts, "America/New_York") is None


def test_fusion_no_read_when_nothing_usable():
    st = fusion.fuse("Hunter", [], ["Base dark: sun below horizon"])
    assert st.verdict == "No read" and "sun below horizon" in st.line


def test_fusion_go_on_fresh_snow_quiet_base():
    st = fusion.fuse("Hunter", [
        ("summit", {"fresh_snow": {"value": "light", "conf": 0.8}, "visibility": {"value": "clear", "conf": 0.9}}),
        ("base", {"base_busyness": {"value": "light", "conf": 0.7}, "lifts_moving": {"value": "yes", "conf": 0.9}}),
    ], [])
    assert st.verdict == "Go"
    assert "fresh snow" in st.line and "base quiet" in st.line


def test_fusion_ignores_low_confidence_and_flags_busy():
    st = fusion.fuse("Hunter", [
        ("summit", {"fresh_snow": {"value": "heavy", "conf": 0.3}}),
        ("base", {"base_busyness": {"value": "packed", "conf": 0.8}}),
    ], [])
    assert st.verdict == "Busy" and "fresh snow" not in st.line


def test_fusion_stake_reading():
    st = fusion.fuse("Okemo", [("stake", {"stake_new_snow": {"value": "none", "conf": 0.9},
                                          "stake_inches": {"value": 0, "conf": 0.9}})], [])
    assert st.fused["stake_inches"] == 0


def test_request_has_role_fields_and_forced_tool():
    reg = load_registry()
    im = Image.new("RGB", (1920, 1080), "white")
    req = reader.build_request(reg.cam("okemo-stake"), [im], "04:14 AM local time", None, None, "claude-haiku-5-5")
    props = req["tools"][0]["input_schema"]["properties"]
    assert {"stake_new_snow", "stake_inches", "clock_time", "evidence"} <= set(props)
    assert req["tool_choice"] == {"type": "tool", "name": "record_reading"}
    assert req["messages"][0]["content"][1]["type"] == "image"  # images before instructions


def test_dark_gate_fails_at_night_unless_night_ok():
    reg = load_registry()
    night = datetime(2026, 11, 11, 9, 0, tzinfo=timezone.utc)  # 4am ET
    im = Image.new("RGB", (640, 360), (120, 120, 120))
    h = gates.phash(im)
    assert gates.run_gates(reg.cam("hunter-base"), im, night, h, [], []).checks["dark"].status == "fail"
    assert gates.run_gates(reg.cam("okemo-stake"), im, night, h, [], []).checks["dark"].status == "pass"


def test_stale_gate_in_daylight():
    reg = load_registry()
    noon = datetime(2026, 11, 11, 17, 0, tzinfo=timezone.utc)
    im = Image.effect_noise((640, 360), 60).convert("RGB")
    h = gates.phash(im)
    res = gates.run_gates(reg.cam("hunter-base"), im, noon, h, [h, h], [])
    assert res.checks["stale"].status == "fail"


def test_fusion_thin_cover_on_bare_slopes_without_lift_motion():
    st = fusion.fuse("Okemo", [
        ("summit", {"snow_cover": {"value": "bare", "conf": 0.95}, "fresh_snow": {"value": "none", "conf": 0.9},
                    "lifts_moving": {"value": "unknown", "conf": 0.2}}),
    ], [])
    assert st.verdict == "Thin cover" and "thin cover" in st.line


def test_view_shift_ignores_scene_change_but_catches_pan():
    import numpy as np
    from PIL import Image, ImageEnhance
    from snowcam.gates import _view_shift, MOVED_FRAC
    rng = np.random.default_rng(0)
    base = (rng.random((90, 160)) > 0.5).astype("uint8") * 255
    ref = Image.fromarray(np.kron(base, np.ones((8, 8), dtype="uint8"))).convert("RGB")
    w, h = ref.size
    relit = ImageEnhance.Brightness(ref).enhance(0.7)          # same view, different light
    assert _view_shift(relit, ref) < MOVED_FRAC
    panned = ref.crop((int(w * 0.15), 0, w, h)).resize((w, h))  # camera panned and zoomed
    assert _view_shift(panned, ref) > MOVED_FRAC


def test_stake_only_gives_snow_line_but_no_verdict():
    from snowcam.fusion import fuse
    st = fuse("Okemo", [("stake", {"stake_new_snow": {"value": "light", "conf": 0.8},
                                   "precip_now": {"value": "none", "conf": 0.8}})], [])
    assert st.verdict == "No read"
    assert "fresh snow" in st.line and "snow stake only" in st.line


def test_feed_hides_unpublished_resorts_and_never_leaks_paths(tmp_path):
    import sqlite3, json
    from datetime import datetime, timezone
    from snowcam import store, feed
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ts = "2026-11-15T15:00:00+00:00"
    con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                ("okemo-summit", ts, "/secret/frame.jpg", "0", "pass", "{}"))
    con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (1,?,?,?,?,?,?,?)",
                ("okemo-summit", ts, "m", "v", json.dumps({"fresh_snow": {"value": "heavy", "conf": 0.9}}), "", "{}"))
    con.execute("insert into resort_state(resort, ts, verdict, line, fused) values (?,?,?,?,?)",
                ("okemo", ts, "Go", "Okemo: fresh snow.", json.dumps({"fresh_snow": "heavy", "stake_inches": None})))
    now = datetime(2026, 11, 15, 15, 10, tzinfo=timezone.utc)
    hidden = feed.build(reg, con, now=now)["resorts"]["okemo"]
    assert hidden["status"] == "No read" and hidden["fields"] == {}
    # DR2 (family-tripwise 11-29): location comes from registry.yaml for every resort, published or not.
    assert hidden["state"] == "VT" and isinstance(hidden["lat"], float) and isinstance(hidden["lon"], float)
    assert hidden["tz"] == "America/New_York"
    reg.resorts["okemo"]["publish"] = True
    shown = feed.build(reg, con, now=now)
    assert shown["resorts"]["okemo"]["label"] == "Looks good"
    assert shown["resorts"]["okemo"]["status"] == "Looks good"
    assert shown["resorts"]["okemo"]["fields"] == {"fresh_snow": {"value": "heavy", "conf": None}}
    assert "/secret/" not in json.dumps(shown)


def test_stake_snow_alone_never_gives_go():
    # Nov 15 morning: stake read "heavy" while slope cams showed a dusting on patchy cover.
    st = fusion.fuse("Okemo", [
        ("stake", {"stake_new_snow": {"value": "heavy", "conf": 0.8}}),
        ("trail", {"fresh_snow": {"value": "dusting", "conf": 0.7}, "snow_cover": {"value": "patchy", "conf": 0.8}}),
        ("base", {"fresh_snow": {"value": "none", "conf": 0.9}, "snow_cover": {"value": "bare", "conf": 0.9},
                  "base_busyness": {"value": "empty", "conf": 0.8}}),
    ], [])
    assert st.verdict == "Thin cover"


def test_verify_compare_and_publish_gate(tmp_path):
    import sqlite3, json
    from snowcam import verify, store
    first = {"fresh_snow": {"value": "light", "conf": 0.8}, "snow_cover": {"value": "patchy", "conf": 0.9},
             "base_busyness": {"value": "light", "conf": 0.7}, "visibility": {"value": "fog", "conf": 0.4},
             "stake_inches": {"value": 4.5, "conf": 0.8}}
    check = {"fresh_snow": {"value": "none", "conf": 0.7}, "snow_cover": {"value": "patchy", "conf": 0.8},
             "base_busyness": {"value": "empty", "conf": 0.6}, "stake_inches": {"value": 4.0, "conf": 0.7}}
    c = verify.compare(first, check)
    assert c["snow_cover"] is True and c["base_busyness"] is True   # light ~ empty: both "quiet"
    assert c["fresh_snow"] is False and "visibility" not in c       # low-confidence fields are not judged
    assert c["stake_inches"] == 0.5 and verify.false_fresh(first, check)
    con = sqlite3.connect(tmp_path / "v.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    good = json.dumps({"compare": {"snow_cover": True, "stake_inches": 0.5}, "false_fresh": False})
    for i in range(100):
        con.execute("insert into verifications(reading_id, resort, ts, phase, tiebreak) values (?,?,?,?,?)",
                    (i, "okemo", f"2026-11-{15 + i % 3}T15:00:00", "initial", good))
    ev = verify.evaluate(con, "okemo")
    assert ev["ready"] and ev["fields_ok"] == ["snow_cover", "stake_inches"]
    con.execute("insert into verifications(reading_id, resort, ts, phase, tiebreak) values (?,?,?,?,?)",
                (999, "okemo", "2026-11-18T15:00:00", "spot", json.dumps({"compare": {}, "false_fresh": True})))
    assert verify.spot_ok(con, "okemo", ["snow_cover"])[0] is False
    # 12-19: back on the pages, only spot checks since it was taken off count, at the same bar
    verify.mark_unpublished(con, "okemo", "2026-11-20T00:00:00")
    assert verify.spot_ok(con, "okemo", ["snow_cover"])[0] is True
    for i in range(20):
        con.execute("insert into verifications(reading_id, resort, ts, phase, tiebreak) values (?,?,?,?,?)",
                    (2000 + i, "okemo", "2026-11-25T15:00:00", "spot", json.dumps({"compare": {"snow_cover": i > 3}, "false_fresh": False})))
    assert verify.spot_ok(con, "okemo", ["snow_cover"]) == (False, "snow_cover agreement 80% over the last 20 checks")


def test_cover_and_busyness_use_public_grades_in_check_and_feed(tmp_path):
    import sqlite3, json
    from datetime import datetime, timezone
    from snowcam import store, feed, verify
    from snowcam.config import load_registry
    # Neighbouring raw grades agree on the public scale; different grades still disagree.
    f = lambda v: {"value": v, "conf": 0.9}
    assert verify.compare({"snow_cover": f("full")}, {"snow_cover": f("mostly")})["snow_cover"] is True
    assert verify.compare({"snow_cover": f("mostly")}, {"snow_cover": f("patchy")})["snow_cover"] is False
    assert verify.compare({"snow_cover": f("patchy")}, {"snow_cover": f("bare")})["snow_cover"] is True
    assert verify.compare({"base_busyness": f("empty")}, {"base_busyness": f("light")})["base_busyness"] is True

    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    verify.ensure(con)
    ts = "2026-11-15T15:00:00+00:00"
    con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                ("okemo-summit", ts, "x", "0", "pass", "{}"))
    con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (1,?,?,?,?,?,?,?)",
                ("okemo-summit", ts, "m", "v", "{}", "", "{}"))
    st = fusion.fuse("Okemo", [("summit", {"snow_cover": f("patchy"), "fresh_snow": f("heavy"),
                                           "precip_now": f("snow"), "lift_line": f("long")})], [])
    assert st.verdict == "Thin cover" and "thin cover" in st.line
    con.execute("insert into resort_state(resort, ts, verdict, line, fused) values (?,?,?,?,?)",
                ("okemo", ts, st.verdict, st.line, json.dumps(st.fused)))
    # Published with only snow_cover and precip_now passed: lift_line and fresh snow stay out of the line.
    con.execute("insert into publish_state(resort, publish, fields, summary, changed) values (?,?,?,?,?)",
                ("okemo", 1, json.dumps(["snow_cover", "precip_now"]), "{}", ts))
    out = feed.build(reg, con, now=datetime(2026, 11, 15, 15, 10, tzinfo=timezone.utc))["resorts"]["okemo"]
    assert out["fields"] == {"snow_cover": {"value": "thin", "conf": 0.9},
                             "falling_snow": {"value": "yes", "conf": 0.9}}
    assert out["status"] == "Thin cover" and "lift line" not in out["line"] and "fresh" not in out["line"]


def test_rescore_updates_stored_checks(tmp_path):
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    verify.ensure(con)
    f = lambda v: {"value": v, "conf": 0.9}
    con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (1,'c','t','m','v',?,'','{}')",
                (json.dumps({"snow_cover": f("full")}),))
    con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                "values (1,'c','okemo','2026-11-15T15:00:00+00:00','initial','m',?,?,'t')",
                (json.dumps({"snow_cover": f("mostly")}), json.dumps({"compare": {"snow_cover": False}, "false_fresh": False})))
    assert verify.rescore(con) == 1 and verify.rescore(con) == 0
    assert verify.evaluate(con, "okemo")["detail"]["snow_cover"]["agreement"] == 1.0


def test_reader_normalizes_fields_missing_conf():
    from snowcam.reader import normalize
    out = normalize({"fresh_snow": {"value": "light"}, "visibility": {"value": "clear", "conf": "0.9"},
                     "snowmaking": "on", "snow_cover_note": "x", "conf": 0.7})
    assert out["fresh_snow"]["conf"] == 0.0 and out["visibility"]["conf"] == 0.9
    assert out["snowmaking"] == {"value": "on", "conf": 0.0}
    assert "snow_cover_note" not in out and "conf" not in out


def test_broken_reply_values_are_not_answers():
    from snowcam.reader import normalize
    from snowcam.verify import compare
    out = normalize({"snow_cover": {"value": '<parameter name="value">patchy', "conf": 0.0},
                     "visibility": {"value": '{"value": "hazy", "conf": 0.7}', "conf": 0.7},
                     "fresh_snow": {"value": "none", "conf": 0.8}})
    assert out["snow_cover"]["value"] is None and out["snow_cover"]["conf"] == 0.0
    assert out["visibility"]["value"] is None and out["visibility"]["conf"] == 0.0
    assert out["fresh_snow"] == {"value": "none", "conf": 0.8}
    first = {"snow_cover": {"value": "patchy", "conf": 0.8}, "visibility": {"value": "clear", "conf": 0.8},
             "fresh_snow": {"value": "none", "conf": 0.8}}
    # a stored broken check (as saved before this fix) leaves those fields unscored; 'unknown' still counts
    check = {"snow_cover": {"value": '<parameter name="value">patchy', "conf": 0.0},
             "visibility": {"value": "unknown", "conf": 0.4}, "fresh_snow": {"value": "none", "conf": 0.7}}
    assert compare(first, check) == {"snow_cover": None, "visibility": False, "fresh_snow": True}
    # the public grade a student read stores is a known value
    assert compare({"snow_cover": {"value": "thin", "conf": 0.8}}, {"snow_cover": {"value": "patchy", "conf": 0.7}}) == {"snow_cover": True}


def test_early_release_rules(tmp_path):
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    def add(resort, day, cmp):
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (null,'c',?,?,'initial','m','{}',?,'t')", (resort, f"2026-11-{day}T15:00:00+00:00",
                                                                       json.dumps({"compare": cmp, "false_fresh": False})))
    for i in range(20):  # 20 checks over 2 days, cover agrees 19/20 (95%), precip all agree
        add("a", 15 + i % 2, {"snow_cover": i != 0, "precip_now": True})
        add("b", 15 + i % 2, {"precip_now": True})  # weather only: never publishes
        add("c", 15, {"snow_cover": True})           # one day only
    assert verify.evaluate(con, "a")["ready"] and verify.evaluate(con, "a")["fields_ok"] == ["precip_now", "snow_cover"]
    assert not verify.evaluate(con, "b")["ready"]
    assert not verify.evaluate(con, "c")["ready"]
    for i in range(3):  # cover slips to 17/23 = 74%: new fields need 90%, published ones 85%
        add("a", 16, {"snow_cover": False})
    assert "snow_cover" not in verify.evaluate(con, "a", keep={"snow_cover"})["fields_ok"]


def _rowdict(**kw):
    return kw


def test_skip_reason_same_dark_blurry():
    import json
    from snowcam import cli
    from snowcam.config import load_registry
    cam = load_registry().cam("okemo-summit")
    g = lambda **m: json.dumps({"metrics": m})
    prev = {"phash": "ffff0000ffff0000", "read_ts": "2026-11-24T15:00:00+00:00"}
    row = lambda gates, ph="ffff0000ffff0001", ts="2026-11-24T16:00:00+00:00": {"gates": gates, "phash": ph, "ts": ts}
    ref = {"sharpness": 500.0}
    assert cli.skip_reason(cam, row(g(brightness=120, sharpness=400)), prev, ref)[0] == "same"
    # older than 3 hours: read again even if identical
    assert cli.skip_reason(cam, row(g(brightness=120, sharpness=400), ts="2026-11-24T18:30:00+00:00"), prev, ref)[0] is None
    # a changed scene is read
    assert cli.skip_reason(cam, row(g(brightness=120, sharpness=400), ph="0000ffff0000ffff"), prev, ref)[0] is None
    assert cli.skip_reason(cam, row(g(brightness=20)), None, ref)[0] == "dark"
    assert cli.skip_reason(cam, row(g(brightness=120, sharpness=30, edge_ratio=0.3)), None, ref)[0] == "blurry"
    # low sharpness alone (flat light, haze) is still read
    assert cli.skip_reason(cam, row(g(brightness=120, sharpness=30, edge_ratio=0.7)), None, ref)[0] is None


def test_cam_blocks_drop_a_disagreeing_cam_field(tmp_path):
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    def add(cam, day, cmp):
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (null,?,'h',?,'initial','m','{}',?,'t')", (cam, f"2026-11-{day}T15:00:00+00:00",
                                                                       json.dumps({"compare": cmp, "false_fresh": False})))
    for i in range(20):
        add("h-lake", 15 + i % 2, {"snow_cover": i < 4})   # a lake view: readers split on cover
        add("h-slope", 15 + i % 2, {"snow_cover": True})
    assert verify.cam_blocks(con) == {"h-lake": {"snow_cover"}}
    ev = verify.evaluate(con, "h")
    assert ev["detail"]["snow_cover"] == {"n": 20, "agreement": 1.0} and ev["ready"]


def test_archive_part_and_merge(tmp_path, monkeypatch):
    import sqlite3, json, zipfile
    import numpy as np
    from PIL import Image
    from snowcam import store, verify, archive
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    img = tmp_path / "f.jpg"; Image.new("RGB", (1920, 1080), (200, 210, 220)).save(img)
    for i, (ts, sun) in enumerate([("2026-11-24T15:00:00+00:00", 20), ("2026-11-25T03:00:00+00:00", -40)], 1):
        con.execute("insert into frames(id, cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?,?)",
                    (i, "okemo-summit", ts, str(img), "0", "pass", json.dumps({"status": "pass", "metrics": {"sun_elevation": sun}})))
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (?,?,?,?,?,?,?,?,?)",
                    (i, i, "okemo-summit", ts, "claude-haiku-5-5", "v0.3",
                     json.dumps({"snow_cover": {"value": "patchy", "conf": 0.8}}), "", "{}"))
    con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) values "
                "(1,'okemo-summit','okemo','2026-11-24T15:00:00+00:00','initial','claude-sonnet-5-5',?,?,'t')",
                (json.dumps({"snow_cover": {"value": "bare", "conf": 0.7}}), json.dumps({"compare": {"snow_cover": True}, "false_fresh": False})))
    monkeypatch.setattr(archive, "EMB_DIR", tmp_path / "emb")
    (tmp_path / "emb").mkdir()
    np.savez(tmp_path / "emb" / "1.npz", backbones=np.array(["x"]), enc0=np.zeros(4, np.float16))  # student's
    parts = archive.build_part(reg, con, "2026-11-24T00:00:00+00:00", tmp_path / "out", "a")
    assert [p.name for p in parts] == ["snowcam-2026-11-24-part-a.zip"]  # the night frame is left out
    with zipfile.ZipFile(parts[0]) as z:
        names = sorted(n for n in z.namelist() if not n.endswith(".emb.npz"))
        assert "okemo/okemo-summit/2026-11-24T150000Z.emb.npz" in z.namelist()
        assert names == ["okemo/okemo-summit/2026-11-24T150000Z.jpg", "okemo/okemo-summit/2026-11-24T150000Z.json"]
        lab = json.loads(z.read(names[1]))
        assert lab["teacher"]["fields"]["snow_cover"] == {"value": "patchy", "conf": 0.8}
        assert lab["check"]["fields"]["snow_cover"]["value"] == "bare" and lab["check"]["agrees"] == {"snow_cover": True}
        from io import BytesIO
        assert Image.open(BytesIO(z.read(names[0]))).size == (640, 360)
    out = tmp_path / "snowcam-2026-11-24.zip"
    assert archive.merge(parts + parts, out) == 1
    with zipfile.ZipFile(out) as z:
        assert "manifest.csv" in z.namelist() and "patchy" in z.read("manifest.csv").decode()


def test_requests_use_768_px_and_prompt_cache():
    import base64, io
    from PIL import Image
    from snowcam import reader, verify
    from snowcam.config import load_registry
    reg = load_registry()
    im = Image.new("RGB", (1920, 1080), (180, 190, 200))
    def widths(req):
        out = []
        for b in req["messages"][0]["content"]:
            if b["type"] == "image":
                out.append(Image.open(io.BytesIO(base64.b64decode(b["source"]["data"]))).width)
        return out
    summit = reg.cam("okemo-summit")
    req = reader.build_request(summit, [im], "10:00", im, (im, "09:00"), reader.DEFAULT_MODEL)
    assert widths(req) == [768, 768, 768]
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert req["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    stake = reg.cam("okemo-stake")
    sreq = reader.build_request(stake, [im], "10:00", im, None, reader.ESCALATE_MODEL)
    w = widths(sreq)
    assert w[0] == 1092 and w[-1] == 1092  # stakes keep full detail; the close-up stays native
    vreq = verify.build_request(summit, im, im, verify.INITIAL_MODEL)
    assert widths(vreq) == [1092, 1092] and vreq["system"][0]["cache_control"]


def test_stake_due_morning_plus_snowfall(tmp_path):
    import sqlite3, json
    from datetime import datetime, timezone
    from snowcam import store, cli
    from snowcam.config import load_registry
    reg = load_registry()
    cli._REG = reg
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    cam = reg.cam("okemo-stake")  # America/New_York
    from datetime import timedelta
    at = lambda h, m=17: datetime(2026, 11, 27, 5, m, tzinfo=timezone.utc) + timedelta(hours=h)  # h is Eastern
    prev = lambda h: {"read_ts": at(h).isoformat()}
    assert cli.stake_due(con, cam, None, at(7)) == (True, "morning")
    assert cli.stake_due(con, cam, prev(7), at(9))[0] is False          # morning done
    assert cli.stake_due(con, cam, prev(7), at(13))[0] is False         # no afternoon slot (12-03 cost)
    assert cli.stake_due(con, cam, prev(7), at(19))[0] is False         # evening: only if snowing
    # another Okemo cam saw snow falling within 2 hours -> every 6 hours, any time of day
    con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (1,'okemo-summit',?,?,?,?,?,?)",
                (at(18, 30).isoformat(), "m", "v", json.dumps({"precip_now": {"value": "snow", "conf": 0.9}}), "", "{}"))
    assert cli.stake_due(con, cam, prev(7), at(19)) == (True, "snow falling")
    assert cli.stake_due(con, cam, prev(15), at(19))[0] is False        # read under 6 h ago


def test_flat_stake_answer_and_legacy_text():
    from snowcam.reader import normalize
    out = normalize({"stake_inches": 3, "stake_inches_conf": 0.8, "precip_now": {"value": "none", "conf": 0.9}})
    assert out["stake_inches"] == {"value": 3.0, "conf": 0.8}
    out = normalize({"stake_inches": '<parameter name="value">2', "stake_inches_conf": 0.7})
    assert out["stake_inches"] == {"value": 2.0, "conf": 0.7}
    out = normalize({"stake_inches": None, "stake_inches_conf": 0.9})
    assert out["stake_inches"] == {"value": None, "conf": 0.9}
    out = normalize({"stake_inches": "lots", "stake_inches_conf": 0.9})
    assert out["stake_inches"]["conf"] == 0.0   # unreadable text never counts
    assert normalize({"stake_inches": "0"})["stake_inches"]["conf"] == 0.0  # old shape: no confidence


def test_stake_gate_shadow(tmp_path):
    import sqlite3
    import numpy as np
    from PIL import Image, ImageDraw
    from snowcam import stakegate
    con = sqlite3.connect(tmp_path / "t.db")
    stakegate.ensure(con)
    def board(snow: int, seed: int):
        rng = np.random.default_rng(seed)
        im = Image.new("L", (640, 360), 90)
        d = ImageDraw.Draw(im)
        d.rectangle([340, 40, 380, 320], fill=235)          # ruler
        for y in range(60, 320, 8):
            d.rectangle([350, y, 370, y + 3], fill=20)       # marks
        if snow:
            d.rectangle([300, 320 - snow, 430, 340], fill=250)  # snow over the lower ruler
        a = np.clip(np.asarray(im, dtype=np.float32) + rng.normal(0, 4, (360, 640)), 0, 255).astype("uint8")
        p = tmp_path / f"b{snow}_{seed}.jpg"
        Image.fromarray(a).convert("RGB").save(p)
        return str(p)
    cam = "okemo-stake"
    for i in range(3):  # Sonnet reads 0 in. confidently -> references
        stakegate.record(con, cam, f"t{i}", i, i, board(0, i), False, {"stake_inches": {"value": 0, "conf": 0.9}})
    s_clean, tau = stakegate.score(con, cam, board(0, 9), False)
    s_snow, _ = stakegate.score(con, cam, board(120, 9), False)
    assert s_clean >= tau > s_snow
    stakegate.record(con, cam, "t9", 9, 9, board(120, 9), False, {"stake_inches": {"value": 5, "conf": 0.8}})
    assert con.execute("select clean from stake_gate_log where ts='t9'").fetchone()[0] == 0
    assert con.execute("select count(*) from stake_refs").fetchone()[0] == 3  # snow frames never become references
    assert stakegate.SKIP is False
    # change gate (shadow): the score against the previous read's board is logged with its value
    stakegate.record(con, cam, "t10", 10, 10, board(120, 10), False, {"stake_inches": {"value": "5", "conf": 0.8}})
    ch, prev = con.execute("select change_score, prev_inches from stake_gate_log where ts='t10'").fetchone()
    assert ch >= stakegate.CHANGE_TAU and prev == 5
    stakegate.record(con, cam, "t11", 11, 11, board(0, 11), False, {"stake_inches": {"value": 0, "conf": 0.9}})
    assert con.execute("select change_score from stake_gate_log where ts='t11'").fetchone()[0] < stakegate.CHANGE_TAU
    assert "change gate (shadow" in stakegate.report(con)
    # line gate (shadow): snow line height against the clean daylight boards, logged with the previous one
    lh = dict(con.execute("select ts, line_height from stake_gate_log where ts in ('t9','t10','t11')").fetchall())
    assert lh["t9"] > 0.2 and abs(lh["t10"] - lh["t9"]) < 0.05 and lh["t11"] < 0.05
    assert con.execute("select prev_line_height from stake_gate_log where ts='t10'").fetchone()[0] == lh["t9"]
    assert con.execute("select count(*) from stake_line_refs").fetchone()[0] == 4
    stakegate.record(con, cam, "n1", 12, 12, board(0, 12), True, {"stake_inches": {"value": 0, "conf": 0.9}})
    assert con.execute("select line_height from stake_gate_log where ts='n1'").fetchone()[0] is None  # night
    assert "line gate (shadow" in stakegate.report(con)


def test_spot_triage_only_tiebreaks_confident_published_contradictions():
    from snowcam import verify
    f = lambda v, c=0.9: {"value": v, "conf": c}
    first = {"snowmaking": f("on"), "snow_cover": f("full"), "precip_now": f("none"), "fresh_snow": f("none")}
    # checker unsure on snowmaking: no tie-break, left unscored
    need, scored = verify.spot_triage(first, {"snowmaking": f("unknown", 0.3), "snow_cover": f("mostly"),
                                             "precip_now": f("none"), "fresh_snow": f("none")}, {"snowmaking", "snow_cover"})
    assert not need and scored["snowmaking"] is None and scored["snow_cover"] is True
    # confident contradiction of an unpublished field: no tie-break, unscored
    need, scored = verify.spot_triage(first, {"snowmaking": f("off"), "snow_cover": f("full")}, {"snow_cover"})
    assert not need and scored["snowmaking"] is None
    # confident contradiction of a published field: tie-break
    need, _ = verify.spot_triage(first, {"snowmaking": f("off"), "snow_cover": f("full")}, {"snowmaking"})
    assert need
    # a false fresh-snow read always gets a tie-break
    need, _ = verify.spot_triage({"fresh_snow": f("heavy")}, {"fresh_snow": f("none")}, set())
    assert need


def test_reference_refresh_for_a_cam_with_a_new_fixed_view(tmp_path, monkeypatch):
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "ref.jpg"; ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    cam = reg.cams[0].id
    con.execute("insert into cam_profiles(cam, profile, model, created) values (?,?,?,?)", (cam, "{}", "m", "t"))
    def frame(i, moved):
        p = tmp_path / f"f{i}.jpg"; p.write_bytes(b"x")
        g = {"metrics": {"sun_elevation": 30}, "checks": {"dark": {"status": "pass"},
                                                          "moved": {"status": "fail" if moved else "pass"}}}
        ts = (cli.now_utc() - timedelta(hours=10 - i)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam, ts, str(p), "0", "fail" if moved else "pass", json.dumps(g)))
        return str(p)
    for i in range(5):
        frame(i, True)
    cli.reference_refresh(reg, con)
    assert done == []                    # too few frames yet
    last = frame(5, True)
    cli.reference_refresh(reg, con)
    assert done == [(cam, last)]
    assert con.execute("select count(*) from cam_profiles where cam=?", (cam,)).fetchone()[0] == 0


def test_reference_refresh_ignores_stale_repeats_of_a_moved_frame(tmp_path, monkeypatch):
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "ref.jpg"; ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    cam = reg.cams[0].id
    def frame(i, other=None):
        p = tmp_path / f"f{i}.jpg"; p.write_bytes(b"x")
        checks = {"dark": {"status": "pass"}, "moved": {"status": "fail"}}
        if other:
            checks[other] = {"status": "fail"}
        g = {"metrics": {"sun_elevation": 30}, "checks": checks}
        ts = (cli.now_utc() - timedelta(hours=10 - i)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam, ts, str(p), "0", "fail", json.dumps(g)))
        return str(p)
    for i in range(5):
        frame(i)
    frame(5, other="visibility")         # fog among the last 3 still holds the reset
    cli.reference_refresh(reg, con)
    assert done == []
    frame(6, other="stale")              # a stale repeat of a moved frame does not
    frame(7, other="stale")
    con.execute("delete from frames where gates like '%visibility%'")
    cli.reference_refresh(reg, con)
    assert done and done[0][0] == cam


def test_reference_refresh_low_sun_and_short_winter_days(tmp_path, monkeypatch):
    # 12-08: Windham has ~5 frames above 10 deg a day in December and Alyeska's sun never reaches 10 deg;
    # a re-aimed cam must still reset (30 h window, floor capped at the day's sun peak less 2).
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli, gates
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "ref.jpg"; ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    cam = next(c for c in reg.cams if c.id == "alyeska-roundshot")
    reg.cams = [cam]
    monkeypatch.setattr(gates, "daylight_floor", lambda c, when, want: 4.6)
    def frame(hours_ago, sun):
        p = tmp_path / f"f{hours_ago}.jpg"; p.write_bytes(b"x")
        g = {"metrics": {"sun_elevation": sun}, "checks": {"moved": {"status": "fail"}}}
        ts = (cli.now_utc() - timedelta(hours=hours_ago)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam.id, ts, str(p), "0", "fail", json.dumps(g)))
        return str(p)
    for h in (28, 27, 26, 25):            # yesterday, sun 5-6 deg (more than 24 h ago)
        frame(h, 5.5)
    frame(12, -20)                        # night frames don't count
    frame(3, 5.0)
    cli.reference_refresh(reg, con)
    assert done == []                     # 5 low-sun daylight frames: not yet
    last = frame(2, 6.0)
    cli.reference_refresh(reg, con)
    assert done == [(cam.id, last)]


def test_reference_refresh_when_the_reference_no_longer_matches(tmp_path, monkeypatch):
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli, apistate
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "ref.jpg"; ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    cam = reg.cams[0].id
    con.execute("insert into cam_profiles(cam, profile, model, created) values (?,?,?,?)", (cam, "{}", "m", "t"))
    def frame(i, vis="pass", note="could not match features to reference"):
        p = tmp_path / f"f{i}.jpg"; p.write_bytes(b"x")
        g = {"metrics": {"sun_elevation": 30}, "checks": {"dark": {"status": "pass"}, "visibility": {"status": vis},
                                                          "moved": {"status": "degraded", "note": note}}}
        ts = (cli.now_utc() - timedelta(hours=10 - i)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam, ts, str(p), "0", "degraded", json.dumps(g)))
        return str(p)
    for i in range(5):
        frame(i)
    frame(5, vis="fail")                  # foggy frames don't count as clear
    monkeypatch.setattr(apistate, "off", lambda con: (False, ""))
    cli.reference_refresh(reg, con)
    assert done == []                    # 5 clear frames, and the latest frame is not clear
    last = frame(6)
    monkeypatch.setattr(apistate, "off", lambda con: (True, "no credits"))
    cli.reference_refresh(reg, con)
    assert done == []                    # held while the API is off: the profile could not be redone
    monkeypatch.setattr(apistate, "off", lambda con: (False, ""))
    cli.reference_refresh(reg, con)
    assert done == [(cam, last)]
    assert con.execute("select count(*) from cam_profiles where cam=?", (cam,)).fetchone()[0] == 0


def test_reference_refresh_counts_only_frames_since_the_reset(tmp_path, monkeypatch):
    # 12-08: Taos base reset at 17:19Z and lost the match again by 19:18Z; frames gated against the old
    # reference must not make it reset (and clear its profile) again every pass.
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli, apistate
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "refs" / "clear.jpg"; ref.parent.mkdir(); ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    monkeypatch.setattr(apistate, "off", lambda con: (False, ""))
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    cam = reg.cams[0].id
    def frame(i, note="could not match features to reference", moved="degraded"):
        p = tmp_path / f"f{i}.jpg"; p.write_bytes(b"x")
        g = {"metrics": {"sun_elevation": 30}, "checks": {"dark": {"status": "pass"}, "visibility": {"status": "pass"},
                                                          "moved": {"status": moved, "note": note}}}
        ts = (cli.now_utc() - timedelta(hours=10 - i)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam, ts, str(p), "0", moved, json.dumps(g)))
    for i in range(8):
        frame(i)                          # unmatched against the old reference
    set_at = (cli.now_utc() - timedelta(hours=1.5)).isoformat()
    (ref.parent / "metrics.json").write_text(json.dumps({"edges": 50.0, "set_at": set_at}))
    frame(9)                              # the new reference is lost again an hour later
    cli.reference_refresh(reg, con)
    assert done == []
    for i in range(8):
        con.execute("update frames set gates=replace(gates, '\"degraded\"', '\"fail\"') where cam=?", (cam,))
    cli.reference_refresh(reg, con)
    assert done == []                     # same for the moved rule
    (ref.parent / "metrics.json").write_text(json.dumps({"edges": 50.0}))
    cli.reference_refresh(reg, con)
    assert done and done[0][0] == cam     # a reference without set_at keeps the whole window
    # 12-19: a reference the matcher loses again is not replaced within a week
    for days, want in ((6, 0), (8, 1)):
        done.clear()
        con.execute("update frames set gates=replace(gates, '\"fail\"', '\"degraded\"') where cam=?", (cam,))
        (ref.parent / "metrics.json").write_text(json.dumps({"edges": 50.0, "set_at": (cli.now_utc() - timedelta(days=days)).isoformat()}))
        cli.reference_refresh(reg, con)
        assert len(done) == want


def test_set_reference_records_when(tmp_path, monkeypatch):
    import json
    from PIL import Image
    from snowcam import store, cli
    dst = tmp_path / "r" / "clear.jpg"
    monkeypatch.setattr(store, "reference_path", lambda cam_id: dst)
    src = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), (120, 130, 140)).save(src)
    cli.set_reference("x", str(src))
    m = json.loads((dst.parent / "metrics.json").read_text())
    assert m["set_at"] <= cli.now_utc().isoformat() and "edges" in m


def test_wilson_and_early_finish(tmp_path):
    import sqlite3, json
    from snowcam import store, verify
    assert round(verify.wilson_lb(40, 40), 3) == 0.937
    assert verify.wilson_lb(38, 40) >= verify.EARLY_LB > verify.wilson_lb(36, 40)
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    def add(i, ok):
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (null,'c','r',?,'initial','m','{}',?,'t')",
                    (f"2026-11-{15 + i % 3}T15:00:00+00:00", json.dumps({"compare": {"snow_cover": ok}, "false_fresh": False})))
    for i in range(39):
        add(i, True)
    assert not verify.early_done(con, "r", ["snow_cover"])       # 39 checks: not yet
    add(39, False)
    assert verify.early_done(con, "r", ["snow_cover"])           # 39/40
    for i in range(3):
        add(40 + i, False)
    assert not verify.early_done(con, "r", ["snow_cover"])       # 39/43: lower bound below 85%
    assert not verify.early_done(con, "r", ["stake_inches"])     # stakes always run the full check


def test_batch_submit_and_collect(tmp_path, monkeypatch):
    import sqlite3, sys, types
    from types import SimpleNamespace as NS
    from snowcam import store, verify, reader
    from snowcam.config import load_registry
    cam = load_registry().cam("okemo-summit")
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    sent = {}
    msg = NS(stop_reason="tool_use", usage=NS(model_dump=lambda: {"input_tokens": 2000, "output_tokens": 300}),
             content=[NS(type="tool_use", input={"snow_cover": {"value": "full", "conf": 0.9}, "evidence": "x"})])
    class Batches:
        def create(self, requests):
            sent["reqs"] = requests
            return NS(id="b1")
        def retrieve(self, bid):
            return NS(processing_status="ended")
        def results(self, bid):
            return [NS(custom_id=r["custom_id"], result=NS(type="succeeded", message=msg)) for r in sent["reqs"]]
    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda: NS(messages=NS(batches=Batches()))
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    row = {"id": 7, "ts": "2026-11-27T15:00:00+00:00"}
    req = {"model": verify.INITIAL_MODEL, "max_tokens": 600, "messages": []}
    assert verify.submit_batch(con, [(row, cam, "initial", req)]) == "b1"
    assert sent["reqs"][0]["custom_id"] == "r7-initial" and sent["reqs"][0]["params"]["tool_choice"] == {"type": "auto"}
    assert verify.pending_count(con, "okemo") == 1
    reader.CALLS.clear()
    out = verify.collect_batches(con)
    assert len(out) == 1 and out[0][1]["snow_cover"]["value"] == "full" and out[0][2] is None
    assert verify.pending_count(con, "okemo") == 0
    assert reader.CALLS[0][1] == "check-batch" and abs(reader.CALLS[0][-1] - 0.5 * reader.price(verify.INITIAL_MODEL, {"input_tokens": 2000, "output_tokens": 300})) < 1e-9
    reader.CALLS.clear()


def test_student_report_scores_against_random_sonnet_checks(tmp_path):
    import sqlite3, json
    from snowcam import store, verify, student
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con); con.executescript(student.SCHEMA)
    f = lambda v, c=0.9: {"value": v, "conf": c}
    for i, (stu, haiku, gold) in enumerate([("thin", "full", "patchy"), ("good", "full", "mostly"), ("good", "patchy", "full")]):
        ts = "2099-01-01T15:00:00+00:00"
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (?,?,?,?,?,?,?,?,?)",
                    (i, i, "c", ts, "h", "v", json.dumps({"snow_cover": f(haiku)}), "", "{}"))
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) values (?,?,?,?,?,?,?,?,?)",
                    (i, "c", "r", ts, "initial", "claude-sonnet-5-5", json.dumps({"snow_cover": f(gold)}), "{}", "t"))
        con.execute("insert into student_preds(reading_id, frame_id, cam, ts, version, fields, sure) values (?,?,?,?,?,?,?)",
                    (i, i, "c", ts, "v1", json.dumps({"snow_cover": {"value": stu, "conf": 0.9}}), json.dumps({"snow_cover": True})))
    out = student.report(con, days=100000)
    line = next(l for l in out.splitlines() if l.startswith("snow_cover"))
    assert "100%" in line and "33%" in line and "n=3" in line   # student 3/3, Haiku 1/3


def test_late_fields_join_after_a_cam_block(tmp_path):
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    def add(cam, day, cmp):
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (null,?,'v',?,'initial','m','{}',?,'t')", (cam, f"2026-11-{day}T15:00:00+00:00",
                                                                       json.dumps({"compare": cmp, "false_fresh": False})))
    for i in range(30):
        add("v-good", 15 + i % 3, {"snow_cover": True, "snowmaking": True})
    for i in range(9):  # a summit cam the readers split on for guns: 1/9 agree
        add("v-summit", 15 + i % 3, {"snowmaking": i == 0})
    # 31/39 = 79% with the summit cam counted; once it is blocked (<70% on 10+), 30/30
    assert verify.late_fields(con, "v", ["snow_cover"], blocks={}) == []
    assert verify.late_fields(con, "v", ["snow_cover"], blocks={"v-summit": {"snowmaking"}}) == ["snowmaking"]
    assert verify.late_fields(con, "v", ["snow_cover", "snowmaking"], blocks={"v-summit": {"snowmaking"}}) == []


def test_redefined_field_scores_only_current_definition_reads_off_the_pages(tmp_path):
    """S1 (2026-11-30): prompt v0.7 redefined snow_cover (runs only). A resort not on the pages scores it
    only on v0.7+ reads, at the unchanged bar, over 2+ days; a published resort keeps its full record."""
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    n = [0]
    def add(pv, day, ok):
        n[0] += 1
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields, notes, raw) "
                    "values (?,1,'k-cam','t','m',?,'{}','','{}')", (n[0], pv))
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (?,'k-cam','k',?,'initial','m','{}',?,'t')",
                    (n[0], f"2026-11-{day}T15:00:00+00:00", json.dumps({"compare": {"snow_cover": ok}, "false_fresh": False})))
    for i in range(40):  # old definition: the readers split on cover (brown ground beside the runs)
        add("v0.6", 26 + i % 3, i % 2 == 0)
    assert "snow_cover" not in verify.evaluate(con, "k", blocks={}, current_defs=False)["fields_ok"]
    for i in range(20):  # v0.7 reads all on one day: not enough spread yet
        add("v0.7", 30, True)
    ev = verify.evaluate(con, "k", blocks={})
    assert ev["detail"]["snow_cover"] == {"n": 20, "agreement": 1.0} and not ev["ready"]
    add("v0.7", 29, True)  # a second day of current-definition checks
    assert verify.evaluate(con, "k", blocks={})["ready"]
    assert not verify.evaluate(con, "k", blocks={}, current_defs=False)["ready"]  # old record alone would keep it off
    # Published resorts keep the full record (keep given): 41/61 = 67%, below the 85% hold.
    assert "snow_cover" not in verify.evaluate(con, "k", blocks={}, keep={"snow_cover"})["fields_ok"]

    # Cam blocks: the old record stands until a cam has 10 current-definition checks, then those decide.
    assert verify.cam_blocks(con) == {}  # 21 v0.7 checks, all agree: judged on those alone
    con.execute("delete from verifications where reading_id > 45")  # leave 5 v0.7 checks
    assert verify.cam_blocks(con) == {"k-cam": {"snow_cover"}}  # 25/45 on the old record: still blocked


def test_low_confidence_band_blocked_per_cam(tmp_path):
    """S1 (2026-12-01): a cam whose fresh_snow reads at conf < 0.7 keep failing the block rule loses only
    those reads (not published, not scored); its full block is then judged on its confident reads.
    A cam whose 0.6 reads agree keeps them."""
    import sqlite3, json
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    n = [0]
    def add(cam, conf, ok, day=15):
        n[0] += 1
        first = {"fresh_snow": {"value": "none", "conf": conf}}
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields, notes, raw) "
                    "values (?,1,?,'t','m','v0.8',?,'','{}')", (n[0], cam, json.dumps(first)))
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (?,?,'r',?,'initial','m','{}',?,'t')",
                    (n[0], cam, f"2026-11-{day}T15:00:00+00:00", json.dumps({"compare": {"fresh_snow": ok}, "false_fresh": False})))
    for i in range(12):
        add("r-far", 0.6, i < 3, 15 + i % 2)       # unsure reads: 25% agree
        add("r-far", 0.8, True, 15 + i % 2)        # confident reads: all agree
        add("r-near", 0.6, True, 15 + i % 2)       # unsure but right
    assert verify.cam_blocks(con) == {"r-far": {"fresh_snow:low"}}  # 15/24 overall would block the field; 12/12 high
    blocks = verify.cam_blocks(con)
    assert verify.dropped(blocks["r-far"], "fresh_snow", {"value": "none", "conf": 0.6})
    assert not verify.dropped(blocks["r-far"], "fresh_snow", {"value": "none", "conf": 0.8})
    ev = verify.evaluate(con, "r", blocks=blocks)
    assert ev["detail"]["fresh_snow"] == {"n": 24, "agreement": 1.0} and "fresh_snow" in ev["fields_ok"]
    # Mostly-wrong low band that dragged the whole cam under 70%: the full block lifts on 10+ confident agreements.
    for i in range(20):
        add("r-x", 0.6, False)
    for i in range(10):
        add("r-x", 0.9, True)
    assert verify.cam_blocks(con)["r-x"] == {"fresh_snow:low"}


def test_late_checks_top_up_short_fields_only_to_the_sample_size(tmp_path):
    """S1b (2026-11-30): a published resort past its first 100 checks gets batched Sonnet 'late' checks
    on reads confident on a field with under 20 checks; they count toward late_fields at the same bar
    and targeting stops at 20 whatever the result."""
    import sqlite3, json, random
    from snowcam import store, verify
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    def add(phase, day, cmp):
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (null,'v-stake','v',?,?,'m','{}',?,?)", (f"2026-11-{day}T15:00:00+00:00", phase,
                    json.dumps({"compare": cmp, "false_fresh": False}), verify.now_iso() if phase == "late" else "t"))
    for i in range(100):
        add("initial", 15 + i % 3, {"snow_cover": True, **({"stake_inches": 0.0} if i < 10 else {})})
    assert verify.short_fields(con, "v", ["snow_cover"], blocks={}) == {"stake_inches"}
    assert verify.late_fields(con, "v", ["snow_cover"], blocks={}) == []
    assert verify.confident_on({"stake_inches": {"value": 4, "conf": 0.9}, "fresh_snow": {"value": "none", "conf": 0.3}},
                               {"stake_inches", "fresh_snow"}) == {"stake_inches"}
    for i in range(9):
        add("late", 20, {"snow_cover": True, "stake_inches": 0.5})
    assert verify.short_fields(con, "v", ["snow_cover"], blocks={}) == {"stake_inches"}  # 19
    assert verify.late_used_today(con) == 9
    add("late", 20, {"snow_cover": True, "stake_inches": 3.0})  # 20th: off by 3 in, so the field fails
    assert verify.short_fields(con, "v", ["snow_cover"], blocks={}) == set()  # sample complete: no more targeting
    assert verify.late_fields(con, "v", ["snow_cover"], blocks={}) == []
    con.execute("update verifications set tiebreak=? where phase='late' and tiebreak like '%3.0%'",
                (json.dumps({"compare": {"snow_cover": True, "stake_inches": 1.0}, "false_fresh": False}),))
    assert verify.late_fields(con, "v", ["snow_cover"], blocks={}) == ["stake_inches"]  # 20/20 within 1 in
    # late checks never change what a published resort's kept fields are judged on
    assert verify.evaluate(con, "v", keep={"snow_cover"}, blocks={})["reads"] == 100


def test_recheck_picks_only_reads_that_can_score_a_snow_field():
    import json
    from types import SimpleNamespace
    from snowcam import verify
    f = lambda v, c=0.8: {"value": v, "conf": c}
    def it(cam, **fields):
        return ({"fields": json.dumps(fields)}, SimpleNamespace(id=cam))
    items = [it("a", visibility=f("good")),                  # no snow field: skipped
             it("a", snow_cover=f("full", 0.4)),              # not confident: skipped
             it("b", snow_cover=f("full")),                   # blocked, block settled: skipped
             it("c", snow_cover=f("mostly")),                 # blocked, still re-judged: rank 1
             it("a", fresh_snow=f("none"))]                   # unblocked: rank 0
    blocks = {"b": {"snow_cover"}, "c": {"snow_cover"}}
    got = verify.recheck_picks(items, blocks, {("c", "snow_cover")})
    assert [cam.id for _, cam in got] == ["a", "c"]
    assert verify.recheck_picks(items[:3], blocks, set()) == []


def test_student_reads_alone_only_when_sure_and_guard_switches_off(tmp_path):
    import sqlite3, json
    from snowcam import store, verify, student
    # stored reading only when the student is sure on every field it reads
    f = {"snow_cover": {"value": "thin", "conf": 0.97}, "fresh_snow": {"value": "none", "conf": 0.8}}
    assert student.solo_fields(f, {"snow_cover": True, "fresh_snow": True}) == f
    assert student.solo_fields(f, {"snow_cover": True, "fresh_snow": False}) is None
    assert student.solo_fields({}, {}) is None
    # values with several reader-scale equivalents are not stored: Haiku reads the frame
    for fld, v in (("fresh_snow", "some"), ("visibility", "poor"), ("precip_now", "wet")):
        assert student.solo_fields({**f, fld: {"value": v, "conf": 0.99}}, {"snow_cover": True, "fresh_snow": True, fld: True}) is None
    # every value the student can predict is either stored as a known value or refused
    for fld, scale in student.SCALE.items():
        for v in set(scale.values()):
            out = student.solo_fields({fld: {"value": v, "conf": 0.9}}, {fld: True})
            assert out is None or out[fld]["value"] in set(scale) | set(scale.values())
    # fusion and the check treat a graded cover read like the reader's fine one
    from snowcam import fusion
    st = fusion.fuse("R", [("trail", {"snow_cover": {"value": "thin", "conf": 0.97}}),
                           ("summit", {"snow_cover": {"value": "patchy", "conf": 0.8}}),
                           ("base", {"snow_cover": {"value": "full", "conf": 0.7}})], [])
    assert st.fused["snow_cover"] == "thin" and st.verdict == "Thin cover" and "thin cover" in st.line
    assert verify.compare({"snow_cover": {"value": "thin", "conf": 0.97}}, {"snow_cover": {"value": "bare", "conf": 0.8}}) == {"snow_cover": True}
    # an even share of frames
    assert 200 < sum(student.solo_pick(i, 0.25) for i in range(1000)) < 300
    assert not any(student.solo_pick(i, 0.0) for i in range(100))
    # guard: student-read agreement 3+ points below Haiku-read on the same cams switches it off
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).isoformat()

    def add(i, model, ok):
        con.execute("insert into readings(id, frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (?,?,?,?,?,?,?,?,?)",
                    (i, i, "c", ts, model, "v", "{}", "", "{}"))
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) values (?,?,?,?,?,?,?,?,?)",
                    (i, "c", "r", ts, "initial", "claude-sonnet-5-5", "{}", json.dumps({"compare": {"snow_cover": ok}}), "t"))
    for i in range(50):
        add(i, "claude-haiku-5-5", i % 10 != 0)            # Haiku 90%
    for i in range(50, 50 + student.SOLO_GUARD_MIN):
        add(i, "student-v3", (i - 50) % 10 > 1)             # student 80%
    ok, why = student.solo_guard(con)
    assert not ok and "80.0%" in why and "90.0%" in why
    con.execute("update verifications set tiebreak=? where reading_id>=50", (json.dumps({"compare": {"snow_cover": True}}),))
    assert student.solo_guard(con)[0]


def test_student_read_alone_is_stored_as_a_reading(tmp_path, monkeypatch):
    import sqlite3, json
    from PIL import Image
    from snowcam import cli, store, student, verify
    from snowcam.config import Cam
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    p = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), "white").save(p)
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(student, "EMB_DIR", tmp_path / "emb")

    class Fake:
        version, backbones = "v3", ["x"]
        def read_path(self, cam_id, path):
            return ({"snow_cover": {"value": "good", "conf": 0.95}}, {"snow_cover": sure[0]}, [np.zeros(4)])
    import numpy as np
    sure = [True]
    monkeypatch.setattr(student, "solo_reader", lambda: Fake())
    monkeypatch.setattr(cli, "_calm", lambda con, rid: True)
    cli._SOLO_STATE.clear()
    cam = Cam(id="c", name="C", feed="x", role="trail", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC")
    fid = next(i for i in range(100) if student.solo_pick(i))
    gates = json.dumps({"metrics": {"sun_elevation": 20}})
    row = {"id": fid, "ts": "2099-01-01T15:00:00+00:00", "path": str(p), "gates": gates}
    assert cli._student_reads(con, cam, row)
    r = con.execute("select model, fields from readings").fetchone()
    assert r["model"] == "student-v3" and json.loads(r["fields"])["snow_cover"]["value"] == "good"
    assert con.execute("select count(*) from student_preds").fetchone()[0] == 1
    sure[0] = False   # unsure on a field: Haiku reads it
    assert not cli._student_reads(con, cam, {**row, "id": fid})
    base = Cam(id="b", name="B", feed="x", role="base", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC")
    sure[0] = True
    assert not cli._student_reads(con, base, row)   # base cams stay on Haiku
    night = {**row, "gates": json.dumps({"metrics": {"sun_elevation": -20}})}
    assert not cli._student_reads(con, cam, night)
    cli._SOLO_STATE.clear()


def test_student_reads_alone_at_snowy_resort_only_when_dry_near(tmp_path, monkeypatch):
    # 12-04 S0d: trail/summit cams at a snowy resort, no forecast snow near the frame's hour; base cams stay calm-only.
    import sqlite3, json
    import numpy as np
    from PIL import Image
    from snowcam import cli, store, student, verify, weather
    from snowcam.config import Cam
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    p = tmp_path / "f.jpg"; Image.new("RGB", (64, 48), "white").save(p)
    monkeypatch.setattr(store, "DATA", tmp_path)
    monkeypatch.setattr(student, "EMB_DIR", tmp_path / "emb")

    class Fake:
        version, backbones = "v3", ["x"]
        def read_path(self, cam_id, path):
            return ({"snow_cover": {"value": "good", "conf": 0.95}}, {"snow_cover": True}, [np.zeros(4)])
    monkeypatch.setattr(student, "solo_reader", lambda: Fake())
    monkeypatch.setattr(cli, "_calm", lambda con, rid: False)
    near = [False]
    monkeypatch.setattr(weather, "snow_near", lambda con, rid, now=None: near[0])
    cli._SOLO_STATE.clear(); cli._DRY.clear()
    cam = Cam(id="c", name="C", feed="x", role="trail", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC")
    ids = [i for i in range(200) if student.solo_pick(i)]
    gates = json.dumps({"metrics": {"sun_elevation": 20}})
    row = {"id": ids[0], "ts": "2099-01-01T15:00:00+00:00", "path": str(p), "gates": gates}
    assert cli._student_reads(con, cam, row)
    assert "snowy resort" in con.execute("select notes from readings").fetchone()[0] and cli._SOLO_STATE["dry"] == 1
    base = Cam(id="b", name="B", feed="x", role="base", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC")
    assert not cli._student_reads(con, base, {**row, "id": ids[1]})
    near[0] = True; cli._DRY.clear()   # snow falling near this hour: Haiku
    assert not cli._student_reads(con, cam, {**row, "id": ids[2]})
    near[0] = None; cli._DRY.clear()   # forecast unknown: Haiku
    assert not cli._student_reads(con, cam, {**row, "id": ids[3]})
    near[0] = False; cli._DRY.clear(); monkeypatch.setattr(cli, "SOLO_SNOWY_DRY", False)   # switch off
    assert not cli._student_reads(con, cam, {**row, "id": ids[4]})
    cli._SOLO_STATE.clear(); cli._DRY.clear()


def test_view_note_marks_profile_conditions_stale():
    # 12-02 (v0.9): the mid-November profile text stays for layout only, in the read and the check alike.
    from PIL import Image as _I
    from snowcam import verify
    from snowcam.config import Cam
    cam = Cam(id="c", name="C", feed="x", role="trail", resort_id="r", resort_name="R", lat=0, lon=0, tz="UTC",
              describe="Brown grassy slopes with patches of snow; a lift at left.")
    note = reader.view_note(cam)
    assert "out of date" in note and note.endswith(cam.describe)
    assert note in reader._instructions(cam, ["snow_cover"], ["current"], 1)
    req = verify.build_request(cam, _I.new("RGB", (8, 8)), None, verify.INITIAL_MODEL)
    assert note in req["messages"][0]["content"][-1]["text"]
    assert reader.view_note(Cam(id="d", name="D", feed="x", role="trail", resort_id="r", resort_name="R",
                                lat=0, lon=0, tz="UTC")) == ""


def test_local_frames_leaves_earlier_runner_frames(tmp_path):
    from snowcam.cli import _local_frames
    here = tmp_path / "a.jpg"
    here.write_bytes(b"x")
    rows = [{"path": str(here)}, {"path": str(tmp_path / "gone.jpg")}, {"path": None}]
    keep, elsewhere = _local_frames(rows)
    assert keep == [rows[0]] and elsewhere == 2


def test_tied_vote_is_deterministic_not_set_order():
    # DR3 12-03: one trail cam good, one thin flipped Vail's cover by process hash order.
    f = lambda v, c: {"value": v, "conf": c}
    even = [("trail", {"snow_cover": f("mostly", 0.6)}), ("trail", {"snow_cover": f("patchy", 0.6)})]
    assert fusion.fuse("Vail", even, []).fused["snow_cover"] is None
    assert fusion.fuse("Vail", list(reversed(even)), []).fused["snow_cover"] is None
    lean = [("trail", {"snow_cover": f("mostly", 0.8)}), ("trail", {"snow_cover": f("patchy", 0.6)})]
    st = fusion.fuse("Vail", lean, [])
    assert st.fused["snow_cover"] == "good" and st.fused["conf"]["snow_cover"] == 0.8
    two_one = [("trail", {"snow_cover": f("patchy", 0.6)}), ("trail", {"snow_cover": f("bare", 0.6)}),
               ("trail", {"snow_cover": f("full", 0.9)})]
    assert fusion.fuse("Vail", two_one, []).fused["snow_cover"] == "thin"


def test_sure_snow_guns_are_not_outvoted():
    f = lambda v, c: {"snowmaking": {"value": v, "conf": c}}
    off = [("trail", f("off", 0.99)), ("summit", f("off", 0.99))]
    sure = fusion.fuse("Boyne", off + [("base", f("on", 0.92))], [])
    assert sure.fused["snowmaking"] == "on" and sure.fused["conf"]["snowmaking"] == 0.92 and "snowmaking on" in sure.line
    unsure = fusion.fuse("Boyne", off + [("base", f("on", 0.8))], [])
    assert unsure.fused["snowmaking"] is None and "snowmaking" not in unsure.fused["conf"]
    assert fusion.fuse("Boyne", off + [("base", f("on", 0.0))], []).fused["snowmaking"] == "off"  # held for warmth
    assert fusion.fuse("Boyne", off + [("stake", f("on", 0.95))], []).fused["snowmaking"] == "off"
    assert fusion.fuse("Boyne", [("trail", f("on", 0.7))], []).fused["snowmaking"] == "on"  # nobody against it


def test_base_solo_keeps_haiku_fields_and_carries_the_rest():
    from snowcam import student
    haiku = {"fresh_snow": {"value": "none", "conf": 0.8}, "snow_cover": {"value": "bare", "conf": 0.9},
             "snowmaking": {"value": "off", "conf": 0.7}, "base_busyness": {"value": "light", "conf": 0.6},
             "lift_line": {"value": "unknown", "conf": 0.9}, "precip_now": {"value": "none", "conf": 0.8}}
    st = {"snow_cover": {"value": "thin", "conf": 0.97}, "fresh_snow": {"value": "none", "conf": 0.99},
          "visibility": {"value": "poor", "conf": 0.4}, "snowmaking": {"value": "off", "conf": 0.99},
          "precip_now": {"value": "none", "conf": 0.99}}
    sure = {"snow_cover": True, "fresh_snow": True, "visibility": False, "snowmaking": True, "precip_now": True}
    out, carried = student.base_solo(st, sure, haiku)
    assert carried == ["base_busyness", "lift_line"]
    assert "visibility" not in out  # base reads give no visibility; the student's unsure one is ignored
    assert out["snow_cover"]["value"] == "thin" and out["base_busyness"] == haiku["base_busyness"]
    assert student.base_solo(st, {**sure, "snowmaking": False}, haiku) == (None, [])
    assert student.base_solo(st, sure, {"base_busyness": haiku["base_busyness"]}) == (None, [])


def test_cam_clock_settings_from_registry():
    from snowcam.config import load_registry
    reg = load_registry()
    ns = reg.cam("northstar-snowstake")
    assert ns.clock_tz == "America/Denver" and ns.clock_check
    # Northstar overlay 02:40 pm Denver at 21:42Z: on time in Denver, 60 min "ahead" in Pacific
    assert clock_lag_minutes("14:40", "2026-12-03T21:42:04+00:00", ns.clock_tz) == 2
    assert clock_lag_minutes("14:40", "2026-12-03T21:42:04+00:00", ns.tz) == 58
    assert reg.cam("mountsnow-stake").clock_check is False
    assert reg.cam("mountsnow-summit").clock_check and reg.cam("mountsnow-summit").clock_tz is None


def test_daylight_floor_caps_at_low_winter_sun():
    """12-05: Alyeska (61 N) peaks near 6.6 deg in December, under the 10/15 deg profile/reference floors."""
    from datetime import datetime, timezone
    from snowcam import gates
    from snowcam.config import Cam
    mk = lambda lat, lon: Cam(id="c", name="C", feed="still", role="trail", resort_id="r", resort_name="R",
                              lat=lat, lon=lon, tz="UTC")
    when = datetime(2026, 12, 4, 21, 18, tzinfo=timezone.utc)
    alyeska = mk(60.9706, -149.0981)
    assert 6 < gates.sun_peak(alyeska, when) < 7.5
    f10 = gates.daylight_floor(alyeska, when, 10)
    assert gates.LOW_SUN_MIN <= f10 < 6.6  # the 21:18Z frame (sun 6.6) qualifies
    assert gates.daylight_floor(mk(39.6, -106.4), when, 10) == 10  # Vail: unchanged
    assert gates.daylight_floor(mk(39.6, -106.4), when, 15) == 15


def test_feed_counts_carried_reads_and_never_publishes_unchecked_line(tmp_path):
    # 12-06: calm/same-view skips carry a read up to 3 h in fusion, but the feed counted only reads from the
    # last 45 min, so it fell back to fusion's own line ("fresh snow", "Looks good") with fields {} at 17 of
    # 82 published resorts, though fresh_snow had not passed the check there.
    import sqlite3, json
    from datetime import datetime, timezone
    from snowcam import store, feed, verify
    from snowcam.config import load_registry
    reg = load_registry()
    reg.resorts["okemo"]["publish"] = True
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con)
    con.execute("insert into publish_state(resort, publish, fields) values ('okemo', 1, ?)",
                (json.dumps(["snow_cover", "precip_now"]),))
    read_ts, now = "2026-12-06T18:20:00+00:00", datetime(2026, 12, 6, 20, 30, tzinfo=timezone.utc)
    con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                ("okemo-summit", read_ts, "/f.jpg", "0", "pass", "{}"))
    con.execute("insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw) values (1,?,?,?,?,?,?,?)",
                ("okemo-summit", read_ts, "m", "v", json.dumps({"snow_cover": {"value": "good", "conf": 0.9},
                                                               "fresh_snow": {"value": "heavy", "conf": 0.9}}), "", "{}"))
    con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                ("okemo-summit", "2026-12-06T20:18:00+00:00", "/g.jpg", "0", "pass", "{}"))
    con.execute("insert into skips(ts, cam, frame_id, reason) values (?,?,?,?)",
                ("2026-12-06T20:18:00+00:00", "okemo-summit", 2, "calm"))
    con.execute("insert into resort_state(resort, ts, verdict, line, fused) values (?,?,?,?,?)",
                ("okemo", "2026-12-06T20:30:00+00:00", "Go", "Okemo: good cover, fresh snow.",
                 json.dumps({"snow_cover": "good", "fresh_snow": "heavy", "stake_inches": None})))
    e = feed.build(reg, con, now=now)["resorts"]["okemo"]
    assert e["cams_used"] == 1
    assert e["fields"] == {"snow_cover": {"value": "good", "conf": None}}
    assert "fresh" not in e["line"] and e["status"] != "Looks good"
    summit = [c for c in e["cams"] if c["read_at"]]
    assert len(summit) == 1 and summit[0]["read_at"] == read_ts
    # Without the calm skip the 2 h old read does not stand: No read, and fusion's line is never sent.
    con.execute("delete from skips")
    e = feed.build(reg, con, now=now)["resorts"]["okemo"]
    assert e["cams_used"] == 0 and e["status"] == "No read" and e["line"] is None and e["fields"] == {}


def test_feed_no_read_frozen_night_image_in_daylight_says_frozen():
    import json as _j
    from snowcam.feed import no_read_reason
    chk = {"offline": {"status": "pass"}, "dark": {"status": "fail"}, "stale": {"status": "fail"}}
    day = _j.dumps({"checks": chk, "metrics": {"sun_elevation": 24.4}})
    night = _j.dumps({"checks": chk, "metrics": {"sun_elevation": -20}})
    assert no_read_reason(day) == "feed frozen"
    assert no_read_reason(night) == "dark"
    only_dark = _j.dumps({"checks": {"dark": {"status": "fail"}}, "metrics": {"sun_elevation": 30}})
    assert no_read_reason(only_dark) == "dark"
    assert no_read_reason(None) == "unclear view"
    assert no_read_reason('{"checks": {"fetch": {"status": "fail"}}}') == "no recent frame"  # Copper 404


def test_reference_refresh_moved_with_some_glare_frames(tmp_path, monkeypatch):
    # 12-10: Windham fails moved on every matched daylight frame, but 2 of 10 low-sun frames could not be matched at all;
    # those leave the share (up to a quarter of the window), a window mostly unmatched still holds.
    import sqlite3, json
    from datetime import timedelta
    from snowcam import store, cli
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    ref = tmp_path / "ref.jpg"; ref.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: ref)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append((cam_id, p)))
    reg.cams = reg.cams[:1]
    cam = reg.cams[0].id
    def frame(i, status):
        p = tmp_path / f"f{i}.jpg"; p.write_bytes(b"x")
        moved = {"status": status, "note": "could not match features to reference" if status == "degraded" else "view differs"}
        g = {"metrics": {"sun_elevation": 30}, "checks": {"dark": {"status": "pass"}, "moved": moved}}
        ts = (cli.now_utc() - timedelta(hours=20 - i)).isoformat()
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam, ts, str(p), "0", status, json.dumps(g)))
        return str(p)
    for i in range(4):
        frame(i, "degraded")
    for i in range(4, 9):
        frame(i, "fail")
    cli.reference_refresh(reg, con)
    assert done == []                    # 4 of 9 unmatched: over the cap
    con.execute("delete from frames where ts < ?", ((cli.now_utc() - timedelta(hours=18)).isoformat(),))
    last = frame(9, "fail")              # now 2 unmatched + 6 moved
    cli.reference_refresh(reg, con)
    assert done == [(cam, last)]


def test_panning_cam_is_not_held_or_reset_for_moving(tmp_path, monkeypatch):
    import dataclasses, json, sqlite3
    from datetime import datetime, timedelta, timezone
    import numpy as np
    from PIL import Image
    from snowcam import cli, gates, store
    from snowcam.config import load_registry
    reg = load_registry()
    cam = next(c for c in reg.cams if c.id == "bear-valley-yt-gb2fwpbxbbw")
    assert cam.pans
    fixed = dataclasses.replace(cam, pans=False)
    base = (np.random.default_rng(0).random((90, 160)) > 0.5).astype("uint8") * 255
    ref = Image.fromarray(np.kron(base, np.ones((8, 8), dtype="uint8"))).convert("RGB")
    w, h = ref.size
    panned = ref.crop((int(w * 0.15), 0, w, h)).resize((w, h))
    noon = datetime(2026, 12, 15, 20, tzinfo=timezone.utc)
    args = (panned, noon, gates.phash(panned), [], [], ref, gates.metrics(ref))
    assert gates.run_gates(fixed, *args).checks["moved"].status == "fail"
    assert gates.run_gates(cam, *args).checks["moved"].status == "pass"
    fog = Image.new("RGB", ref.size, (150, 150, 150))     # every other gate still holds a panning cam
    res = gates.run_gates(cam, fog, noon, gates.phash(fog), [], [], ref, gates.metrics(ref))
    assert res.status == "fail" and res.checks["visibility"].status == "fail"

    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    rp = tmp_path / "ref.jpg"; rp.write_bytes(b"x")
    monkeypatch.setattr(store, "reference_path", lambda cam_id: rp)
    monkeypatch.setattr(gates, "daylight_floor", lambda c, when, want: 4.6)
    done = []
    monkeypatch.setattr(cli, "set_reference", lambda cam_id, p: done.append(cam_id))
    for hrs in range(8, 0, -1):                           # old "moved" frames from before the flag
        g = {"metrics": {"sun_elevation": 20}, "checks": {"moved": {"status": "fail"}}}
        con.execute("insert into frames(cam, ts, path, phash, gate_status, gates) values (?,?,?,?,?,?)",
                    (cam.id, (cli.now_utc() - timedelta(hours=hrs)).isoformat(), str(rp), "0", "fail", json.dumps(g)))
    reg.cams = [cam]
    cli.reference_refresh(reg, con)
    assert done == []
    reg.cams = [fixed]
    cli.reference_refresh(reg, con)
    assert done == [cam.id]


def test_snow_smoothed_view_is_read_but_fog_still_held():
    """12-15: a pre-snow reference made clear snowy views score as fog (Stevens Pass jupiter)."""
    from datetime import datetime, timezone
    import numpy as np
    from PIL import Image, ImageFilter
    from snowcam import gates
    from snowcam.config import load_registry
    cam = next(c for c in load_registry().cams if c.id == "stevens-pass-jupiter")
    noon = datetime(2026, 12, 15, 20, tzinfo=timezone.utc)
    rng = np.random.default_rng(0)
    ref = Image.fromarray(np.kron(rng.integers(0, 255, (90, 160), dtype="uint8"), np.ones((4, 4), dtype="uint8"))).convert("RGB")
    snowy = np.full((360, 640), 170, dtype="uint8")       # smooth snow, crisp trees and towers all over the view
    snowy[:, ::40] = snowy[:, 1::40] = snowy[:, 2::40] = 40
    snowy = Image.fromarray(snowy).convert("RGB")
    rm = gates.metrics(ref)

    def vis(im, metrics=rm):
        return gates.run_gates(cam, im, noon, gates.phash(im), [], [], None, metrics).checks["visibility"]

    e = gates.metrics(snowy)["edges"]
    v = vis(snowy, {"edges": e / 0.28})
    assert v.status == "degraded" and "strong edges" in v.note
    fog = snowy.filter(ImageFilter.GaussianBlur(12))
    assert vis(fog, {"edges": gates.metrics(fog)["edges"] / 0.28}).status == "fail"   # soft everywhere
    near = np.full((360, 640), 150, dtype="uint8"); near[:, 300:340:8] = 20             # fog behind one near tower
    near = Image.fromarray(near).convert("RGB")
    assert vis(near, {"edges": gates.metrics(near)["edges"] / 0.28}).status == "fail"
    assert vis(snowy, {"edges": e / 0.18}).status == "fail"                             # far below: still held


def test_blank_frame_without_reference_is_held_like_with_one():
    """12-22: Saddleback's crusted trail lens had no reference, so it was read ("fog up top") instead of held."""
    from datetime import datetime, timezone
    import numpy as np
    from PIL import Image, ImageFilter
    from snowcam import gates
    from snowcam.config import load_registry
    cam = next(c for c in load_registry().cams if c.id == "saddleback-yt-caza0hjuxti")
    noon = datetime(2026, 12, 22, 16, 19, tzinfo=timezone.utc)
    rng = np.random.default_rng(1)
    crust = Image.fromarray(rng.normal(150, 25, (360, 640)).clip(0, 255).astype("uint8")).convert("RGB").filter(ImageFilter.GaussianBlur(14))
    m = gates.metrics(crust)
    assert m["contrast"] < gates.ABS_LOW_CONTRAST and m["edges"] < gates.ABS_LOW_EDGES
    r = gates.run_gates(cam, crust, noon, gates.phash(crust), [], [], None, None)
    assert r.checks["visibility"].status == "fail" and r.status == "fail"
    view = np.full((360, 640), 170, dtype="uint8"); view[:, ::40] = 40                  # a clear view, still no reference
    view = Image.fromarray(view).convert("RGB")
    assert gates.run_gates(cam, view, noon, gates.phash(view), [], [], None, None).checks["visibility"].status == "pass"


def test_stake_in_deep_snow_is_read_but_a_covered_lens_is_held():
    """12-21: Stevens Pass's stake was held as fog since 11-26: snow smooths the frame, the ruler stays sharp."""
    from datetime import datetime, timezone
    import numpy as np
    from PIL import Image, ImageFilter
    from snowcam import gates
    from snowcam.config import load_registry
    cam = next(c for c in load_registry().cams if c.id == "stevens-pass-snowstake")
    noon = datetime(2026, 12, 20, 20, tzinfo=timezone.utc)
    deep = np.full((360, 640), 120, dtype="uint8")
    deep[30:250:6, 320:345] = 20  # printed marks on one narrow ruler, smooth snow everywhere else
    deep = Image.fromarray(deep).convert("RGB")

    def vis(c, im, ratio=0.06):
        return gates.run_gates(c, im, noon, gates.phash(im), [], [], None, {"edges": gates.metrics(im)["edges"] / ratio}).checks["visibility"]

    assert vis(cam, deep).status == "degraded"
    assert vis(cam, deep.filter(ImageFilter.GaussianBlur(12))).status == "fail"  # snow on the lens
    view = next(c for c in load_registry().cams if c.id == "stevens-pass-jupiter")
    assert vis(view, deep).status == "fail" and vis(view, deep, 0.28).status == "fail"  # a view cam's rule is unchanged


def test_student_snowing_needs_more_confidence_than_other_values():
    """v5 calls fog "snowing" at 0.7-0.9; only that class has the higher floor, and the value is never flipped (12-16)."""
    import numpy as np
    from snowcam import student
    s = student.Student.__new__(student.Student)  # no image models needed to score features
    s.means = [({}, np.zeros(1))]
    classes = ["none", "snow", "wet"]

    def read(value, p):
        z = np.full(3, np.log((1 - p) / 2)); z[classes.index(value)] = np.log(p)
        s.heads = {f: (0, np.zeros((3, 2)), z, classes, 0.70) for f in ("precip_now", "other")}
        return s.predict("cam", [np.zeros(1)])

    for p, ok in ((0.65, False), (0.80, False), (0.92, True)):
        out, sure = read("snow", p)
        assert out["precip_now"]["value"] == "snow" and sure["precip_now"] is ok
        assert sure["other"] is (p >= 0.70)          # other fields keep their own threshold
    assert read("none", 0.75)[1]["precip_now"] is True


def test_clear_needs_every_upper_cam():
    """12-17: Mount Snow said "clear" while its summit cam was in fog and held back by the gate."""
    from snowcam import fusion
    clear = {"visibility": {"value": "clear", "conf": 0.97}, "snow_cover": {"value": "good", "conf": 0.9}}
    fog = {"visibility": {"value": "fog", "conf": 0.95}}
    vis = lambda rds, n=0: fusion.fuse("Mount Snow", rds, [], n).fused["visibility"]
    assert vis([("trail", clear)]) == "clear"
    assert vis([("trail", clear)], 1) is None
    assert vis([("trail", clear), ("trail", clear), ("summit", fog)]) is None
    assert vis([("trail", clear), ("summit", fog), ("trail", fog)]) == "fog"
    assert vis([("summit", fog)], 1) == "fog"
    st = fusion.fuse("Mount Snow", [("trail", clear)], [], 1)
    assert "visibility" not in st.fused["conf"] and st.fused["snow_cover"] == "good"


def test_fog_held_log():
    import json
    import sqlite3
    from snowcam import student
    gates = lambda sun, **st: json.dumps({"metrics": {"sun_elevation": sun}, "checks": {k: {"status": v} for k, v in st.items()}})
    assert student.held_for_fog(gates(12, visibility="fail", dark="pass"))
    assert not student.held_for_fog(gates(-3, visibility="fail"))
    assert not student.held_for_fog(gates(12, visibility="fail", moved="fail"))
    assert not student.held_for_fog(None)

    class S:
        def __init__(self, v, sure): self.v, self.sure = v, sure
        def read_path(self, cam, path): return {"visibility": {"value": self.v, "conf": 0.95}}, {"visibility": self.sure}, []
    con = sqlite3.connect(":memory:")
    con.execute("create table frames (id integer primary key, cam text, ts text)")
    con.executemany("insert into frames values (?,?,?)", [(1, "a", "2026-12-15T13:18"), (2, "a", "2026-12-15T14:18")])
    assert student.log_fog(con, S("poor", True), 1, "a", "2026-12-15T13:18", "x")
    assert not student.log_fog(con, S("poor", False), 2, "a", "2026-12-15T14:18", "x")
    assert not student.log_fog(con, S("clear", True), 2, "a", "2026-12-15T14:18", "x")
    assert student.fogged(con, "a", "2026-12-15T13:00", "2026-12-15T13:30")
    assert not student.fogged(con, "a", "2026-12-15T13:00")  # its latest frame was not in fog


def test_gun_plume_is_not_fog():
    from snowcam.student import fallback_fields
    f = {"visibility": {"value": "poor", "conf": 0.96}, "snowmaking": {"value": "on", "conf": 0.9}}
    assert set(fallback_fields(f, {"visibility": True, "snowmaking": True})) == {"snowmaking"}
    assert fallback_fields(f, {"visibility": True, "snowmaking": False})["visibility"]["value"] == "fog"


def test_stale_needs_the_same_image_not_just_the_same_hash():
    """12-17: live cams on flat scenes share a hash from pass to pass; only an exact repeat is a frozen cam."""
    import sqlite3
    from snowcam import store
    reg = load_registry()
    noon = datetime(2026, 11, 11, 17, 0, tzinfo=timezone.utc)
    im = Image.effect_noise((640, 360), 60).convert("RGB")
    h, e = gates.phash(im), gates.metrics(im)["edges"]
    stale = lambda edges: gates.run_gates(reg.cam("hunter-base"), im, noon, h, [h, h], [], recent_edges=edges).checks["stale"].status
    assert stale([round(e, 3), round(e, 3)]) == "fail"
    assert stale([None, None]) == "fail"  # no record of the edges: the hash decides
    assert stale([e * 1.02, e]) == "pass"
    assert stale([e, e * 1.02]) == "pass"  # repeated once only
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("create table frames (cam text, ts text, phash text, gates text)")
    con.executemany("insert into frames values ('a', ?, ?, ?)",
                    [("1", "aa", '{"metrics": {"edges": 5.0}}'), ("2", None, '{"checks": {}}'), ("3", "bb", None)])
    assert store.recent_hashes(con, "a") == ["bb", "aa"] and store.recent_edges(con, "a") == [None, 5.0]


def test_moved_gate_measures_at_the_centre_and_ignores_collapsed_fits(monkeypatch):
    # 12-18: a small roll or zoom about the middle is the same view (Mt Bachelor, Alta, Sandia tram held all day); a real shift or zoom
    # is not; a fit that collapses on one point says nothing.
    import cv2
    import numpy as np
    from PIL import Image
    from snowcam import gates
    rng = np.random.default_rng(3)
    big = cv2.GaussianBlur(cv2.resize(rng.integers(0, 255, (120, 200, 3), dtype=np.uint8), (1000, 600), interpolation=cv2.INTER_NEAREST), (3, 3), 0)

    def view(angle=0.0, zoom=1.0, dx=0):
        M = cv2.getRotationMatrix2D((500, 300), angle, zoom)
        M[0, 2] += dx
        return Image.fromarray(cv2.warpAffine(big, M, (1000, 600))[120:480, 180:820])
    ref = view()
    assert gates._view_shift(view(angle=4), ref) < gates.MOVED_FRAC / 2
    assert gates._view_shift(view(zoom=1.1), ref) < gates.MOVED_FRAC / 2
    assert gates._view_shift(view(dx=80), ref) > gates.MOVED_FRAC
    assert gates._view_shift(view(zoom=1.3), ref) == 1.0

    def fit(scale, n):
        M = np.array([[scale, 0, 100.0], [0, scale, 50.0]])
        monkeypatch.setattr(cv2, "estimateAffinePartial2D", lambda src, dst, **k: (M, np.array([[1]] * n + [[0]] * 5, dtype=np.uint8)))
        return gates._view_shift(ref, ref)
    assert fit(0.001, 40) is None            # collapsed
    assert fit(0.75, 15) is None             # too few features for a zoom
    assert fit(0.75, 30) == 1.0


def test_burned_in_corner_logo_does_not_hide_a_reaimed_cam():
    # 12-19: Cannon's summit cam and Mt Bachelor's Cloudchaser cam turned away and still passed the moved gate, matched on their logo alone.
    import cv2
    import numpy as np
    from PIL import Image
    from snowcam import gates
    rng = np.random.default_rng(3)
    logo = np.kron((rng.random((9, 12)) > 0.5).astype("uint8") * 255, np.ones((8, 8), dtype="uint8"))

    def view(seed, light=1.0, dx=0):
        r = np.random.default_rng(seed)
        g = np.full((360, 840), 120, np.uint8)
        for _ in range(250):
            x, y, s = int(r.integers(0, 840)), int(r.integers(0, 360)), int(r.integers(6, 30))
            cv2.rectangle(g, (x, y), (x + s, y + s), int(r.integers(0, 255)), -1)
        g = (g[:, 100 + dx:740 + dx] * light).astype(np.uint8)
        g[270:342, 530:626] = logo
        return Image.fromarray(g).convert("RGB")
    ref = view(1)
    assert gates._view_shift(view(1, light=0.7), ref) < 0.01               # same view, other light: still a match
    assert gates._view_shift(view(1, light=0.7, dx=80), ref) > gates.MOVED_FRAC
    assert gates._view_shift(view(2, light=0.7), ref) is None              # turned away: only the logo agrees, so "can't tell"
    assert gates._view_shift(ref, ref) == 0.0                              # the whole scene repeats: nothing is left out


def test_feed_last_read_at_night(tmp_path):
    # 12-20: at night every published resort is "No read"; the feed carries the last daylight values with their own times.
    import sqlite3, json
    from datetime import datetime, timezone
    from snowcam import store, feed, verify, weather
    from snowcam.config import load_registry
    reg = load_registry()
    con = sqlite3.connect(tmp_path / "t.db"); con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA); verify.ensure(con); weather.ensure(con)
    con.execute("insert into publish_state(resort, publish, fields) values ('okemo', 1, ?)",
                (json.dumps(["snow_cover", "fresh_snow", "precip_now"]),))

    def state(ts, **f):
        con.execute("insert into resort_state(resort, ts, verdict, line, fused) values ('okemo',?,'OK','x',?)",
                    (ts, json.dumps(f | {"conf": {k: 0.9 for k in f}} if f else {"reasons": ["dark"]})))
    state("2026-12-05T21:00:00+00:00", snow_cover="thin", fresh_snow="light")    # the day before: never mixed in
    state("2026-12-06T18:20:00+00:00", snow_cover="patchy", fresh_snow="none")
    state("2026-12-06T21:20:00+00:00", snow_cover="good", snowmaking="on", precip_now="snow")
    state("2026-12-07T00:20:00+00:00")
    now = datetime(2026, 12, 7, 0, 30, tzinfo=timezone.utc)
    build = lambda t=now: feed.build(reg, con, now=t)["resorts"]["okemo"]
    e = build()
    assert e["status"] == "No read" and e["fields"] == {}  # the live part is unchanged
    # DR7: Okemo's sun set at about 21:12Z on 12-06, so the 21:20Z value (and the block) is marked after_sunset; 18:20Z is not.
    assert e["last_read"] == {"read_at": "2026-12-06T21:20:00+00:00", "after_sunset": True, "fields": {
        "snow_cover": {"value": "good", "conf": 0.9, "read_at": "2026-12-06T21:20:00+00:00", "after_sunset": True},   # newest wins
        "fresh_snow": {"value": "none", "conf": 0.9, "read_at": "2026-12-06T18:20:00+00:00"}}}  # snowmaking unchecked, falling snow not carried
    # A retracted value is skipped, and an older one stands.
    real = feed.last_read(con, "okemo", {"snow_cover"}, {"2026-12-06T21:20:00+00:00": ["snow_cover"]}, now)
    assert real["fields"] == {"snow_cover": {"value": "thin", "conf": 0.9, "read_at": "2026-12-06T18:20:00+00:00"}}
    # Snow forecast for the hours since: "no new snow" no longer stands. Cover keeps its time.
    con.execute("insert into weather_hours values ('okemo','2026-12-06T22:00:00+00:00',12,1,90,-5,'')")
    assert set(build()["last_read"]["fields"]) == {"snow_cover"}
    con.execute("delete from weather_hours")
    con.execute("insert into snow_obs values ('okemo','2026-12-07T00:00:00+00:00',2.0,'2026-12-07T00:20:00+00:00')")
    assert set(build()["last_read"]["fields"]) == {"snow_cover"}
    # Without a map point nothing is marked; a value read in daylight is not.
    assert "after_sunset" not in feed.last_read(con, "okemo", None, {}, now)
    assert "after_sunset" not in real["fields"]["snow_cover"] and "after_sunset" not in real
    early = feed.last_read(con, "okemo", {"snow_cover"}, {"2026-12-06T21:20:00+00:00": ["snow_cover"]}, now, (43.4, -72.72))
    assert early == {"read_at": "2026-12-06T18:20:00+00:00", "fields": {
        "snow_cover": {"value": "thin", "conf": 0.9, "read_at": "2026-12-06T18:20:00+00:00"}}}
    # Gone after LAST_MAX_H, and never sent beside a live read or for an unpublished resort.
    assert "last_read" not in build(datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc))
    con.execute("update publish_state set publish=0")
    assert "last_read" not in build()
