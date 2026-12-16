import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / ".github/scripts/publish-feed.sh"


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def publish(tmp, text, repo="me/repo"):
    f = tmp / "c.json"
    f.write_text(text)
    return subprocess.run(["bash", str(SCRIPT), str(f), repo, "feed"], capture_output=True, text=True,
                          env={**os.environ, "GIT_BASE": f"file://{tmp}"})


def test_creates_branch_then_fast_forwards(tmp_path):
    bare = tmp_path / "me/repo.git"
    git("init", "-q", "--bare", str(bare))
    for text in ("one", "two", "two"):
        r = publish(tmp_path, text)
        assert r.returncode == 0, r.stderr
    assert "unchanged" in r.stdout
    assert git("show", "feed:conditions.json", cwd=bare) == "two"
    assert git("rev-list", "--count", "feed", cwd=bare).strip() == "2"  # history kept, no empty commit


def test_refused_repo_fails(tmp_path):
    assert publish(tmp_path, "one", "me/none").returncode != 0


def test_no_read_line_is_plain_words_without_cam_ids_or_gate_notes():
    # 12-16: resort pages printed "Jay Peak: no clear view right now (6526ffaa1c3bd6b512d2585d visibility: fog,
    # whiteout or blocked lens (edges far below clear-day reference))."
    from snowcam.feed import NO_READ, NO_READ_LINE, no_read_line
    cam = lambda role, why, name="6526ffaa1c3bd6b512d2585d": {"name": name, "role": role, "read_at": None, "no_read": why}
    assert no_read_line("Jay Peak", [cam("trail", "fogged in"), cam("base", "fogged in")]) == (
        "Jay Peak: no clear view right now (fog, whiteout or a covered lens).")
    assert no_read_line("Okemo", [cam("stake", "not read yet"), cam("summit", "fogged in")]) == (
        "Okemo: no clear view right now (fog, whiteout or a covered lens).")
    assert no_read_line("X", [cam("trail", "dark"), cam("base", "dark"), cam("base", "feed frozen"), cam("summit", "view moved")]
                        ).startswith("X: no clear view right now (dark; ")
    assert no_read_line("Y", [cam("stake", "not read yet")]) == "Y: no clear view right now (not read yet)."
    assert no_read_line("Z", []) == "Z: no clear view right now."
    assert set(NO_READ.values()) | {"no recent frame", "not read yet", "unclear view"} == set(NO_READ_LINE)
