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
