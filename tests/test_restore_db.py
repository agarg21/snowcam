"""12-18 20:17Z: a failed fetch of the data branch went unseen and an empty database was saved over the real one."""
import gzip
import os
import sqlite3
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / ".github/scripts"


def git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


def sh(name, cwd):
    return subprocess.run(["bash", str(SCRIPTS / name)], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, "FETCH_TRIES": "2", "FETCH_WAIT": "0"})


def make_db(path, n):
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.execute("create table readings (id integer)")
    con.executemany("insert into readings values (?)", [(i,) for i in range(n)])
    con.commit()
    con.close()


def checkout(tmp, readings):
    """A fresh runner checkout whose origin has a `data` branch holding `readings` rows (None: no such branch)."""
    origin, work = tmp / "origin", tmp / "work"
    origin.mkdir()
    git("init", "-q", "-b", "main", cwd=origin)
    git("commit", "-q", "--allow-empty", "-m", "x", cwd=origin)
    if readings is not None:
        git("checkout", "-q", "--orphan", "data", cwd=origin)
        make_db(tmp / "s.db", readings)
        (origin / "snowcam.db.gz").write_bytes(gzip.compress((tmp / "s.db").read_bytes()))
        git("add", "-A", cwd=origin)
        git("commit", "-qm", "data", cwd=origin)
        git("checkout", "-q", "main", cwd=origin)
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "main", f"file://{origin}", str(work)], check=True)
    return work


def test_restores_and_passes_when_nothing_is_lost(tmp_path):
    work = checkout(tmp_path, 5)
    r = sh("restore-db.sh", work)
    assert r.returncode == 0, r.stderr
    assert "5 readings" in r.stdout
    assert sh("check-db.sh", work).returncode == 0
    make_db(work / "data/snowcam.db", 8)
    assert "(3 new)" in sh("check-db.sh", work).stdout


def test_failed_fetch_fails_the_restore(tmp_path):
    work = checkout(tmp_path, None)
    r = sh("restore-db.sh", work)
    assert r.returncode != 0
    assert "could not fetch" in r.stderr
    assert not (work / "data/snowcam.db").exists()


def test_empty_database_on_the_branch_is_refused(tmp_path):
    assert sh("restore-db.sh", checkout(tmp_path, 0)).returncode != 0


def test_smaller_database_is_never_saved(tmp_path):
    work = checkout(tmp_path, 5)
    assert sh("restore-db.sh", work).returncode == 0
    make_db(work / "data/snowcam.db", 4)
    assert sh("check-db.sh", work).returncode != 0


def test_no_restore_means_no_save(tmp_path):
    (tmp_path / "data").mkdir()
    make_db(tmp_path / "data/snowcam.db", 3)
    assert sh("check-db.sh", tmp_path).returncode != 0


def test_workflows_fetch_the_database_only_through_the_script():
    for f in (SCRIPTS.parent / "workflows").glob("*.yml"):
        assert "fetch origin data" not in f.read_text(), f.name
