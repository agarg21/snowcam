"""Retracted feed values (family-tripwise DR4, 12-04).

Before 2dc512b (12-03 09:12Z) a tied fusion vote fell to Python set order, so a resort split one cam
each way published a value picked at random (Vail cover good/thin, DR3). The pages build their "last 5
days" table from the feed's hourly snapshots, which keep those values. This module replays the hourly
fusions of that period with the reads each one used, finds the fields whose published value came from
a tied vote, and lists them in `snowcam/retractions.json`; the feed then carries them as `retracted`
(resort -> read_at -> public field names) so a page can drop them from its history.

Replay notes: reads are chosen as fuse_all chose them (latest read per usable cam in the 45-min window,
or the carried read after a same/calm skip, at most 3 h old) with today's cam blocks and registry. A
field is retracted only when the replay finds a tie that includes the value the pass stored and today's
rule (higher summed confidence, an even split gives no value) answers otherwise, so an imperfect replay
can miss an artifact but does not retract a value a clear majority gave.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import store, verify
from .fusion import COVER, MIN_CONF, fuse

PATH = Path(__file__).with_name("retractions.json")
API_OFF_SINCE = "2026-12-04T12:20"  # from this pass on every stored value is the student's
FIX_AT = "2026-12-03T09:30:00+00:00"  # 2dc512b pushed 09:12Z; passes after it never pick a tie
# Fields fused by plain majority vote (ranked fields take the highest value, never a tie).
VOTED = {"snow_cover": (["trail", "summit", "base"], COVER), "visibility": (["summit", "trail"], None),
         "snowmaking": (["summit", "trail", "base"], None), "lifts_moving": (["base", "trail", "summit"], None),
         "lift_line": (["base"], None), "precip_now": (["summit", "trail", "base", "stake"], None)}
PUBLIC_NAME = {"precip_now": "falling_snow"}


def _val(f: dict, field: str, scale):
    x = f.get(field)
    if not isinstance(x, dict) or x.get("value") in (None, "unknown") or (x.get("conf") or 0) < MIN_CONF:
        return None
    return scale.get(x["value"], x["value"]) if scale else x["value"]


def tied(readings: list[tuple[str, dict]], field: str) -> set:
    """Values tied for the most votes on this field (empty when one value leads)."""
    roles, scale = VOTED[field]
    vals = [v for role, f in readings if role in roles and (v := _val(f, field, scale)) is not None]
    if not vals:
        return set()
    top = max(vals.count(v) for v in set(vals))
    lead = {v for v in set(vals) if vals.count(v) == top}
    return lead if len(lead) > 1 else set()


def _readings(reg, con, rid: str, at: datetime, blocks: dict, window_min: int = 45, carry_h: float = 3.0,
              with_cam: bool = False):
    since = (at - timedelta(minutes=window_min)).isoformat()
    carry = (at - timedelta(hours=carry_h, minutes=window_min)).isoformat()
    upto = at.isoformat()
    out = []
    for cam in [c for c in reg.by_resort(rid) if c.usable]:
        rd = con.execute("select fields from readings where cam=? and ts>=? and ts<=? order by ts desc limit 1",
                         (cam.id, since, upto)).fetchone()
        if not rd and con.execute("select 1 from skips where cam=? and reason in ('same','calm') and ts>=? and ts<=?",
                                  (cam.id, since, upto)).fetchone():
            rd = con.execute(f"select fields from readings where cam=? and ts>=? and ts<=? and {store.NOT_HELD} order by ts desc limit 1",
                             (cam.id, carry, upto)).fetchone()
        if rd:
            f = json.loads(rd["fields"])
            blocked = blocks.get(cam.id, set())
            kept = {k: v for k, v in f.items() if not verify.dropped(blocked, k, v)}
            out.append((cam.id, cam.role, kept) if with_cam else (cam.role, kept))
    return out


def replay(reg, con, since: str, until: str = FIX_AT) -> dict:
    """resort -> read_at (feed form) -> sorted public field names whose stored value came from a tie."""
    blocks = verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? and ts<? order by ts", (since, until)):
        if r["resort"] not in reg.resorts or not r["fused"]:
            continue
        fused = json.loads(r["fused"])
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        rds = now = None
        for field, (_, scale) in VOTED.items():
            v = fused.get(field)
            if v is None:
                continue
            if rds is None:
                rds = _readings(reg, con, r["resort"], at, blocks)
                now = fuse(r["resort"], rds, []).fused
            # A tie the pass broke at random, where today's rule (conf, then no value) answers otherwise.
            if (scale.get(v, v) if scale else v) in tied(rds, field) and now.get(field) != v:
                key = at.isoformat(timespec="seconds")
                out.setdefault(r["resort"], {}).setdefault(key, []).append(PUBLIC_NAME.get(field, field))
    return {k: {t: sorted(f) for t, f in sorted(v.items())} for k, v in sorted(out.items())}


def replay_unlikely(con, since: str) -> dict:
    """Same form as replay(): passes that stored "guns on", "snowing" or (12-17) a new-snow value where the forecast rules it out (weather.unlikely,
    held at the read since 12-16). Every cam of a resort shares that forecast, so no vote for the value stands."""
    from . import weather
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        fused = json.loads(r["fused"] or "{}")
        bad = weather.unlikely(con, r["resort"], at, fused, fused.get("conf"), student=r["ts"] >= API_OFF_SINCE)
        if bad:
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = sorted(PUBLIC_NAME.get(k, k) for k in bad)
    return out


def replay_lean(reg, con, since: str, window_min: int = 45) -> dict:
    """Same form as replay(): passes that stored "not snowing" while a student-read cam of that pass leaned "snowing"
    (not sure at today's cut-off) in a wet hour (weather.snow_lean, left blank since 12-16)."""
    from . import student, weather
    floor = student.CLASS_FLOOR[("precip_now", "snow")]
    out: dict[str, dict[str, list]] = {}
    preds: dict[str, list] = {}
    for p in con.execute("select p.cam, p.ts, p.fields from student_preds p join readings d on d.id=p.reading_id "
                         "where d.model like 'student-%' and p.ts>=? order by p.ts",
                         ((datetime.fromisoformat(since).replace(tzinfo=timezone.utc) - timedelta(minutes=window_min)).isoformat(),)):
        preds.setdefault(p["cam"], []).append((p["ts"], json.loads(p["fields"]).get("precip_now")))
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        if r["resort"] not in reg.resorts or json.loads(r["fused"] or "{}").get("precip_now") != "none":
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        for cam in [c for c in reg.by_resort(r["resort"]) if c.usable]:
            lo, hi = (at - timedelta(minutes=window_min)).isoformat(), at.isoformat()
            ts, v = next(((t, x) for t, x in reversed(preds.get(cam.id, [])) if lo <= t <= hi), (None, None))
            if v and weather.snow_lean(con, r["resort"], ts, v, (v.get("conf") or 0) >= floor):
                out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = [PUBLIC_NAME["precip_now"]]
                break
    return out


def replay_no_run(reg, con, since: str) -> dict:
    """Same form as replay(): passes whose stored snow cover leaned on a student read of a cam with no ski run in view
    (student.no_run_cams, not stored since 12-17): the vote without those cams gives another grade, or none."""
    from . import student
    no_run = student.no_run_cams(con)
    resorts = {c.resort_id for c in reg.cams if c.id in no_run}
    blocks = verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        was = json.loads(r["fused"] or "{}").get("snow_cover") if r["resort"] in resorts else None
        if was is None:
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        with_all = fuse(r["resort"], _readings(reg, con, r["resort"], at, blocks), []).fused.get("snow_cover")
        if with_all != was:  # the replay did not rebuild this pass: say nothing about it
            continue
        less = {**blocks, **{k: blocks.get(k, set()) | {"snow_cover"} for k in no_run}}
        if fuse(r["resort"], _readings(reg, con, r["resort"], at, less), []).fused.get("snow_cover") != was:
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = ["snow_cover"]
    return out


def replay_clear(reg, con, since: str, window_min: int = 45) -> dict:
    """Same form as replay(): passes that stored visibility "clear" while a summit or trail cam was in fog, read so or held
    back by the gate with the student agreeing (fog_held, logged since 12-17). Says nothing on passes it cannot show that for."""
    from . import student
    blocks = verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        if r["resort"] not in reg.resorts or json.loads(r["fused"] or "{}").get("visibility") != "clear":
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        lo, hi = (at - timedelta(minutes=window_min)).isoformat(), at.isoformat()
        summits = [c.id for c in reg.by_resort(r["resort"]) if c.usable and c.role == "summit"]
        n = sum(student.fogged(con, c.id, lo, hi) and not student.lens_covered(con, c.id, summits, hi) for c in reg.by_resort(r["resort"])
                if c.usable and c.role in student.SOLO_ROLES and "visibility" not in blocks.get(c.id, set()))
        votes = [_val(f, "visibility", None) for role, f in _readings(reg, con, r["resort"], at, blocks) if role in VOTED["visibility"][0]]
        if "clear" in votes and (n or {"fog", "whiteout"} & set(votes)):  # else the replay did not rebuild this pass
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = ["visibility"]
    return out


def replay_crowds(reg, con, since: str) -> dict:
    """Same form as replay(): passes whose stored crowds leaned on a student "busy" under today's cut-off or on a cam with no
    base area in view (student.no_base_cams), both dropped at the read since 12-17, or on "quiet" from a sweeping cam
    (fusion.sweep_fields, 12-21), where today's rules answer otherwise."""
    from . import student
    from .fusion import BUSY3, sweep_fields
    pans = {c.id for c in reg.cams if c.pans}
    no_base, floor = student.no_base_cams(con), student.CLASS_FLOOR[("base_busyness", "busy")]
    blocks = verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        was = json.loads(r["fused"] or "{}").get("base_busyness") if r["resort"] in reg.resorts else None
        if was is None:
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        then = _readings(reg, con, r["resort"], at, blocks, with_cam=True)
        if fuse(r["resort"], [x[1:] for x in then], []).fused.get("base_busyness") != was:
            continue  # the replay did not rebuild this pass: say nothing about it
        now = []
        for cam, role, f in then:
            b = f.get("base_busyness")
            if cam in no_base:
                f = {k: v for k, v in f.items() if k != "base_busyness"}
            elif isinstance(b, dict) and b.get("value") == "busy" and (b.get("conf") or 0) < floor:
                f = {**f, "base_busyness": {"value": "busy", "conf": 0.0, "lean": b["conf"]}}
            now.append((role, sweep_fields(f) if cam in pans else f))
        if BUSY3.get(fuse(r["resort"], now, []).fused.get("base_busyness")) != BUSY3.get(was):
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = ["base_busyness"]
    return out


def replay_guns(reg, con, since: str) -> dict:
    """Same form as replay(): passes whose stored snow guns value stood against a cam that saw them running (fusion.GUNS_SURE), or
    leaned on "on" from a cam where the readers could never tell (student.no_guns_cams), where today's rules (12-18) answer otherwise."""
    from . import student, weather
    no_guns, blocks = student.no_guns_cams(con), verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        was = json.loads(r["fused"] or "{}").get("snowmaking") if r["resort"] in reg.resorts else None
        if was is None:
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        then = _readings(reg, con, r["resort"], at, blocks, with_cam=True)
        votes = [_val(f, "snowmaking", None) for _, role, f in then if role in VOTED["snowmaking"][0]]
        # No cam saw guns, or the replay did not rebuild this pass: say nothing about it.
        if "on" not in votes or was not in votes or votes.count(was) < len(votes) - votes.count(None) - votes.count(was):
            continue
        warm = weather.too_warm(con, r["resort"], at)
        now = [(role, {k: v for k, v in f.items() if k != "snowmaking" or not (cam in no_guns or warm and v.get("value") == "on")})
               for cam, role, f in then]
        if fuse(r["resort"], now, []).fused.get("snowmaking") != was:
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = ["snowmaking"]
    return out


def replay_new_snow(reg, con, since: str) -> dict:
    """Same form as replay(): passes that stored "no new snow" while a cam's "new snow" was held, or would be now, because none was
    forecast (blank since 12-18, fusion.NEW_SNOW_HELD)."""
    from . import weather
    blocks = verify.cam_blocks(con)
    out: dict[str, dict[str, list]] = {}
    for r in con.execute("select resort, ts, fused from resort_state where ts>=? order by ts", (since,)).fetchall():
        if r["resort"] not in reg.resorts or json.loads(r["fused"] or "{}").get("fresh_snow") != "none":
            continue
        at = datetime.fromisoformat(r["ts"]).astimezone(timezone.utc)
        then = _readings(reg, con, r["resort"], at, blocks)
        if not any(isinstance(x := f.get("fresh_snow"), dict) and x.get("value") not in (None, "none", "unknown") for _, f in then):
            continue
        now = [(role, weather.hold_unlikely(con, r["resort"], r["ts"], f)[0]) for role, f in then]
        votes = [_val(f, "fresh_snow", None) for role, f in now if role != "stake"]
        if "none" in votes and fuse(r["resort"], now, []).fused.get("fresh_snow") is None:
            out.setdefault(r["resort"], {})[at.isoformat(timespec="seconds")] = [PUBLIC_NAME.get("fresh_snow", "fresh_snow")]
    return out


def merge(a: dict, b: dict) -> dict:
    out = {rid: dict(reads) for rid, reads in a.items()}
    for rid, reads in b.items():
        for t, f in reads.items():
            mine = out.setdefault(rid, {})
            mine[t] = sorted(set(mine.get(t, [])) | set(f))
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def load(now: datetime | None = None, days: int = 7) -> dict:
    """Retractions with a read_at in the last `days` days (the pages show 5)."""
    try:
        data = json.loads(PATH.read_text())
    except (OSError, ValueError):
        return {}
    cut = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).isoformat()
    out = {}
    for rid, reads in data.get("retracted", {}).items():
        keep = {t: f for t, f in reads.items() if t >= cut}
        if keep:
            out[rid] = keep
    return out
