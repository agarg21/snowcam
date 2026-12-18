"""SQLite + frame files. Frames are private working data, never served publicly."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from .config import ROOT

DATA = ROOT / "data"
FRAMES = DATA / "frames"
REFS = DATA / "refs"
DB_PATH = DATA / "snowcam.db"
STORE_MAX_W = 1280  # downscale on save; enough for the reader, keeps storage small

SCHEMA = """
create table if not exists calls (
  id integer primary key,
  ts text not null,
  kind text not null,
  model text not null,
  input_tokens integer,
  output_tokens integer,
  cache_read integer,
  cache_write integer,
  cost real
);

create table if not exists skips (
  id integer primary key,
  ts text not null,
  cam text not null,
  frame_id integer,
  reason text not null,
  model text,
  est_cost real,
  detail text
);

create table if not exists frames (
  id integer primary key,
  cam text not null,
  ts text not null,
  path text,
  phash text,
  width integer, height integer,
  gate_status text,
  gates json,
  error text
);
create index if not exists frames_cam_ts on frames(cam, ts);
create table if not exists readings (
  id integer primary key,
  frame_id integer references frames(id),
  cam text, ts text,
  model text, prompt_version text,
  fields json, notes text, raw json,
  created text
);
create index if not exists readings_cam_ts on readings(cam, ts);
create table if not exists resort_state (
  id integer primary key,
  resort text, ts text,
  verdict text, line text, fused json
);
create table if not exists cam_profiles (
  cam text primary key, profile json, model text, created text
);
create table if not exists labels (
  id integer primary key,
  frame_id integer references frames(id),
  field text, value text, labeler text, created text
);
"""


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


# S8 (12-10): frames.gates was a third of the raw database. Frames older than SLIM_DAYS keep only what
# later code and lab analyses read: status, sun_elevation/edges/edge_ratio (auto-reference, student shadow,
# archive) and the non-passing checks with their values (health and gate audits). Every window that needs
# full gates (moved reset 30 h, health 24 h, archive and skip reasons this pass) is far shorter.
SLIM_DAYS = 3
SLIM_METRICS = ("sun_elevation", "edges", "edge_ratio")
SLIM_VACUUM_MIN = 500  # rows; the first pass of each UTC day slims a day of frames and vacuums once


def slim_gates(gates_json: str | None) -> str | None:
    if not gates_json:
        return gates_json
    g = json.loads(gates_json)
    if g.get("slim"):
        return gates_json
    m = g.get("metrics") or {}
    out = {"status": g.get("status"), "metrics": {k: m[k] for k in SLIM_METRICS if k in m}}
    checks = {k: {"status": c.get("status"), "value": c.get("value")}
              for k, c in (g.get("checks") or {}).items() if isinstance(c, dict) and c.get("status") != "pass"}
    if checks:
        out["checks"] = checks
    out["slim"] = 1
    return json.dumps(out, separators=(",", ":"))


def slim_old_gates(con, now: datetime, days: int = SLIM_DAYS, vacuum_min: int = SLIM_VACUUM_MIN) -> int:
    """Slim gates JSON on frames from before the UTC day `days` ago. Returns rows slimmed."""
    cut = (now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days)).isoformat()
    rows = con.execute("select id, gates from frames where ts<? and gates is not null and gates not like '%\"slim\"%'",
                       (cut,)).fetchall()
    con.executemany("update frames set gates=? where id=?", [(slim_gates(r[1]), r[0]) for r in rows])
    con.commit()
    if len(rows) >= vacuum_min:
        con.execute("vacuum")
    return len(rows)


def save_frame_image(cam_id: str, ts: datetime, im: Image.Image, suffix: str = "") -> Path:
    d = FRAMES / cam_id / ts.strftime("%Y%m%d")
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{ts.strftime('%H%M%S')}{suffix}.jpg"
    if im.width > STORE_MAX_W:
        im = im.resize((STORE_MAX_W, int(im.height * STORE_MAX_W / im.width)))
    im.save(p, quality=85)
    return p


def insert_frame(con, cam_id, ts, path, phash, size, gate_status, gates, error=None) -> int:
    cur = con.execute(
        "insert into frames(cam, ts, path, phash, width, height, gate_status, gates, error) values (?,?,?,?,?,?,?,?,?)",
        (cam_id, ts.isoformat(), str(path) if path else None, phash, size[0] if size else None,
         size[1] if size else None, gate_status, json.dumps(gates) if gates else None, error),
    )
    con.commit()
    return cur.lastrowid


def recent_hashes(con, cam_id: str, n: int = 5) -> list[str]:
    rows = con.execute(
        "select phash from frames where cam=? and phash is not null order by ts desc limit ?", (cam_id, n)
    ).fetchall()
    return [r["phash"] for r in rows]


def recent_edges(con, cam_id: str, n: int = 5) -> list[float | None]:
    """The edge value of the same frames as recent_hashes (the stale gate compares both)."""
    rows = con.execute(
        "select json_extract(gates, '$.metrics.edges') e from frames where cam=? and phash is not null order by ts desc limit ?",
        (cam_id, n)).fetchall()
    return [r["e"] for r in rows]


# A read from a frame the visibility gate held (student.held_fields, 12-18) has only snow cover and snow guns: it stands for its own pass,
# but is never carried over a skipped frame, and never the reason to skip one.
HELD_NOTE = "held frame"
NOT_HELD = f"coalesce(notes, '') not like '{HELD_NOTE}%'"


def last_read_frame(con, cam_id: str):
    return con.execute(
        "select f.* , r.fields, r.ts as read_ts from readings r join frames f on f.id=r.frame_id "
        f"where r.cam=? and {NOT_HELD} order by r.ts desc limit 1", (cam_id,)  # skipped frames add no reading
    ).fetchone()


CARRY_MAX_H = 3.0


def current_reading(con, cam_id: str, since: str, carry_since: str):
    """The reading that stands for this cam now: one taken since `since`, or, when this window's frame
    was skipped as the same view or calm weather, the last reading since `carry_since` (at most
    CARRY_MAX_H old). Fusion and the feed both use this, so a carried read counts the same in both
    (12-06: the feed counted only fresh reads and published fusion's unchecked line instead)."""
    rd = con.execute("select ts, fields from readings where cam=? and ts>=? order by ts desc limit 1",
                     (cam_id, since)).fetchone()
    if not rd and con.execute("select 1 from skips where cam=? and reason in ('same','calm') and ts>=?",
                              (cam_id, since)).fetchone():
        rd = con.execute(f"select ts, fields from readings where cam=? and ts>=? and {NOT_HELD} order by ts desc limit 1",
                         (cam_id, carry_since)).fetchone()
    return rd


def insert_reading(con, frame_id, cam_id, ts, model, prompt_version, fields, notes, raw) -> int:
    cur = con.execute(
        "insert into readings(frame_id, cam, ts, model, prompt_version, fields, notes, raw, created) values (?,?,?,?,?,?,?,?,?)",
        (frame_id, cam_id, ts, model, prompt_version, json.dumps(fields), notes, json.dumps(raw), datetime.now().isoformat()),
    )
    con.commit()
    return cur.lastrowid


def reference_path(cam_id: str) -> Path:
    return REFS / cam_id / "clear.jpg"


def offline_hashes() -> list[str]:
    """Perceptual hashes of known "cam is down" slates: the tracked list, plus any kept with the data."""
    out = []
    for p in (Path(__file__).with_name("offline_hashes.txt"), DATA / "offline_hashes.txt"):
        if p.exists():
            out += [h for l in p.read_text().splitlines() if (h := l.split("#")[0].strip())]
    return out


def flush_calls(con) -> int:
    from . import reader
    rows, reader.CALLS[:] = list(reader.CALLS), []
    con.executemany("insert into calls(ts, kind, model, input_tokens, output_tokens, cache_read, cache_write, cost) "
                    "values (?,?,?,?,?,?,?,?)", rows)
    con.commit()
    return len(rows)
