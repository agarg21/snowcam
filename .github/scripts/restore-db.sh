#!/usr/bin/env bash
# Fetch the `data` branch and restore data/snowcam.db from it.
# Since 12-01 the branch holds snowcam.db.gz: the raw database passed GitHub's 100 MB file limit
# (collect 46685939205 and 46689283468 could not save). The plain snowcam.db is still read if present.
# Fails loudly instead of leaving an empty database that a later save would push over the real one.
# 12-18 20:17Z (collect 50380002777): the fetch was `git fetch ... || true` in the workflow. It hung 5 minutes,
# failed unseen, and the pass saved an empty database over the real one. So the fetch lives here, with
# retries, and a fetch that never works fails the pass.
# FETCH_TRIES, FETCH_TIMEOUT and FETCH_WAIT (seconds) are for tests.
set -euo pipefail
mkdir -p data
tries=${FETCH_TRIES:-3}
fetched=
for i in $(seq "$tries"); do
  if timeout "${FETCH_TIMEOUT:-100}" git fetch -q --depth 1 origin +refs/heads/data:refs/heads/data; then
    fetched=1; break
  fi
  echo "fetching the data branch failed (try $i of $tries)" >&2
  [ "$i" = "$tries" ] || sleep "${FETCH_WAIT:-10}"
done
[ -n "$fetched" ] || { echo "::error::could not fetch the data branch; nothing restored" >&2; exit 1; }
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
if ok != "ok" or not n:
    sys.exit(1)
open("data/restored_readings", "w").write(str(n))   # check-db.sh compares the pass's result with this
PY
