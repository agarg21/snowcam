import json
import sqlite3
from datetime import datetime, timedelta, timezone

from snowcam import health, store, verify
from snowcam.config import Cam, Registry

NOW = datetime(2026, 11, 25, 22, 0, tzinfo=timezone.utc)


def _reg():
    cams = [Cam(id=f"{r}-{i}", name=f"Cam {i}", feed="still", role="summit", resort_id=r, resort_name=r.title(),
                lat=0, lon=0, tz="America/New_York", url="x") for r in ("alpha", "beta") for i in (1, 2)]
    return Registry(cams=cams, resorts={"alpha": {"name": "Alpha"}, "beta": {"name": "Beta"}})


def _con():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    con.executescript(verify.SCHEMA)
    return con


def _t(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).isoformat()


def test_stuck_resort_and_no_read_and_dead_cam():
    con, reg = _con(), _reg()
    # alpha: published, read an hour ago -> quiet. beta: first read 5 days ago, none in 30 h, not published.
    con.execute("insert into publish_state values ('alpha', 1, '[]', '{}', ?)", (_t(100),))
    con.execute("insert into readings(cam, ts, model) values ('alpha-1', ?, 'claude-haiku-5-5')", (_t(1),))
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(120),))
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(30),))
    gates = json.dumps({"checks": {"dark": {"status": "fail"}}})
    for h in range(10):  # alpha-2 fetched every few hours, never read
        con.execute("insert into frames(cam, ts, gate_status, gates) values ('alpha-2', ?, 'fail', ?)", (_t(h * 3), gates))
    found, spend_line = health.check(reg, con, runs=None, now=NOW)
    keys = {f.key for f in found}
    assert "no_read:beta" in keys and "no_read:alpha" not in keys
    assert "stuck:beta" in keys and "stalled:beta" in keys and "stuck:alpha" not in keys
    stuck = next(f.line for f in found if f.key == "stuck:beta")
    assert "None" not in stuck and "0 checks" in stuck and "snow_cover 0/20" in stuck
    assert "cam:alpha-2" in keys and "dark 10" in next(f.line for f in found if f.key == "cam:alpha-2")
    assert "Model spend" in spend_line


def test_taken_off_resort_shows_recheck_progress():
    con, reg = _con(), _reg()
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(200),))
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(1),))
    con.execute("insert into publish_state values ('beta', 0, '[]', '{\"unpublished\": \"x\"}', ?)", (_t(150),))
    verify.ensure(con)
    for i in range(verify.SAMPLE_TARGET):  # old checks, before it was taken off
        con.execute("insert into verifications(reading_id, resort, ts, phase, model) values (?, 'beta', ?, 'initial', 'm')",
                    (i, _t(170)))
    con.execute("insert into verifications(reading_id, resort, ts, phase, model) values (999, 'beta', ?, 'initial', 'm')",
                (_t(5),))
    found = {f.key: f for f in health.check(reg, con, runs=None, now=NOW)[0]}
    assert "1/100 fresh checks" in found["recheck:beta"].line


def test_runs_failed_and_missing():
    runs = [{"createdAt": (NOW - timedelta(hours=h)).isoformat().replace("+00:00", "Z"), "event": "workflow_dispatch",
             "conclusion": "failure" if h == 2 else "success", "url": f"u{h}"} for h in range(1, 6)]
    keys = {f.key for f in health.run_findings(runs, NOW)}
    assert keys == {"runs_failed", "runs_missing"}
    ok = [dict(r, conclusion="success") for r in runs] * 3
    assert health.run_findings(ok, NOW) == []


def test_spend_jump_flagged():
    con = _con()
    for d in range(2, 9):  # a steady week, then double yesterday
        for _ in range(100):
            con.execute("insert into readings(cam, ts, model) values ('a', ?, 'claude-haiku-5-5')", (_t(24 * d),))
    for _ in range(300):
        con.execute("insert into readings(cam, ts, model) values ('a', ?, 'claude-haiku-5-5')", (_t(24),))
    found, line = health.spend_findings(con, NOW)
    assert [f.key for f in found] == ["spend"] and "3.0x" in found[0].line


def test_render_marks_new_and_keeps_keys():
    f = [health.Finding("cam:x", "cam", "X never read", "fix"), health.Finding("stuck:y", "stuck", "Y stuck", "fix")]
    body = health.render(f, "spend", NOW, previous={"cam:x"})
    assert "Y stuck **(new)**" in body and "X never read `cam:x`" in body
    assert health.previous_keys(body) == {"cam:x", "stuck:y"}
    assert "All clear." in health.render([], "spend", NOW)


def _check(con, rid, ts_h, ok, reading_id, cam=1):
    tb = json.dumps({"compare": {"snow_cover": ok}})
    con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, tiebreak) "
                "values (?, ?, ?, ?, 'initial', 'm', ?)", (reading_id, f"{rid}-{cam}", rid, _t(ts_h), tb))


def test_recheck_window_ignores_checks_before_it_was_taken_off():
    con = _con(); verify.ensure(con)
    for i in range(100):  # a passing record from before
        _check(con, "beta", 200 - i, True, i)
    con.execute("insert into publish_state values ('beta', 0, '[]', '{}', ?)", (_t(90),))
    verify.ensure(con)  # backfills the re-check window from `changed`
    assert verify.window_start(con, "beta") == _t(90)
    ev = verify.evaluate(con, "beta")
    assert ev["reads"] == 0 and not ev["ready"]  # old passing checks don't put it back
    for i in range(30):  # fresh checks over two days, mostly agreeing
        _check(con, "beta", 60 - i * 2, i % 15 != 0, 500 + i)
    ev = verify.evaluate(con, "beta")
    assert ev["reads"] == 30 and ev["detail"]["snow_cover"]["agreement"] == round(28 / 30, 3)
    assert verify.checks_in_window(con, "beta") == 30


def test_evaluate_uses_latest_100_checks():
    con = _con(); verify.ensure(con)
    for i in range(100):  # 100 old failures, then 100 newer agreements
        _check(con, "alpha", 300 - i, False, i)
    for i in range(100):  # on another cam: per-cam blocks count every check ever made
        _check(con, "alpha", 150 - i, True, 1000 + i, cam=2)
    assert verify.evaluate(con, "alpha")["detail"]["snow_cover"]["agreement"] == 1.0


def test_spend_uses_calls_table_and_splits_onboarding():
    con = _con()
    day = lambda h: _t(h)
    for d in range(1, 8):  # $2/day of reads every day
        con.execute("insert into calls(ts, kind, model, cost) values (?, 'read', 'claude-haiku-5-5', 2.0)", (day(24 * d),))
    # estimated counts are ignored once the calls table has the day
    for _ in range(1000):
        con.execute("insert into readings(cam, ts, model) values ('a', ?, 'claude-sonnet-5-5')", (day(24),))
    # yesterday: a new resort's first 10 checks ($0.5 each) plus a profile ($1): one-time onboarding
    con.execute("insert into calls(ts, kind, model, cost) values (?, 'profile', 'claude-sonnet-5-5', 1.0)", (day(24),))
    for i in range(10):
        con.execute("insert into calls(ts, kind, model, cost) values (?, 'check-batch', 'claude-sonnet-5-5', 0.5)", (day(24),))
        con.execute("insert into verifications(reading_id, cam, resort, ts, phase, model, created) "
                    "values (?, 'new-1', 'new', ?, 'initial', 'claude-sonnet-5-5', ?)", (i, day(24), day(24)))
    found, line = health.spend_findings(con, NOW)
    assert "Model spend 2026-11-24: $8.00 (recurring $2.00, one-time onboarding $6.00, lab $0.00)" in line
    assert "7-day recurring average $2.00/day" in line and found == []


def test_spend_cap_and_budget_flagged():
    con = _con()
    for d in range(1, 8):
        con.execute("insert into calls(ts, kind, model, cost) values (?, 'read', 'claude-haiku-5-5', 3.5)", (_t(24 * d),))
    con.execute("insert into calls(ts, kind, model, cost) values (?, 'read', 'claude-haiku-5-5', 8.0)", (_t(24),))
    keys = {f.key for f in health.spend_findings(con, NOW)[0]}
    assert {"spend_cap", "spend_budget"} <= keys


def test_duplicate_cams_flagged_but_not_dark_lookalikes():
    con, reg = _con(), _reg()
    for h in range(10):
        ts = _t(h * 3)
        con.execute("insert into frames(cam, ts, phash, gate_status) values ('alpha-1', ?, 'ffff0000ffff0000', 'pass')", (ts,))
        con.execute("insert into frames(cam, ts, phash, gate_status) values ('alpha-2', ?, 'ffff0000ffff0001', 'pass')", (ts,))
        # beta: identical only in the dark (gate fail), different by day
        con.execute("insert into frames(cam, ts, phash, gate_status) values ('beta-1', ?, '0000000000000000', 'fail')", (ts,))
        con.execute("insert into frames(cam, ts, phash, gate_status) values ('beta-2', ?, '0000000000000000', 'fail')", (ts,))
    keys = {f.key for f in health.dup_findings(reg, con, NOW)}
    assert keys == {"dup:alpha-2"}


def test_lab_spend_imported_once_and_kept_out_of_recurring(tmp_path):
    from snowcam import labspend
    con = _con()
    calls = [(_t(24), "read", "claude-sonnet-5-5", 100, 10, 0, 0, 0.75), (_t(24), "check", "claude-haiku-5-5", 50, 5, 0, 0, 0.25)]
    labspend.write(tmp_path / "out", calls, "prompt_experiment")
    (tmp_path / "lc").mkdir()
    (tmp_path / "out" / "calls.json").rename(tmp_path / "lc" / "123.json")
    (tmp_path / "lc" / "bad.json").write_text("{")
    assert labspend.import_dir(con, tmp_path / "lc") == (1, 1.0)
    assert labspend.import_dir(con, tmp_path / "lc") == (0, 0.0)  # once only
    assert labspend.import_dir(con, tmp_path / "missing") == (0, 0.0)
    assert {r[0] for r in con.execute("select kind from calls")} == {"lab"}
    con.execute("insert into calls(ts, kind, model, cost) values (?, 'read', 'claude-haiku-5-5', 2.0)", (_t(24),))
    found, line = health.spend_findings(con, NOW)
    assert "$3.00 (recurring $2.00, one-time onboarding $0.00, lab $1.00)" in line


def test_no_read_at_stake_only_resort_explained_while_api_off():
    cams = [Cam(id="gamma-stake", name="Stake", feed="still", role="stake", resort_id="gamma", resort_name="Gamma",
                lat=0, lon=0, tz="America/New_York", url="x")]
    reg = Registry(cams=cams, resorts={"gamma": {"name": "Gamma"}})
    con = _con()
    con.execute("insert into readings(cam, ts, model) values ('gamma-stake', ?, 'claude-sonnet-5-5')", (_t(30),))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    msg = [f.line for f in found if f.key == "no_read:gamma"][0]
    assert "Expected" not in msg
    con.execute("create table if not exists api_state (key text primary key, value text)")
    con.execute("insert into api_state values ('off_until', ?)", ((NOW + timedelta(hours=3)).isoformat(),))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    msg = [f.line for f in found if f.key == "no_read:gamma"][0]
    assert "stake reads pause while the API is off" in msg


def test_no_read_explained_when_every_cam_is_frozen_resort_side():
    con, reg = _con(), _reg()
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(40),))
    night = json.dumps({"checks": {"dark": {"status": "fail", "note": "sun -30 deg below horizon"},
                                   "stale": {"status": "fail"}}})
    stale = json.dumps({"checks": {"dark": {"status": "fail", "note": "frame too dark"}, "stale": {"status": "fail"}}})
    fresh = json.dumps({"checks": {"stale": {"status": "pass"}}})
    con.execute("insert into frames(cam, ts, phash, gate_status, gates) values ('beta-1', ?, 'old', 'pass', ?)", (_t(34), fresh))
    for h in range(33, 0, -1):
        for cam in ("beta-1", "beta-2"):
            g = night if 8 < h < 20 else stale
            con.execute("insert into frames(cam, ts, phash, gate_status, gates) values (?, ?, ?, 'fail', ?)",
                        (cam, _t(h), "same-" + cam, g))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    msg = [f.line for f in found if f.key == "no_read:beta"][0]
    assert f"same image since {_t(33)[:16]}Z" in msg
    # failed fetches between the frozen frames (timeouts, an HTML page) neither hide nor shorten the freeze
    failed = json.dumps({"checks": {"fetch": {"status": "fail", "note": "not an image (text/html)"}}})
    for t in (_t(20.5), _t(4.5)):
        con.execute("insert into frames(cam, ts, phash, gate_status, gates, error) values ('beta-1', ?, null, 'fail', ?, 'x')",
                    (t, failed))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    assert f"same image since {_t(33)[:16]}Z" in [f.line for f in found if f.key == "no_read:beta"][0]
    # one cam updating in daylight means it is not a resort-side freeze
    con.execute("insert into frames(cam, ts, phash, gate_status, gates) values ('beta-2', ?, 'new', 'pass', ?)", (_t(2), fresh))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    assert "Expected" not in [f.line for f in found if f.key == "no_read:beta"][0]


def test_never_read_new_resort_explained_while_api_off():
    con, reg = _con(), _reg()
    con.execute("create table if not exists api_state (key text primary key, value text)")
    con.execute("insert into api_state values ('off_until', ?)", ((NOW + timedelta(hours=3)).isoformat(),))
    found, _ = health.check(reg, con, runs=None, now=NOW)
    assert "profiles wait for the API" in [f.line for f in found if f.key == "no_read:alpha"][0]


def _runs(steps_by_hour):
    return [{"createdAt": (NOW - timedelta(hours=h)).isoformat().replace("+00:00", "Z"), "url": f"u{h}",
             "conclusion": "failure" if steps else "success", **({"failed_steps": steps} if steps else {})}
            for h, steps in steps_by_hour.items()]


def test_failed_runs_name_their_steps():
    found = {f.key: f.line for f in health.run_findings(_runs({**{h: [] for h in range(1, 13)}, 3: ["Collect"]}), NOW)}
    assert set(found) == {"runs_failed"} and found["runs_failed"].startswith("1 of 12") and "Collect" in found["runs_failed"]
    unknown = [dict(r, failed_steps=None) for r in _runs({h: ["x"] for h in range(1, 13)})]  # the step lookup failed
    assert [f.key for f in health.run_findings(unknown, NOW)] == ["runs_failed"]


def test_feed_age_is_checked_on_what_was_published():
    keys = lambda main, backup: [f.key for f in health.feed_findings({"main": main, "backup": backup}, NOW)]
    assert keys(_t(1), _t(1)) == [] and health.feed_findings(None, NOW) == []
    assert keys(_t(4), _t(100)) == ["feed_backup"]  # dead token: pages fine
    assert keys(_t(5), _t(5)) == ["feed_stale"]
    assert keys(None, None) == ["feed_stale", "feed_backup"]
    con, reg = _con(), _reg()
    found, spend = health.check(reg, con, None, NOW, {"main": _t(30), "backup": _t(1)})
    assert "last written" in health.render(found, spend, NOW) and "`feed_stale`" in health.render(found, spend, NOW)


def test_only_the_backup_push_may_fail_quietly():
    import yaml
    from pathlib import Path
    wf = yaml.safe_load((Path(__file__).parents[1] / ".github/workflows/collect.yml").read_text())
    steps = {s.get("name"): s for s in wf["jobs"]["collect"]["steps"]}
    assert "||" in steps[health.FEED_PUSH_STEP]["run"].split("agarg21/snowcam-feed main")[1]
    main = steps["Publish the feed copy in this repo"]
    assert "||" not in main["run"] and not main.get("continue-on-error")


def test_feed_push_step_name_matches_the_workflow():
    from pathlib import Path
    wf = (Path(__file__).parents[1] / ".github/workflows/collect.yml").read_text()
    assert f"- name: {health.FEED_PUSH_STEP}\n" in wf


def test_api_off_collapses_paused_checks_and_stakes():
    con, reg = _con(), _reg()
    for i, status in ((1, "pass"), (2, "fail")):
        reg.cams.append(Cam(id=f"beta-stake{i}", name=f"Stake {i}", feed="still", role="stake", resort_id="beta",
                            resort_name="Beta", lat=0, lon=0, tz="America/New_York", url="x"))
        for h in range(10):
            con.execute("insert into frames(cam, ts, gate_status, gates) values (?, ?, ?, '{}')",
                        (f"beta-stake{i}", _t(h * 3), status))
    con.execute("insert into readings(cam, ts, model) values ('beta-1', ?, 'claude-haiku-5-5')", (_t(100),))
    on = {f.key for f in health.check(reg, con, runs=None, now=NOW)[0]}
    assert {"stalled:beta", "cam:beta-stake1", "cam:beta-stake2"} <= on
    con.execute("create table if not exists api_state (key text primary key, value text)")
    con.execute("insert into api_state values ('off_until', ?)", (_t(1),))  # just lapsed, next probe pending
    off = {f.key for f in health.check(reg, con, runs=None, now=NOW)[0]}
    assert {"stalled:api-off", "cam:stakes-api-off", "cam:beta-stake2"} <= off
    assert not {"stalled:beta", "cam:beta-stake1"} & off


def test_stake_with_a_cleared_profile_is_still_a_stake():
    con, reg = _con(), _reg()
    cam = next(c for c in reg.cams if c.id == "alpha-2")
    cam.role, cam.describe = "trail", ""
    assert not health._is_stake(con, cam)
    con.execute("insert into readings(cam, ts, model, fields) values ('alpha-2', ?, 'claude-sonnet-5-5', ?)",
                (_t(400), json.dumps({"stake_new_snow": {"value": "0", "conf": 1}})))
    assert health._is_stake(con, cam)
    cam.describe = "a groomed run"  # its new profile says view
    assert not health._is_stake(con, cam)


def test_dead_address_says_so():
    con, reg = _con(), _reg()
    con.execute("insert into frames(cam, ts, gate_status, gates) values ('alpha-2', ?, 'pass', '{}')", (_t(80),))
    for h in range(10):
        con.execute("insert into frames(cam, ts, gate_status, gates, error) values ('alpha-2', ?, 'fail', ?, 'http 404')",
                    (_t(h * 3), json.dumps({"checks": {"fetch": {"status": "fail"}}})))
    line = next(f.line for f in health.cam_findings(reg, con, NOW) if f.key == "cam:alpha-2")
    assert "http 404 every time" in line and _t(80)[:16] in line and "new address" in line
