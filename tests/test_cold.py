"""S8 (12-20): old days move to the cold branch; nothing is lost and nothing the passes read goes."""
import os
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from snowcam import cold, store

ROOT = Path(__file__).parents[1]
NOW = datetime.now(timezone.utc)


def day(back):
    return (NOW - timedelta(days=back)).strftime("%Y-%m-%d")


def live(path):
    """40 days; 300 frames and 300 fused states a day. `dead` last sent an image, and was last read, 30 days ago."""
    con = sqlite3.connect(path)
    con.executescript(store.SCHEMA)
    con.execute("create table weather_hours (resort text, hour text, snow_mm real, fetched text, primary key (resort, hour))")
    for b in range(40, 0, -1):
        for i in range(300):
            ts = f"{day(b)}T{i // 60:02d}:{i % 60:02d}:00+00:00"
            cam = "dead" if i % 2 and b >= 30 else "cam"
            fid = con.execute("insert into frames(cam, ts, gate_status, gates) values (?,?,'pass','{\"a\":1}')", (cam, ts)).lastrowid
            con.execute("insert into resort_state(resort, ts, fused) values ('r',?,null)", (ts,))
            if i < 10:
                con.execute("insert into readings(frame_id, cam, ts, fields) values (?,?,?,'{}')", (fid, cam, ts))
        con.execute("insert into weather_hours values ('r',?,0.5,'x')", (f"{day(b)}T00:00:00+00:00",))
    con.commit()
    return con


def rows(con):
    return {t: con.execute(f"select * from {t} order by 1, 2").fetchall()
            for (t,) in con.execute("select name from sqlite_master where type='table'").fetchall()}


def script(db, base):
    return subprocess.run(["bash", str(ROOT / ".github/scripts/cold-days.sh"), str(db), "o/r", "cold"], cwd=ROOT,
                          capture_output=True, text=True, env={**os.environ, "GIT_BASE": str(base), "GH_TOKEN": "x"})


def remote(tmp):
    subprocess.run(["git", "init", "-q", "--bare", str(tmp / "o/r.git")], check=True)
    return tmp / "o/r.git"


def days_on(bare):
    out = subprocess.run(["git", "ls-tree", "--name-only", "cold", "days/"], cwd=bare, capture_output=True, text=True).stdout
    return [x[5:15] for x in out.split()]


def test_old_days_move_and_come_back_whole(tmp_path):
    con = live(tmp_path / "s.db")
    before, bare = rows(con), remote(tmp_path)
    con.close()
    for n in (10, 19):  # MAX_DAYS a pass; the second one adds to the branch the first one made
        r = script(tmp_path / "s.db", tmp_path)
        assert r.returncode == 0, r.stderr
        assert len(days_on(bare)) == n
    assert "nothing due" in script(tmp_path / "s.db", tmp_path).stdout
    con = sqlite3.connect(tmp_path / "s.db")
    after = rows(con)
    assert after["readings"] == before["readings"]
    assert min(r[2] for r in after["resort_state"])[:10] == day(21)
    # the dead cam keeps its newest good frame and its newest read frame
    old = [r for r in after["frames"] if r[2][:10] < day(21)]
    assert {r[1] for r in old} == {"dead"} and len(old) == 2
    con.row_factory = sqlite3.Row
    assert store.last_read_frame(con, "dead")["ts"][:10] == day(30)
    con.row_factory = None
    files = []
    for d in days_on(bare):
        f = tmp_path / f"{d}.db.gz"
        f.write_bytes(subprocess.run(["git", "show", f"cold:days/{d}.db.gz"], cwd=bare, check=True, capture_output=True).stdout)
        files.append(f)
    cold.merge(con, files)
    assert rows(con) == before


def test_refused_push_deletes_nothing(tmp_path):
    con = live(tmp_path / "s.db")
    before, bare = rows(con), remote(tmp_path)
    hook = bare / "hooks/pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert script(tmp_path / "s.db", tmp_path).returncode != 0
    assert rows(con) == before
    hook.unlink()
    assert script(tmp_path / "s.db", tmp_path).returncode == 0


def test_day_already_on_the_branch_is_deleted_from_that_copy(tmp_path):
    """The pass that wrote a day died before its database was saved: the next one deletes, and writes nothing new."""
    con = live(tmp_path / "s.db")
    bare = remote(tmp_path)
    con.close()
    saved = (tmp_path / "s.db").read_bytes()
    assert script(tmp_path / "s.db", tmp_path).returncode == 0
    head = subprocess.run(["git", "rev-parse", "cold"], cwd=bare, capture_output=True, text=True).stdout
    (tmp_path / "s.db").write_bytes(saved)
    r = script(tmp_path / "s.db", tmp_path)
    assert r.returncode == 0 and "rows moved out" in r.stdout
    assert subprocess.run(["git", "rev-parse", "cold"], cwd=bare, capture_output=True, text=True).stdout == head


def test_a_row_changed_since_its_file_was_written_stays(tmp_path):
    con = live(tmp_path / "s.db")
    f = tmp_path / "d.gz"
    cold.write(con, day(35), f)
    con.execute("update resort_state set fused='{}' where ts=?", (f"{day(35)}T00:05:00+00:00",))
    con.commit()
    cold.prune(con, f)
    assert con.execute("select count(*) from resort_state where substr(ts,1,10)=?", (day(35),)).fetchone()[0] == 1


def test_every_moved_table_is_outside_the_windows_the_passes_read():
    from snowcam import student
    import inspect
    assert inspect.signature(student.report).parameters["days"].default < cold.COLD_DAYS
