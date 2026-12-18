#!/usr/bin/env bash
# Before the database is saved or a feed is built from it: it must still hold what this pass restored.
# Second lock behind restore-db.sh (12-18: an empty database was saved over the real one, and its feed
# had 0 published resorts). Readings are only ever added, so a drop means something is wrong.
set -euo pipefail
python3 - <<'PY'
import pathlib, sqlite3, sys
try:
    before = int(pathlib.Path("data/restored_readings").read_text())
    now = sqlite3.connect("file:data/snowcam.db?mode=ro", uri=True).execute("select count(*) from readings").fetchone()[0]
except (OSError, ValueError, sqlite3.Error) as e:
    sys.exit(f"::error::database not saved: {e}")
if before < 1 or now < before:
    sys.exit(f"::error::database not saved: {now} readings, {before} were restored")
print(f"database ok: {now} readings ({now - before} new)")
PY
