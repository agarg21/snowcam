import json
import sqlite3
from datetime import datetime, timezone

from snowcam import store

FULL = {"status": "pass",
        "checks": {"dark": {"status": "pass", "value": 20.1, "note": ""},
                   "visibility": {"status": "fail", "value": 0.2, "note": "fog"},
                   "moved": {"status": "pass", "value": 0.03, "note": ""}},
        "metrics": {"saturation": 80.0, "brightness": 130.0, "sharpness": 900.0, "edges": 55.9,
                    "sun_elevation": 20.1, "edge_ratio": 0.2}}


def _db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(store.SCHEMA)
    return con


def test_slim_keeps_what_later_code_reads():
    g = json.loads(store.slim_gates(json.dumps(FULL)))
    assert g["status"] == "pass"
    assert g["metrics"] == {"sun_elevation": 20.1, "edges": 55.9, "edge_ratio": 0.2}
    assert g["checks"] == {"visibility": {"status": "fail", "value": 0.2}}
    assert store.slim_gates(json.dumps(g)) == json.dumps(g)  # idempotent
    assert store.slim_gates(None) is None


def test_slim_old_gates_only_touches_frames_before_the_cutoff_day():
    con = _db()
    now = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    for ts in ("2026-12-06T23:59:00+00:00", "2026-12-07T00:01:00+00:00", "2026-12-10T08:00:00+00:00"):
        store.insert_frame(con, "c", datetime.fromisoformat(ts), None, "h", None, "pass", FULL)
    assert store.slim_old_gates(con, now, vacuum_min=1) == 1
    rows = {r["ts"][:10]: json.loads(r["gates"]) for r in con.execute("select ts, gates from frames")}
    assert rows["2026-12-06"].get("slim") == 1
    assert "slim" not in rows["2026-12-07"] and "brightness" in rows["2026-12-07"]["metrics"]
    assert store.slim_old_gates(con, now) == 0  # already slim rows are skipped
