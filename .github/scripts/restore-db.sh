#!/usr/bin/env bash
# Restore data/snowcam.db from the local `data` branch (fetch it first: git fetch origin data:data).
# Since 12-01 the branch holds snowcam.db.gz: the raw database passed GitHub's 100 MB file limit
# (collect 46685939205 and 46689283468 could not save). The plain snowcam.db is still read if present.
# Fails loudly instead of leaving an empty database that a later save would push over the real one.
set -euo pipefail
mkdir -p data
if git cat-file -e data:snowcam.db.gz 2>/dev/null; then
  git show data:snowcam.db.gz | gunzip > data/snowcam.db
elif git cat-file -e data:snowcam.db 2>/dev/null; then
  git show data:snowcam.db > data/snowcam.db
else
  echo "::error::no snowcam.db(.gz) on the data branch" >&2
  exit 1
fi
python3 - <<'PY'
import sqlite3, sys
con = sqlite3.connect("data/snowcam.db")
ok = con.execute("pragma quick_check").fetchone()[0]
n = con.execute("select count(*) from readings").fetchone()[0]
print(f"restored data/snowcam.db: quick_check {ok}, {n} readings")
sys.exit(0 if ok == "ok" and n > 0 else 1)
PY
