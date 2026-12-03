"""Lab-run model spend in the calls table (owner 12-03: Console 12-02 $6.46 vs calls $4.23).

Lab workflows (lab-prompt, lab-cost) call the API from their own runners and never save the
database, so their spend was missing from the meter. Each lab run now writes `calls.json`
(rows in calls-table order, kind "lab") and pushes it to the `labcost` branch as
`<run_id>.json`; collect imports new files into `calls` once (table lab_imports).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

COLS = ("ts", "kind", "model", "input_tokens", "output_tokens", "cache_read", "cache_write", "cost")


def rows_from_calls(calls: list[tuple]) -> list[list]:
    """reader.CALLS tuples -> rows with kind 'lab'."""
    return [[c[0], "lab", c[2], *c[3:8]] for c in calls]


def write(out_dir: str | Path, calls: list[tuple], source: str) -> Path:
    """Write this process's reader.CALLS as calls.json for the labcost branch."""
    rows = rows_from_calls(calls)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    p = out / "calls.json"
    p.write_text(json.dumps({"source": source, "cost": round(sum(r[7] for r in rows), 4), "rows": rows}))
    return p


def record_on_exit(out_dir: str | Path, source: str) -> None:
    """Write calls.json when the lab process exits, also after an error part-way (spend still happened)."""
    import atexit

    from . import reader
    atexit.register(lambda: write(out_dir, reader.CALLS, source))


def import_dir(con, path: str | Path) -> tuple[int, float]:
    """Insert rows of not-yet-imported `<run_id>.json` files into calls. Returns (files, $)."""
    con.execute("create table if not exists lab_imports (name text primary key, ts text, rows integer, cost real)")
    done = {r[0] for r in con.execute("select name from lab_imports")}
    files, usd = 0, 0.0
    for f in sorted(Path(path).glob("*.json")) if Path(path).is_dir() else []:
        if f.name in done:
            continue
        try:
            rows = [r for r in json.loads(f.read_text())["rows"] if len(r) == len(COLS)]
        except (ValueError, KeyError, TypeError):
            print(f"lab spend: unreadable {f.name}, skipped")
            continue
        con.executemany(f"insert into calls({', '.join(COLS)}) values ({', '.join('?' * len(COLS))})",
                        [[r[0], "lab", *r[2:]] for r in rows])
        cost = sum(float(r[7] or 0) for r in rows)
        con.execute("insert into lab_imports values (?,?,?,?)",
                    (f.name, datetime.now(timezone.utc).isoformat(timespec="seconds"), len(rows), cost))
        files, usd = files + 1, usd + cost
    con.commit()
    return files, usd
