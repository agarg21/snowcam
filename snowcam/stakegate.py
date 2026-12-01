"""Clean-board gate for snow stakes (2026-11-26), in shadow mode.

A fixed region around each stake's lower ruler and board is compared with that cam's own
bare-board frames (normalised cross-correlation of grey levels and edges). A close match means
the board is clean: 0 in. of snow. Bare-board references are added whenever Sonnet reads the
stake as 0 in. with confidence.

Lab test on the saved Sonnet stake readings (stakelab, Nov 15-26, train on each cam's earlier
days, test on its last 40%): 0 of 14 frames with snow on the board were called clean, and 50 of
79 confident 0 in. frames were caught. Shadow mode logs the gate next to every Sonnet stake read;
SKIP stays off until the log shows at least 30 snow-on-board frames and none called clean.

Change gate (12-01, S0b, shadow): the same region is also compared with the frame of this cam's
previous Sonnet stake read (same day/night). A close match (CHANGE_TAU) means the board has not
changed, so a later switch could carry the previous value instead of paying for a read. Lab
(lab/stake_change.py, 808 archived reads, 20 cams, Nov 15-30; first read of each day always read,
none while snow falls): 30% of reads skippable, 9.2% of those 1 in+ off the new Sonnet value (Sonnet
itself reads near-identical boards 1 in+ apart 8% of the time), 2 real missed gains of 239. Shadow
only: the score is logged next to each read; nothing is skipped.

Line gate (12-01, S0b, shadow): snowcam/stakeline.py measures the snow line's height on the ruler
against the cam's clean daylight boards (last LINE_REFS confident 0 in. frames, uint8 gradient maps).
Logged as line_height beside each read; `cli stake-gate` reports how often a read's line was within
LINE_DELTA of the previous read's and how many of those Sonnet put 1 in+ apart. Replay of all 848
archived reads through record() (rolling refs, no morning rule): line alone kept 72% of daylight reads
with 13.7% 1 in+ off; change gate alone 44% / 9.0%; both together 40% / 7.3% (5 gains of 479), under
Sonnet's own 8% on near-identical boards. Switch-on rule unchanged: 100+ matched shadow reads, gains <= 1%.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageFilter

from . import stakeline

ROIS = yaml.safe_load((Path(__file__).parent / "stake_rois.yaml").read_text()) or {}
SIZE = (48, 96)
TAU = 0.80          # lab: highest score of a snow-on-board frame was 0.754
MARGIN = 0.02       # per cam: also above every logged snow-on-board frame
KEEP_REFS = 30
SKIP = False        # shadow mode; see docstring for the switch-on rule
MIN_SNOW_SEEN = 30
CHANGE_TAU = 0.90   # lab 12-01: global score vs the previous read's frame
LINE_REFS = 10      # clean daylight boards kept per cam for the snow-line reference

SCHEMA = """
create table if not exists stake_refs (id integer primary key, cam text not null, night integer not null,
  ts text not null, vec blob not null);
create table if not exists stake_gate_log (id integer primary key, cam text not null, ts text not null,
  frame_id integer, reading_id integer, score real, tau real, clean integer,
  sonnet_inches real, sonnet_conf real);
create table if not exists stake_line_refs (id integer primary key, cam text not null, ts text not null,
  shape text not null, gm blob not null);
create table if not exists stake_last (cam text not null, night integer not null, ts text not null,
  vec blob not null, inches real, primary key (cam, night));
"""


def ensure(con) -> None:
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("pragma table_info(stake_gate_log)")}
    for c in ("change_score", "prev_inches", "line_height", "prev_line_height"):
        if c not in cols:
            con.execute(f"alter table stake_gate_log add column {c} real")


def vec(path: str | Path, roi) -> np.ndarray:
    im = Image.open(path).convert("L")
    w, h = im.size
    x0, y0, x1, y1 = roi
    c = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).resize(SIZE, Image.BILINEAR)
    g = np.asarray(c, dtype=np.float32)
    e = np.asarray(c.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    norm = lambda a: (a - a.mean()) / (a.std() + 1e-6)
    return (np.concatenate([norm(g).ravel(), norm(e).ravel()]) / np.sqrt(2 * g.size)).astype(np.float32)


def tau_for(con, cam: str) -> float:
    m = con.execute("select max(score) from stake_gate_log where cam=? and sonnet_conf>=0.6 and sonnet_inches>0",
                    (cam,)).fetchone()[0]
    return max(TAU, (m + MARGIN) if m is not None else TAU)


def score(con, cam: str, path: str, night: bool) -> tuple[float | None, float]:
    """Best match against the cam's bare-board references, and the threshold for this cam."""
    if cam not in ROIS:
        return None, TAU
    refs = [np.frombuffer(r[0], dtype=np.float32) for r in con.execute(
        "select vec from stake_refs where cam=? and night=? order by id desc limit ?", (cam, int(night), KEEP_REFS))]
    if not refs:
        return None, tau_for(con, cam)
    v = vec(path, ROIS[cam])
    return float(np.max(np.stack(refs) @ v)), tau_for(con, cam)


def record(con, cam: str, ts: str, frame_id, reading_id, path: str, night: bool, fields: dict) -> None:
    """Log the gate next to a Sonnet stake read; keep confident 0 in. frames as references."""
    if cam not in ROIS:
        return
    ensure(con)
    s, tau = score(con, cam, path, night)
    st = fields.get("stake_inches") or {}
    val, conf = st.get("value"), st.get("conf") or 0
    v = vec(path, ROIS[cam])
    last = con.execute("select vec, inches from stake_last where cam=? and night=?", (cam, int(night))).fetchone()
    change = float(np.frombuffer(last[0], dtype=np.float32) @ v) if last else None
    gm = None if night else stakeline.grad_map(path, ROIS[cam])
    lh = line_height(con, cam, gm)
    prev_lh = con.execute("select line_height from stake_gate_log where cam=? order by id desc limit 1", (cam,)).fetchone()
    con.execute("insert into stake_gate_log(cam, ts, frame_id, reading_id, score, tau, clean, sonnet_inches, sonnet_conf, "
                "change_score, prev_inches, line_height, prev_line_height) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cam, ts, frame_id, reading_id, s, tau, None if s is None else int(s >= tau), val, conf, change,
                 last[1] if last else None, lh, prev_lh[0] if prev_lh else None))
    try:
        num = float(val) if val is not None else None
    except (TypeError, ValueError):
        num = None
    con.execute("insert or replace into stake_last(cam, night, ts, vec, inches) values (?,?,?,?,?)",
                (cam, int(night), ts, v.tobytes(), num))
    if conf >= 0.6 and val is not None and float(val) == 0:
        con.execute("insert into stake_refs(cam, night, ts, vec) values (?,?,?,?)",
                    (cam, int(night), ts, v.tobytes()))
        con.execute("delete from stake_refs where cam=? and night=? and id not in (select id from stake_refs "
                    "where cam=? and night=? order by id desc limit ?)", (cam, int(night), cam, int(night), KEEP_REFS))
        if gm is not None:
            g8 = np.clip(np.rint(gm), 0, 255).astype(np.uint8)
            con.execute("insert into stake_line_refs(cam, ts, shape, gm) values (?,?,?,?)",
                        (cam, ts, f"{g8.shape[0]}x{g8.shape[1]}", g8.tobytes()))
            con.execute("delete from stake_line_refs where cam=? and id not in (select id from stake_line_refs "
                        "where cam=? order by id desc limit ?)", (cam, cam, LINE_REFS))


def line_height(con, cam: str, gm) -> float | None:
    """Snow-line height (0 = bare ruler, 1 = buried) against the median of the cam's clean boards."""
    if gm is None:
        return None
    refs = []
    for shape, blob in con.execute("select shape, gm from stake_line_refs where cam=?", (cam,)):
        h, w = (int(x) for x in shape.split("x"))
        if (h, w) == gm.shape:
            refs.append(np.frombuffer(blob, dtype=np.uint8).reshape(h, w).astype(np.float32))
    if len(refs) < 3:
        return None
    ref = np.median(np.stack(refs), 0)
    return float(stakeline.height(gm, ref, stakeline.geometry(ref)))


def report(con) -> str:
    ensure(con)
    lines = ["cam                            logged  sonnet0 caught  snow called clean  unsure called clean  refs"]
    tot = [0, 0, 0, 0, 0, 0]
    for (cam,) in con.execute("select distinct cam from stake_gate_log order by cam"):
        rows = con.execute("select clean, sonnet_inches, sonnet_conf from stake_gate_log where cam=?", (cam,)).fetchall()
        z = [r for r in rows if (r[2] or 0) >= 0.6 and r[1] == 0]
        sn = [r for r in rows if (r[2] or 0) >= 0.6 and (r[1] or 0) > 0]
        un = [r for r in rows if (r[2] or 0) < 0.6]
        refs = con.execute("select count(*) from stake_refs where cam=?", (cam,)).fetchone()[0]
        c = [len(rows), sum(r[0] == 1 for r in z), len(z), sum(r[0] == 1 for r in sn), len(sn), sum(r[0] == 1 for r in un)]
        tot = [a + b for a, b in zip(tot, c)]
        lines.append(f"{cam:30s} {c[0]:6d}  {c[1]:4d}/{c[2]:<4d}       {c[3]:4d}/{c[4]:<4d}          {c[5]:4d}/{len(un):<4d}       {refs}")
    lines.append(f"{'ALL':30s} {tot[0]:6d}  {tot[1]:4d}/{tot[2]:<4d}       {tot[3]:4d}/{tot[4]:<4d}          {tot[5]:4d}")
    ready = tot[4] >= MIN_SNOW_SEEN and tot[3] == 0
    lines.append(f"skip switch: {'ready to turn on' if ready else 'stay in shadow'} "
                 f"(needs {MIN_SNOW_SEEN}+ snow-on-board frames, none called clean; SKIP={SKIP})")
    rows = con.execute("select change_score, prev_inches, sonnet_inches from stake_gate_log "
                       "where change_score is not null and prev_inches is not null").fetchall()
    same = [r for r in rows if r[0] >= CHANGE_TAU]
    def num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    off = [r for r in same if num(r[2]) is not None and abs(num(r[2]) - r[1]) >= 1]
    gain = [r for r in off if num(r[2]) > r[1]]
    lines.append(f"change gate (shadow, tau {CHANGE_TAU}): {len(same)}/{len(rows)} reads matched the previous read's board; "
                 f"{len(off)} of those 1 in+ off ({len(gain)} gains)")
    rows = con.execute("select line_height, prev_line_height, prev_inches, sonnet_inches, change_score from stake_gate_log "
                       "where line_height is not null and prev_line_height is not null and prev_inches is not null").fetchall()
    for name, keep in (("line gate", lambda r: abs(r[0] - r[1]) < stakeline.LINE_DELTA),
                       ("line + change gate", lambda r: abs(r[0] - r[1]) < stakeline.LINE_DELTA
                        and r[4] is not None and r[4] >= CHANGE_TAU)):
        same = [r for r in rows if keep(r)]
        off = [r for r in same if num(r[3]) is not None and abs(num(r[3]) - r[2]) >= 1]
        gain = [r for r in off if num(r[3]) > r[2]]
        lines.append(f"{name} (shadow, line delta {stakeline.LINE_DELTA}): {len(same)}/{len(rows)} daylight reads kept the "
                     f"previous read's board; {len(off)} of those 1 in+ off ({len(gain)} gains)")
    return "\n".join(lines)
