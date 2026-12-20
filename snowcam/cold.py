"""S8 (12-20): old rows leave the live database, which every pass downloads, packs and uploads whole.

The packed database grew 1.2 MB a day and would have passed GitHub's 100 MB file limit in mid February. Rows
that no pass reads after COLD_DAYS move, one file per UTC day, to this repo's `cold` branch (days/YYYY-MM-DD.db.gz).
Nothing is thrown away: `merge` puts the days back into a copy of the database for lab work.

Stays in the live database: readings, verifications, calls, profiles, publish states (read over the whole season),
and each cam's newest good frame (health names its date for dead cams) and newest read frame (the skip rules compare
with it).

.github/scripts/cold-days.sh runs this: a day's rows are deleted only after its file is on the branch, and only the
rows that file holds."""
from __future__ import annotations

import gzip
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .store import NOT_HELD

# The longest window in the pass and health code is 14 days (student.report).
COLD_DAYS = 21
MIN_ROWS = 500   # a day with fewer movable rows is only leftovers (newest good frames of dead cams)
MAX_DAYS = 10    # per pass, so the first run stays short
# table -> (time column, rows of a day that may move)
TABLES = {
    "frames": ("ts", "id not in (select id from (select id, max(ts) from main.frames where error is null group by cam)) and id not in "
                     f"(select frame_id from (select frame_id, max(ts) from main.readings where {NOT_HELD} group by cam) "
                     "where frame_id is not null)"),
    "resort_state": ("ts", "1"),
    "skips": ("ts", "1"),
    "student_preds": ("ts", "1"),
    "weather_hours": ("hour", "1"),
}


def _tables(con) -> dict[str, tuple[str, str]]:
    have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    return {t: v for t, v in TABLES.items() if t in have}


def _next(day: str) -> str:
    return (datetime.fromisoformat(day) + timedelta(days=1)).strftime("%Y-%m-%d")


def due(con, now: datetime, days: int = COLD_DAYS, min_rows: int = MIN_ROWS, limit: int = MAX_DAYS) -> list[str]:
    """UTC days older than `days` that still have rows to move, oldest first."""
    cut = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    n: dict[str, int] = {}
    for t, (col, where) in _tables(con).items():
        for d, k in con.execute(f"select substr({col},1,10), count(*) from {t} where {col}<? and {where} group by 1", (cut,)):
            n[d] = n.get(d, 0) + k
    return sorted(d for d, k in n.items() if k >= min_rows)[:limit]


def write(con, day: str, out: Path) -> dict[str, int]:
    """Copy the day's movable rows to `out` (gzipped SQLite, same table definitions)."""
    counts = {}
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "day.db"
        sqlite3.connect(raw).close()
        con.execute("attach ? as cold", (str(raw),))
        try:
            for t, (col, where) in _tables(con).items():
                sql = con.execute("select sql from sqlite_master where type='table' and name=?", (t,)).fetchone()[0]
                con.execute("create table cold." + sql[sql.lower().index("table") + 5:].strip())
                counts[t] = con.execute(f"insert into cold.{t} select * from main.{t} where {col}>=? and {col}<? and {where}",
                                        (day, _next(day))).rowcount
            con.commit()
        finally:
            con.execute("detach cold")
        with open(raw, "rb") as f, gzip.GzipFile(out, "wb", compresslevel=9, mtime=0) as g:
            shutil.copyfileobj(f, g)
    return counts


def _open(f: Path, tmp: str) -> Path:
    raw = Path(tmp) / "day.db"
    with gzip.open(f, "rb") as g, open(raw, "wb") as o:
        shutil.copyfileobj(g, o)
    ok = sqlite3.connect(raw).execute("pragma quick_check").fetchone()[0]
    if ok != "ok":
        raise ValueError(f"{f}: {ok}")
    return raw


def _same(con, t: str) -> str:
    """Join on every column, so a row that changed after its file was written is never deleted."""
    cols = [r[1] for r in con.execute(f"pragma table_info({t})")]
    return " and ".join(f"c.{c} is {t}.{c}" for c in cols)


def prune(con, f: Path) -> int:
    """Delete from the live database exactly the rows the day file holds."""
    n = 0
    with tempfile.TemporaryDirectory() as tmp:
        con.execute("attach ? as cold", (str(_open(f, tmp)),))
        try:
            for (t,) in con.execute("select name from cold.sqlite_master where type='table'").fetchall():
                key = "(resort, hour)" if t == "weather_hours" else "id"
                pick = key.strip("()")
                if t != "weather_hours":
                    con.execute(f"create unique index if not exists cold.{t}_id on {t}(id)")
                n += con.execute(f"delete from main.{t} where {key} in (select {pick} from cold.{t}) and exists "
                                 f"(select 1 from cold.{t} c where {_same(con, t)})").rowcount
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.execute("detach cold")
    return n


def merge(con, files: list[Path]) -> int:
    """Put day files back into a copy of the database (lab work over older days)."""
    n = 0
    for f in files:
        with tempfile.TemporaryDirectory() as tmp:
            con.execute("attach ? as cold", (str(_open(f, tmp)),))
            for (t,) in con.execute("select name from cold.sqlite_master where type='table'").fetchall():
                n += con.execute(f"insert or ignore into main.{t} select * from cold.{t}").rowcount
            con.commit()
            con.execute("detach cold")
    return n


def main(argv: list[str]) -> None:
    """due DB | write DB DAY OUT | prune DB FILE... | merge DB FILE..."""
    cmd, db, rest = argv[0], argv[1], argv[2:]
    if not Path(db).is_file():
        sys.exit(f"no database at {db}")
    con = sqlite3.connect(db)
    if cmd == "due":
        print("\n".join(due(con, datetime.now(timezone.utc))))
    elif cmd == "write":
        print(f"cold {rest[0]}:", write(con, rest[0], Path(rest[1])))
    elif cmd == "prune":
        print(f"cold: {sum(prune(con, Path(f)) for f in rest)} rows moved out of the live database")
        con.execute("vacuum")
    elif cmd == "merge":
        print(f"cold: {merge(con, [Path(f) for f in rest])} rows put back")
    else:
        sys.exit(main.__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
