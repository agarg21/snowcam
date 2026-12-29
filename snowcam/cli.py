"""Command line: collect frames, run gates, read, fuse, report.

  python -m snowcam.cli collect            # one pass over all cams
  python -m snowcam.cli collect --loop 15  # every 15 minutes (jittered)
  python -m snowcam.cli read --dry-run     # write request bundles instead of calling the API
  python -m snowcam.cli read               # call the model on usable unread frames (needs ANTHROPIC_API_KEY)
  python -m snowcam.cli fuse               # per-resort verdicts from recent readings
  python -m snowcam.cli set-reference CAM FRAME_PATH
  python -m snowcam.cli auto-reference     # pick each cam's sharpest daylight frame as reference
  python -m snowcam.cli report             # HTML contact sheet of the latest pass
"""
from __future__ import annotations

import argparse
import html
import json
import os
import random
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

from . import fusion, gates, grab, reader, store, verify

# Cheap skips before a model call (2026-11-25). Measured on Nov 20-24 reads: a frame within
# perceptual-hash distance 4 of the cam's last read frame got the same answer 91-100% of the time
# (about 20% of reads); every cam is still read at least every 3 hours.
SAME_HASH_DIST = 4
CARRY_MAX_H = store.CARRY_MAX_H
# Calm pacing (owner 11-30, after Conditions Now): where the NWS forecast shows no snow in the last or
# next 24 h, a trail or summit cam keeps its last read for up to CALM_EVERY_H hours instead of a new
# model call each pass (base and lift cams stay hourly: crowds and lifts change fast). Sim on 11-29:
# about 40% of Haiku reads.
CALM_EVERY_H = 2.0
CALM_ROLES = {"trail", "summit"}
# Safety net, not the budget (the budget is the operator's $100/month recurring rule): no model reads
# for the rest of the month once the month's total spend in the calls table reaches this.
MONTH_HARD_CAP = 150.0
DARK_LUMA = 40.0          # mean brightness (0-255) below which a frame is too dark to read
BLUR_SHARP_RATIO = 0.10   # sharpness vs the cam's clear-day reference ...
BLUR_EDGE_RATIO = 0.45    # ... with edges also low: smeared or blurred lens, not just flat light
EST_COST = {reader.DEFAULT_MODEL: 0.0006, reader.ESCALATE_MODEL: 0.01}  # $ per read, measured Nov 16-17


# Snow stakes (2026-11-26): the larger model reads each stake once in the morning and once in the
# afternoon (resort time), plus every 2 hours while another cam at the resort sees snow falling.
STAKE_SLOTS = [(5, 12, "morning")]  # 12-03 API cost: afternoon slot dropped
STAKE_SNOW_EVERY_MIN = 360  # re-read stakes while snow falls (12-03 cost: was 180, before that 110)
STAKE_SNOW_LOOKBACK_H = 2.0


def stake_due(con, cam, prev, at: datetime) -> tuple[bool, str]:
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(cam.tz)
    local = at.astimezone(tz)
    last = datetime.fromisoformat(prev["read_ts"]).astimezone(tz) if prev else None
    since = (at - timedelta(hours=STAKE_SNOW_LOOKBACK_H)).isoformat()
    others = [c.id for c in reg_cams(cam.resort_id) if c.id != cam.id and c.role != "stake"]
    snowing = False
    if others:
        marks = ",".join("?" * len(others))
        for r in con.execute(f"select fields from readings where cam in ({marks}) and ts>=?", (*others, since)):
            p = json.loads(r["fields"] or "{}").get("precip_now") or {}
            if p.get("value") == "snow" and (p.get("conf") or 0) >= fusion.MIN_CONF:
                snowing = True
                break
    if snowing and (last is None or (at - last).total_seconds() >= STAKE_SNOW_EVERY_MIN * 60):
        return True, "snow falling"
    for lo, hi, name in STAKE_SLOTS:
        if lo <= local.hour < hi:
            done = last is not None and last.date() == local.date() and lo <= last.hour < hi
            return (not done), name
    return False, "outside stake slots"


_REG = None


def reg_cams(resort_id: str):
    return _REG.by_resort(resort_id) if _REG else []


def cost_table(con, days: int = 7) -> str:
    since = (now_utc() - timedelta(days=days)).isoformat()
    lines = ["day         kind    model              calls  in/call  cached/call  out/call    cost"]
    for r in con.execute("select substr(ts,1,10) d, kind, model, count(*) n, avg(input_tokens) i, avg(cache_read) c, "
                         "avg(output_tokens) o, sum(cost) usd from calls where ts>=? group by d, kind, model order by d, kind",
                         (since,)):
        lines.append(f"{r['d']}  {r['kind']:7s} {r['model']:18s} {r['n']:5d}  {r['i']:7.0f}  {r['c']:11.0f}  {r['o']:8.0f}  ${r['usd']:.2f}")
    for d, usd in con.execute("select substr(ts,1,10), sum(cost) from calls where ts>=? group by 1 order by 1", (since,)):
        lines.append(f"{d}  total  ${usd:.2f}")
    return "\n".join(lines)


def skip_reason(cam, row, prev, ref_metrics) -> tuple[str | None, str]:
    """Why this frame needs no model call, or (None, "")."""
    m = (json.loads(row["gates"] or "{}") or {}).get("metrics", {})
    if m.get("brightness") is not None and m["brightness"] < DARK_LUMA:
        return "dark", f"brightness {m['brightness']:.0f}"
    if ref_metrics and m.get("sharpness") is not None and ref_metrics.get("sharpness"):
        ratio = m["sharpness"] / ref_metrics["sharpness"]
        if ratio < BLUR_SHARP_RATIO and (m.get("edge_ratio") or 1) < BLUR_EDGE_RATIO:
            return "blurry", f"sharpness {ratio:.2f} of reference, edges {m.get('edge_ratio')}"
    if prev is not None and prev["phash"] and row["phash"]:
        age_h = (datetime.fromisoformat(row["ts"]) - datetime.fromisoformat(prev["read_ts"])).total_seconds() / 3600
        if age_h <= CARRY_MAX_H:
            import imagehash
            d = imagehash.hex_to_hash(row["phash"]) - imagehash.hex_to_hash(prev["phash"])
            if d <= SAME_HASH_DIST:
                return "same", f"hash distance {d} to the read {age_h:.1f} h ago"
    return None, ""
from .config import ROOT, load_registry


_CALM: dict[str, bool] = {}


def _calm(con, resort_id: str) -> bool:
    """True only when the forecast is known and shows no snow (unknown weather is never calm)."""
    if resort_id not in _CALM:
        try:
            from . import weather
            _CALM[resort_id] = weather.snowy(con, resort_id) is False
        except Exception:
            _CALM[resort_id] = False
    return _CALM[resort_id]


_DRY: dict[tuple, bool] = {}
SOLO_SNOWY_DRY = os.environ.get("SNOWCAM_SOLO_SNOWY_DRY", "1") != "0"


def _dry_snowy(con, resort_id: str, ts: str) -> bool:
    """S0d (12-04): a snowy resort (snow in the 24 h before or after) with no forecast snow from 2 h before this
    frame's hour to 3 h after it. Trail/summit cams there may be read by the student alone when it is sure on every
    field: on such frames (checks 11-20..12-04, student sure on all fields) the student matched or beat Haiku on every
    field in both the random and the storm checks. Unknown forecast is never dry."""
    if not SOLO_SNOWY_DRY:
        return False
    key = (resort_id, ts[:13])
    if key not in _DRY:
        try:
            from . import weather
            _DRY[key] = weather.snow_near(con, resort_id, datetime.fromisoformat(ts)) is False
        except Exception:
            _DRY[key] = False
    return _DRY[key]


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _ref(cam_id: str):
    p = store.reference_path(cam_id)
    if not p.exists():
        return None, None
    mp = p.with_name("metrics.json")
    m = json.loads(mp.read_text()) if mp.exists() else gates.metrics(Image.open(p).convert("RGB"))
    return Image.open(p).convert("RGB"), m


def collect_once(reg, con, only: list[str] | None = None, quiet: bool = False) -> list[dict]:
    ua = reg.defaults.get("user_agent", "snowcam/0.1")
    offline = store.offline_hashes()
    results = []
    from . import ytscan
    try:
        for line in ytscan.follow(reg, con, ua):
            print(f"yt-follow {line}")
    except Exception as e:  # a page that can't be read must not cost the pass
        print(f"yt-follow failed: {type(e).__name__}: {str(e)[:120]}")
    cams = [c for c in reg.cams if c.usable and (not only or c.id in only or c.resort_id in only)]
    # Fetch in parallel (at most 8 at a time, one request per cam); gate and store in order.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        grabbed = list(ex.map(lambda c: (now_utc(), grab.grab(c, ua)), cams))
    for cam, (ts, g) in zip(cams, grabbed):
        if not g.ok:
            store.insert_frame(con, cam.id, ts, None, None, None, "fail",
                               {"status": "fail", "checks": {"fetch": {"status": "fail", "note": g.error}}}, g.error)
            results.append({"cam": cam.id, "status": "fail", "reasons": [f"fetch: {g.error}"]})
            if not quiet:
                print(f"{cam.id:22s} FETCH FAIL  {g.error}")
            continue
        im = g.images[0]
        h = gates.phash(im)
        ref_im, ref_m = _ref(cam.id)
        res = gates.run_gates(cam, im, ts, h, store.recent_hashes(con, cam.id), offline, ref_im, ref_m,
                              store.recent_edges(con, cam.id))
        path = store.save_frame_image(cam.id, ts, im)
        for i, extra in enumerate(g.images[1:], start=2):
            store.save_frame_image(cam.id, ts, extra, suffix=f"_b{i}")
        fid = store.insert_frame(con, cam.id, ts, path, h, im.size, res.status, res.to_dict())
        results.append({"cam": cam.id, "frame_id": fid, "status": res.status, "reasons": res.reasons, "path": str(path)})
        if not quiet:
            print(f"{cam.id:22s} {res.status.upper():9s} sun {res.metrics['sun_elevation']:+5.1f}  "
                  f"edges {res.metrics['edges']:5.1f}  {'; '.join(res.reasons)}")
    return results


def _local_label(ts_iso: str, tz: str) -> str:
    from zoneinfo import ZoneInfo
    return datetime.fromisoformat(ts_iso).astimezone(ZoneInfo(tz)).strftime("%a %b %d, %I:%M %p local time")


def clock_lag_minutes(clock: str | None, ts_iso: str, tz: str) -> float | None:
    """Minutes between a clock read off the frame and the frame time (handles 12/24h)."""
    from zoneinfo import ZoneInfo
    if not clock or ":" not in clock:
        return None
    try:
        hh, mm = (int(x) for x in clock.strip()[:5].split(":"))
    except ValueError:
        return None
    local = datetime.fromisoformat(ts_iso).astimezone(ZoneInfo(tz))
    frame_min = local.hour * 60 + local.minute
    best = None
    candidates = {hh % 24} if hh > 12 else {hh % 12, (hh % 12) + 12}  # analog/12h clocks are ambiguous
    for h in candidates:
        d = abs(frame_min - (h * 60 + mm))
        d = min(d, 1440 - d)
        best = d if best is None else min(best, d)
    return float(best)


def _burst_paths(path: Path) -> list[Path]:
    return [path] + sorted(path.parent.glob(path.stem + "_b*.jpg"))


def _local_frames(rows) -> tuple[list, int]:
    """Frames are not kept between cloud runs. Rows whose image is not on this runner were captured by an
    earlier pass inside the --since-hours window and already read or skipped there: leave them (re-handling
    them wrote duplicate skips and, once a skip no longer applied, crashed the read on a missing file)."""
    keep = [r for r in rows if r["path"] and Path(r["path"]).exists()]
    return keep, len(rows) - len(keep)


_SOLO_STATE: dict = {}


def _hold_unlikely(con, cam, ts: str, fields: dict, student: bool = False) -> dict:
    from . import weather
    out, why = weather.hold_unlikely(con, cam.resort_id, ts, fields, student)
    for k, w in why.items():
        print(f"{cam.id:22s} held: {k}={out[k]['value']}({out[k]['held']}), {w}")
    return out


def _drop_no_run(con, cam, fields: dict) -> dict:
    """A student read without snow cover on a cam that shows no ski run, or crowds where it shows no base area (once a pass)."""
    from . import student
    if "no_run" not in _SOLO_STATE:
        _SOLO_STATE["no_run"] = student.no_run_cams(con)
        print(f"student: no snow cover from {len(_SOLO_STATE['no_run'])} cams with no ski run in view")
    if "no_base" not in _SOLO_STATE:
        _SOLO_STATE["no_base"] = student.no_base_cams(con)
        print(f"student: no crowds from {len(_SOLO_STATE['no_base'])} cams with no base area in view")
    if "no_guns" not in _SOLO_STATE:
        _SOLO_STATE["no_guns"] = student.no_guns_cams(con)
        print(f"student: no snow guns from {len(_SOLO_STATE['no_guns'])} cams where the readers could never tell")
    return student.drop_no_run(cam.id, fields, _SOLO_STATE["no_run"], _SOLO_STATE["no_base"], _SOLO_STATE["no_guns"])


def _student_reads(con, cam, row) -> bool:
    """S0c: at a calm resort, a trail or summit cam's daylight frame may be read by the student alone
    (no model call) when it is sure on every field it reads. S0d (12-03): a base cam's frame too, when Haiku
    read that cam within BASE_HAIKU_EVERY_H hours; its busyness, lift line and lifts carry from that read.
    True when it stored the reading."""
    from . import student
    base = cam.role == "base"
    if (cam.role not in student.SOLO_ROLES and not base) or not student.solo_pick(row["id"]):
        return False
    calm = _calm(con, cam.resort_id)
    if not calm and (base or not _dry_snowy(con, cam.resort_id, row["ts"])):
        return False
    carry = None
    if base:  # S0d: Haiku reads a calm base cam at most every BASE_HAIKU_EVERY_H hours
        t = datetime.fromisoformat(row["ts"])
        carry = con.execute("select ts, fields from readings where cam=? and model like '%haiku%' and ts>=? and ts<? "
                            "order by ts desc limit 1",
                            (cam.id, (t - timedelta(hours=student.BASE_HAIKU_EVERY_H)).isoformat(), row["ts"])).fetchone()
        if not carry:
            return False
    sun = ((json.loads(row["gates"] or "{}") or {}).get("metrics", {}) or {}).get("sun_elevation")
    if (sun if sun is not None else -90) < -6 or not row["path"] or not Path(row["path"]).exists():
        return False
    if "ok" not in _SOLO_STATE:
        s = student.solo_reader()
        ok, why = student.solo_guard(con) if s is not None else (False, "")
        _SOLO_STATE.update(ok=ok, s=s, tried=0, share=student.SOLO_SHARE,
                           why=(why if ok else f"OFF: {why}") if s is not None else "")
    if not _SOLO_STATE["ok"]:
        return False
    s = _SOLO_STATE["s"]
    _SOLO_STATE["tried"] += 1
    try:
        fields, sure, embs = s.read_path(cam.id, row["path"])
    except Exception as e:  # a bad frame or model error: Haiku reads it
        print(f"{cam.id:22s} student error {type(e).__name__}: {str(e)[:120]}")
        return False
    note = "student read alone (calm resort)" if calm else "student read alone (snowy resort, no snow forecast near this hour)"
    if base:
        out, carried = student.base_solo(fields, sure, json.loads(carry["fields"] or "{}"))
        note += f"; {', '.join(carried) or 'nothing'} carried from the Haiku read at {carry['ts'][:16]}"
        _SOLO_STATE["base"] = _SOLO_STATE.get("base", 0) + (out is not None)
    else:
        out = student.solo_fields(fields, sure)
    if out is None:
        return False
    out = _drop_no_run(con, cam, out)
    if not out:
        return False
    if not calm:
        _SOLO_STATE["dry"] = _SOLO_STATE.get("dry", 0) + 1
    out = _hold_unlikely(con, cam, row["ts"], out, student=True)
    rid = store.insert_reading(con, row["id"], cam.id, row["ts"], f"student-{s.version}", f"student-{s.version}",
                               out, note, {})
    student.log_pred(con, s, rid, row["id"], cam.id, row["ts"], fields, sure, embs)
    con.commit()
    last = store.DATA / "last" / f"{cam.id}.jpg"
    last.parent.mkdir(parents=True, exist_ok=True)
    Image.open(row["path"]).convert("RGB").save(last, format="JPEG", quality=85)
    print(f"{cam.id:22s} student " + ", ".join(f"{k}={v['value']}({v['conf']})" for k, v in out.items()))
    return True


def _student_fallback(con, cam, row, why: str) -> bool:
    """API-off mode (owner 12-04): the student reads any daylight trail/summit/base frame and stores the
    fields it is sure of. True when it stored a reading."""
    from . import student
    if cam.role == "stake":
        return False
    sun = ((json.loads(row["gates"] or "{}") or {}).get("metrics", {}) or {}).get("sun_elevation")
    if (sun if sun is not None else -90) < -6 or not row["path"] or not Path(row["path"]).exists():
        return False
    if "fb" not in _SOLO_STATE:
        _SOLO_STATE["fb"] = student.solo_reader()
    s = _SOLO_STATE["fb"]
    if s is None:
        return False
    try:
        fields, sure, embs = s.read_path(cam.id, row["path"])
    except Exception as e:
        print(f"{cam.id:22s} student error {type(e).__name__}: {str(e)[:120]}")
        return False
    if cam.role != "base":  # crowds only from base-area cams
        fields = {f: v for f, v in fields.items() if f != "base_busyness"}
    out = _drop_no_run(con, cam, student.fallback_fields(fields, sure) or {})
    if not out:
        return False
    out = _hold_unlikely(con, cam, row["ts"], out, student=True)
    from . import weather
    if sized := weather.size_new_snow(con, cam.resort_id, datetime.fromisoformat(row["ts"]), out):
        print(f"{cam.id:22s} new snow sized heavy: {sized}")
    lean = weather.snow_lean(con, cam.resort_id, row["ts"], fields.get("precip_now"), bool(sure.get("precip_now")))
    if lean:
        out["precip_now"] = lean
        print(f"{cam.id:22s} snow lean: {lean['lean']}, chance of precipitation above {weather.WET_POP:g}%")
    rid = store.insert_reading(con, row["id"], cam.id, row["ts"], f"student-{s.version}", f"student-{s.version}",
                               out, f"student read (API off: {why[:80]})", {})
    student.log_pred(con, s, rid, row["id"], cam.id, row["ts"], fields, sure, embs)
    con.commit()
    last = store.DATA / "last" / f"{cam.id}.jpg"
    last.parent.mkdir(parents=True, exist_ok=True)
    Image.open(row["path"]).convert("RGB").save(last, format="JPEG", quality=85)
    return True


def _moved_rows(con, since: str) -> list:
    """This pass's unread frames that only the moved gate held."""
    from . import student
    rows = con.execute("select f.* from frames f left join readings r on r.frame_id=f.id "
                       "where r.id is null and f.gate_status='fail' and f.ts>=? order by f.ts", (since,)).fetchall()
    return _local_frames([r for r in rows if student.moved_only(r["gates"])])[0]


def _read_moved(reg, con, rows, why: str) -> int:
    """API off: the student reads frames that only the moved gate held (student.moved_only)."""
    read = []
    for row in rows:
        try:
            cam = reg.cam(row["cam"])
        except KeyError:
            continue
        if cam.usable and (cam.describe or cam.read_before) and _student_fallback(con, cam, row, why):
            read.append(cam.id)
    print(f"moved frames read by the student: {len(read)} ({', '.join(read) or 'none'})")
    return len(read)


def read_pending(reg, con, dry_run: bool, samples: int, since_hours: float, limit: int | None) -> None:
    global _REG
    _REG = reg
    since = (now_utc() - timedelta(hours=since_hours)).isoformat()
    rows = con.execute(
        "select f.* from frames f left join readings r on r.frame_id=f.id "
        "where r.id is null and f.gate_status in ('pass','degraded') and f.ts>=? order by f.ts", (since,)
    ).fetchall()
    moved = [] if dry_run else _moved_rows(con, since)
    if not dry_run:
        rows, elsewhere = _local_frames(rows)
        if elsewhere:
            print(f"{elsewhere} unread frames from an earlier pass (images not on this runner) left alone")
    if limit:
        rows = rows[:limit]
    if not rows and not moved:
        print("no usable unread frames")
        return
    from . import apistate
    api_off, api_why = (False, "") if dry_run else apistate.off(con)
    fallback = 0
    if api_off:
        print(f"API off ({api_why}): the student reads what it can; stake reads pause")
        fallback += _read_moved(reg, con, moved, api_why)
    month = now_utc().strftime("%Y-%m")
    try:
        spent = con.execute("select coalesce(sum(cost),0) from calls where ts like ?", (month + "%",)).fetchone()[0]
    except Exception:
        spent = 0.0
    if spent >= MONTH_HARD_CAP and not dry_run:
        print(f"SPEND CAP: ${spent:.2f} spent in {month} (cap ${MONTH_HARD_CAP:.0f}); no model reads this pass")
        return
    jobs = []
    skipped: dict[str, int] = {}
    saved = 0.0
    solo = 0
    awaiting_profile = []
    for row in rows:
        try:
            cam = reg.cam(row["cam"])
        except KeyError:
            continue
        if not cam.usable or not (cam.describe or (api_off and cam.read_before)):
            if cam.usable and cam.read_before:
                awaiting_profile.append((row, cam))  # the student reads these if this pass's probe finds the API off
            continue  # not a ski view, or waiting for its one-time profile (API-off: the student reads re-aimed cams)
        prev = store.last_read_frame(con, cam.id)
        if cam.role == "stake" and not stake_due(con, cam, prev, datetime.fromisoformat(row["ts"]))[0]:
            continue
        ref_im, ref_m = _ref(cam.id)
        model = reader.ESCALATE_MODEL if cam.role == "stake" else reader.DEFAULT_MODEL
        why, detail = skip_reason(cam, row, prev, ref_m)
        if not why and cam.role in CALM_ROLES and prev is not None:
            age_h = (datetime.fromisoformat(row["ts"]) - datetime.fromisoformat(prev["read_ts"])).total_seconds() / 3600
            if age_h < CALM_EVERY_H and _calm(con, cam.resort_id):
                why, detail = "calm", f"no snow in the forecast; last read {age_h:.1f} h ago"
        if why and not dry_run:
            con.execute("insert into skips(ts, cam, frame_id, reason, model, est_cost, detail) values (?,?,?,?,?,?,?)",
                        (row["ts"], cam.id, row["id"], why, model, EST_COST.get(model, 0.0006), detail))
            skipped[why] = skipped.get(why, 0) + 1
            saved += EST_COST.get(model, 0.0006)
            continue
        if api_off:
            fallback += _student_fallback(con, cam, row, api_why)
            continue
        if not dry_run and _student_reads(con, cam, row):
            solo += 1
            continue
        cur = [Image.open(p).convert("RGB") for p in _burst_paths(Path(row["path"]))]
        prev_t = None
        if prev and prev["path"]:
            # Frames are not kept between cloud runs; fall back to the saved copy of the last read frame.
            for cand in (Path(prev["path"]), store.DATA / "last" / f"{cam.id}.jpg"):
                if cand.exists():
                    prev_t = (Image.open(cand).convert("RGB"), prev["ts"])
                    break
        req = reader.build_request(cam, cur, _local_label(row["ts"], cam.tz), ref_im,
                                   (prev_t[0], _local_label(prev_t[1], cam.tz)) if prev_t else None,
                                   model)
        if dry_run:
            out = store.DATA / "requests" / cam.id / row["ts"].replace(":", "")
            if out.exists():
                continue
            reader.write_bundle(req, out)
            print(f"{cam.id:22s} bundle -> {out}")
            continue
        jobs.append((row, cam, cur, req))

    gate_held = con.execute("select count(*) from frames where gate_status='fail' and ts>=?", (since,)).fetchone()[0]
    print(f"skips: {sum(skipped.values())} model calls saved this pass "
          f"({', '.join(f'{k} {v}' for k, v in sorted(skipped.items())) or 'none'}), about ${saved:.3f}; "
          f"{len(jobs)} to read; gates already held back {gate_held} frames (dark, fog, frozen, moved)")
    if api_off:
        print(f"student fallback reads (API off): {fallback}")
    if _SOLO_STATE.get("why"):
        print(f"student calm reads: {solo} this pass ({_SOLO_STATE['tried']} tried, share {_SOLO_STATE['share']:.0%}); "
              f"{_SOLO_STATE.get('base', 0)} of them base cams carrying Haiku's base fields, "
              f"{_SOLO_STATE.get('dry', 0)} at snowy resorts with no snow forecast near; {_SOLO_STATE['why']}")
    con.commit()

    def run(job):
        row, cam, cur, req = job
        try:
            r1 = reader.call(req)
            fields = r1.fields
            if samples > 1:
                fields = reader.merge_samples(fields, reader.call(req).fields)
            return job, r1, fields, None
        except Exception as e:  # one bad call must not cost the rest of the pass
            return job, None, None, e

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(run, jobs))
    billing = next((e for _, _, _, e in results if e is not None and apistate.is_billing_error(e)), None)
    if billing is not None:
        apistate.mark_off(con, f"{type(billing).__name__}: {billing}")
        n = sum(_student_fallback(con, cam, row, "billing error") for (row, cam, _, _), _, _, e in results if e is not None)
        n += sum(_student_fallback(con, cam, row, "billing error") for row, cam in awaiting_profile)
        n += _read_moved(reg, con, moved, "billing error")
        print(f"student fallback reads after the billing error: {n}")
    elif jobs and any(e is None for _, _, _, e in results):
        apistate.mark_on(con)
    for (row, cam, cur, req), r1, fields, err in results:
        if err is not None:
            if billing is None:
                print(f"{cam.id:22s} READ ERROR {type(err).__name__}: {str(err)[:200]}")
            continue
        # 12-05: Northstar's overlay is stamped America/Denver (60 min "ahead" of Pacific), and Mount Snow's only
        # clock is an analog wall clock on the board (read 45-313 min off): both zeroed every stake read as stale.
        lag = (clock_lag_minutes((fields.get("clock_time") or {}).get("value"), row["ts"], cam.clock_tz or cam.tz)
               if cam.clock_check else None)
        if lag is not None and lag > 20:  # frame clock disagrees with fetch time: feed is stale
            fields = {k: ({**v, "conf": 0.0} if isinstance(v, dict) else v) for k, v in fields.items()}
            fields["stale_clock_lag_min"] = {"value": lag, "conf": 1.0}
        fields = _hold_unlikely(con, cam, row["ts"], fields)
        rid = store.insert_reading(con, row["id"], cam.id, row["ts"], r1.model, reader.PROMPT_VERSION, fields, r1.evidence, r1.raw)
        if cam.role == "stake":
            try:  # clean-board gate in shadow mode: log it beside the Sonnet read
                from . import stakegate
                stakegate.ensure(con)
                m = (json.loads(row["gates"] or "{}") or {}).get("metrics", {})
                night = (m.get("sun_elevation") if m.get("sun_elevation") is not None else -90) < -6
                stakegate.record(con, cam.id, row["ts"], row["id"], rid, row["path"], night, fields)
                con.commit()
            except Exception as e:  # never let the shadow gate break a read
                print(f"{cam.id}: stake gate skipped ({e})")
        last = store.DATA / "last" / f"{cam.id}.jpg"
        last.parent.mkdir(parents=True, exist_ok=True)
        cur[0].save(last, format="JPEG", quality=85)
        print(f"{cam.id:22s} " + ", ".join(f"{k}={v.get('value')}({v.get('conf')})" for k, v in fields.items() if isinstance(v, dict)))


def fog_held(reg, con, since_hours: float) -> None:
    """The student looks at this pass's frames that the visibility gate held back. A summit or trail cam it is sure is in fog
    is logged (student.log_fog); while the API is off, snow cover and snow guns it sees plainly are stored (student.held_fields)."""
    from . import apistate, student
    api_off, _ = apistate.off(con)
    since = (now_utc() - timedelta(hours=since_hours)).isoformat()
    con.executescript(student.FOG_SCHEMA)
    todo = []
    for r in con.execute("select id, cam, ts, path, gates from frames where gate_status='fail' and ts>=? and path is not null "
                         "and id not in (select frame_id from fog_held)", (since,)).fetchall():
        try:
            cam = reg.cam(r["cam"])
        except KeyError:
            continue
        reads = api_off and cam.role != "stake" and (cam.describe or cam.read_before)
        if cam.usable and (cam.role in student.SOLO_ROLES or reads) and student.held_for_fog(r["gates"]) and Path(r["path"]).exists():
            todo.append((r, cam, reads))
    s = student.solo_reader() if todo else None
    if s is None:
        return
    n, seen = 0, []
    for r, cam, reads in todo:
        try:
            fields, sure, embs = got = s.read_path(cam.id, r["path"])
            if cam.role in student.SOLO_ROLES:
                n += student.log_fog(con, s, r["id"], cam.id, r["ts"], r["path"], got)
            out = _drop_no_run(con, cam, student.held_fields(
                fields, sure, r["gates"], lambda: gates.strong_tiles(Image.open(r["path"]).convert("RGB"))) or {}) if reads else {}
            # A full read of the same cam minutes ago (two passes close together) says more than this frame.
            near = (datetime.fromisoformat(r["ts"]) - timedelta(minutes=45)).isoformat()
            if out and not con.execute("select 1 from readings where cam=? and ts>=?", (cam.id, near)).fetchone():
                out = _hold_unlikely(con, cam, r["ts"], out, student=True)
                rid = store.insert_reading(con, r["id"], cam.id, r["ts"], f"student-{s.version}", f"student-{s.version}", out,
                                           f"{store.HELD_NOTE}: the student sees through it (snow cover and snow guns only)", {})
                student.log_pred(con, s, rid, r["id"], cam.id, r["ts"], fields, sure, embs)
                seen.append(cam.id)
        except Exception as e:  # a bad frame must not cost the pass
            print(f"{r['cam']:22s} student error {type(e).__name__}: {str(e)[:120]}")
    con.commit()
    print(f"frames held back for fog: {len(todo)} looked at by the student, {n} in fog")
    if api_off:
        print(f"held frames read for snow cover and snow guns: {len(seen)} ({', '.join(seen) or 'none'})")


def fuse_all(reg, con, window_min: int = 45) -> list[fusion.ResortState]:
    from . import student
    since = (now_utc() - timedelta(minutes=window_min)).isoformat()
    carry_since = (now_utc() - timedelta(hours=CARRY_MAX_H, minutes=window_min)).isoformat()
    from . import weather
    weather.ensure(con)
    verify.ensure(con)
    blocks = verify.cam_blocks(con)
    out = []
    for rid, r in reg.resorts.items():
        readings, reasons, awaiting, fogged = [], [], 0, 0
        for cam in [c for c in reg.by_resort(rid) if c.usable]:
            # This pass's frame matched the last read frame, or the weather is calm and the last read
            # is under CALM_EVERY_H old: reuse that read (at most 3 hours old).
            rd = store.current_reading(con, cam.id, since, carry_since)
            if rd:
                f = json.loads(rd["fields"])
                blocked = blocks.get(cam.id, set())
                f = fusion.sweep_fields(f) if cam.pans else f
                if not cam.pans and student.crowds_unsteady(con, cam.id, rd["ts"], f.get("base_busyness")):
                    print(f"{cam.id:22s} crowds {f['base_busyness']['value']} held: changed since the cam's last read, shown once a second read agrees")
                    f = {k: v for k, v in f.items() if k != "base_busyness"}
                readings.append((cam.role, {k: v for k, v in f.items() if not verify.dropped(blocked, k, v)}))
            # A held frame can give snow cover and still be in fog up the hill (12-18), so such a cam stays a witness against "clear".
            if (cam.role in student.SOLO_ROLES and "visibility" not in blocks.get(cam.id, set()) and not (rd and "visibility" in f)
                    and student.fogged(con, cam.id, since)):
                summits = [c.id for c in reg.by_resort(rid) if c.usable and c.role == "summit"]
                uppers = [c.id for c in reg.by_resort(rid) if c.usable and c.role in student.SOLO_ROLES]
                if student.lens_covered(con, cam.id, summits, now_utc().isoformat()):
                    print(f"{cam.id:22s} held for a day while the summit cam is clear: covered lens, not fog")
                elif ((p := weather.pop_past(con, rid, now_utc(), student.LONE_POP_H)) is not None and p <= student.LONE_POP
                      and student.lone_fog(con, cam.id, uppers, now_utc().isoformat())):
                    print(f"{cam.id:22s} alone held for 3 h on a dry day while the other cams pass: lens or gun mist, not fog")
                else:
                    fogged += 1
            if rd:
                continue
            fr = con.execute("select gate_status, gates from frames where cam=? and ts>=? order by ts desc limit 1",
                             (cam.id, since)).fetchone()
            if fr and fr["gate_status"] in ("pass", "degraded"):
                awaiting += 1
            elif fr and fr["gates"]:
                g = json.loads(fr["gates"])
                reasons += [f"{cam.name} {k}: {c['note']}" for k, c in g.get("checks", {}).items()
                            if c.get("status") == "fail" and c.get("note")]
        if awaiting and not readings:
            reasons.insert(0, f"{awaiting} cam{'s' if awaiting > 1 else ''} clear but not read yet; reader is off")
        st = fusion.fuse(r["name"], readings, reasons, fogged)
        if fogged and readings:
            print(f"{rid:22s} {fogged} upper cam{'s' if fogged > 1 else ''} in fog (held frames): never \"clear\"")
        con.execute("insert into resort_state(resort, ts, verdict, line, fused) values (?,?,?,?,?)",
                    (rid, now_utc().isoformat(), st.verdict, st.line, json.dumps(st.fused)))
        con.commit()
        out.append(st)
        print(f"{st.verdict:8s} {st.line}")
    return out


def auto_reference(reg, con) -> None:
    """Pick each cam's sharpest passing daylight frame as its clear-day reference."""
    for cam in reg.cams:
        rows = con.execute("select path, gates from frames where cam=? and gate_status='pass' and path is not null",
                           (cam.id,)).fetchall()
        best = None
        for r in rows:
            m = json.loads(r["gates"])["metrics"]
            if m.get("sun_elevation", -90) < 5:
                continue
            if best is None or m["edges"] > best[1]:
                best = (r["path"], m["edges"])
        if best:
            set_reference(cam.id, best[0])
        else:
            print(f"{cam.id:22s} no daylight pass frame yet")


def describe_new(reg, con) -> None:
    """One-time profile for cams without a description, from this run's clear daylight frame.

    Runs before the read step (12-19): a cam whose reference was just reset has no profile, and Haiku reads only cams that
    have one, so with the profile written after the read every reset cost the cam a pass, and the first passes with the API
    back would have left about 75 cams dark (lab/api_return_replay.py)."""
    from . import describe, apistate
    off, why = apistate.off(con)
    if off:
        print(f"API off ({why}); skipping profiles")
        return
    done = {r["cam"] for r in con.execute("select cam from cam_profiles")}
    since = (now_utc() - timedelta(hours=1)).isoformat()
    for cam in reg.cams:
        if cam.describe or cam.id in done:
            continue
        row = con.execute("select path, gates, ts from frames where cam=? and ts>=? and gate_status in ('pass','degraded') "
                          "and path is not null order by ts desc limit 1", (cam.id, since)).fetchone()
        if not row or not Path(row["path"]).exists():
            continue
        sun = json.loads(row["gates"] or "{}").get("metrics", {}).get("sun_elevation", -90)
        if sun < 10 and sun < gates.daylight_floor(cam, datetime.fromisoformat(row["ts"]), 10):
            continue
        try:
            prof = describe.call(describe.build_request(cam.resort_name, Image.open(row["path"]).convert("RGB")))
        except Exception as e:
            if apistate.is_billing_error(e):  # out of credits: one failed call settles it, and the read step goes to the student
                apistate.mark_off(con, f"{type(e).__name__}: {e}")
                return
            print(f"{cam.id:30s} PROFILE ERROR {type(e).__name__}: {str(e)[:150]}")
            continue
        describe.save(con, cam.id, prof, describe.PROFILE_MODEL)
        print(f"{cam.id:30s} {prof.get('role') or '?':7s} usable={prof.get('usable')} {prof.get('name')}: {prof.get('describe', '')[:90]}")


def verify_run(reg, con) -> None:
    """Owner D49: independent second reads of a sample of this run's reads."""
    from . import verify
    verify.ensure(con)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set; skipping verification")
        return
    def record(row_id, cam, ts, phase, model, check, result):
        con.execute("insert or ignore into verifications(reading_id, cam, resort, ts, phase, model, fields, tiebreak, created) "
                    "values (?,?,?,?,?,?,?,?,?)", (row_id, cam.id, cam.resort_id, ts, phase, model,
                                                  json.dumps(check), json.dumps(result), verify.now_iso()))
        bad = [f for f, ok in result["compare"].items() if ok is False or (f == "stake_inches" and ok and ok > 1)]
        print(f"{cam.id:30s} {phase:7s} {'FALSE FRESH ' if result['false_fresh'] else ''}disagree={bad}")

    # 1. Results of last pass's batched checks (half price, same model and questions).
    use_batch = os.environ.get("SNOWCAM_BATCH", "1") != "0"
    try:
        done = verify.collect_batches(con)
    except Exception as e:
        print(f"batch collect failed ({type(e).__name__}: {str(e)[:120]}); will retry next pass")
        done = []
    for p, check, err in done:
        try:
            cam = reg.cam(p["cam"])
        except KeyError:
            continue
        if err:
            print(f"{cam.id:30s} batched check lost: {err}")
            continue
        r = con.execute("select fields from readings where id=?", (p["reading_id"],)).fetchone()
        if r is None:
            continue
        first = json.loads(r["fields"])
        record(p["reading_id"], cam, p["ts"], p["phase"], p["model"], check,
               {"compare": verify.compare(first, check), "false_fresh": verify.false_fresh(first, check), "batched": True})
    if done:
        print(f"collected {sum(1 for _, c, e in done if not e)} batched checks ({sum(1 for *_, e in done if e)} lost)")
    con.commit()

    from . import apistate
    off, why = apistate.off(con)
    if off:  # owner 12-04: no new checks while the API is off; publish states hold
        print(f"API off ({why}); no new checks this pass")
        return
    # 2. This pass's picks: spot checks now, first-100 and re-checks into a batch.
    since = (now_utc() - timedelta(hours=0.5)).isoformat()
    picks = [(row, cam, phase) for row, cam, phase in verify.pick(con, reg, since, random.Random())
             if row["path"] and Path(row["path"]).exists()]
    if use_batch:
        try:  # snow-day checks (phase "storm"), from the weather forecast; never counted for publishing
            storm = [(row, cam, phase) for row, cam, phase in verify.storm_pick(
                con, reg, since, {row["id"] for row, _, _ in picks}, random.Random()) if row["path"] and Path(row["path"]).exists()]
        except Exception as e:
            print(f"storm picks failed ({type(e).__name__}: {str(e)[:120]})")
            storm = []
        if storm:
            print(f"storm checks: {len(storm)} frames from snowy resorts")
        to_batch = [(row, cam, phase, verify.build_request(cam, Image.open(row["path"]).convert("RGB"), _ref(cam.id)[0],
                                                           verify.INITIAL_MODEL))
                    for row, cam, phase in picks + storm if phase in ("initial", "late", "storm", "storm-hard")]
        picks = [x for x in picks if x[2] not in ("initial", "late")]
        try:
            bid = verify.submit_batch(con, to_batch)
            if bid:
                print(f"batched {len(to_batch)} checks ({bid}); results next pass")
        except Exception as e:
            print(f"batch submit failed ({type(e).__name__}: {str(e)[:120]}); these frames go unchecked")
    if not picks:
        print("nothing to verify now")
        return

    published = {r["resort"]: set(json.loads(r["fields"] or "[]"))
                 for r in con.execute("select resort, fields from publish_state where publish=1")}

    def run(item):
        row, cam, phase = item
        frame = Image.open(row["path"]).convert("RGB")
        ref, _ = _ref(cam.id)
        first = json.loads(row["fields"])
        model = verify.INITIAL_MODEL if phase in ("initial", "late") else verify.SPOT_MODEL
        try:
            check = verify.call(verify.build_request(cam, frame, ref, model))
            cmp_, ff = verify.compare(first, check), verify.false_fresh(first, check)
            result = {"compare": cmp_, "false_fresh": ff}
            # Spot checks: a cheap verifier that confidently contradicts a published field gets a
            # Sonnet tie-break before it counts; other disagreements are left unscored.
            need = False
            if phase == "spot":
                need, scored = verify.spot_triage(first, check, published.get(cam.resort_id, set()))
                if not need:
                    result = {"compare": scored, "false_fresh": False, "triaged": True}
            if phase == "spot" and need:
                check2 = verify.call(verify.build_request(cam, frame, ref, verify.INITIAL_MODEL))
                result = {"compare": verify.compare(first, check2), "false_fresh": verify.false_fresh(first, check2),
                          "spot_fields": check}
                check, model = check2, verify.INITIAL_MODEL
            return item, model, check, result, None
        except Exception as e:
            return item, model, None, None, e

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(run, picks))
    for (row, cam, phase), model, check, result, err in results:
        if err is not None:
            print(f"{cam.id:30s} VERIFY ERROR {type(err).__name__}: {str(err)[:150]}")
            continue
        record(row["id"], cam, row["ts"], phase, model, check, result)
    con.commit()


def check_publish(reg, con) -> None:
    """Flip publish on when a resort passes the D49 check; off when spot checks slip."""
    from . import verify
    verify.ensure(con)
    if n := verify.rescore(con):
        print(f"re-scored {n} stored checks")
    for rid in reg.resorts:
        st = con.execute("select publish, fields from publish_state where resort=?", (rid,)).fetchone()
        if st and st["publish"]:
            fields = json.loads(st["fields"] or "[]")
            ev = verify.evaluate(con, rid, keep=set(fields))
            if ev["reads"] < verify.SAMPLE_TARGET and not verify.early_done(con, rid, fields):
                # published early: the full check keeps running until 100 or a clear early finish
                if not verify.has_snow(ev["fields_ok"]):
                    when = verify.now_iso()
                    con.execute("update publish_state set publish=0, summary=?, changed=? where resort=?",
                                (json.dumps(dict(ev, unpublished="no snow field holds 85%")), when, rid))
                    verify.mark_unpublished(con, rid, when)
                    print(f"{rid:16s} UNPUBLISHED: no snow field holds 85% ({ev['reads']} checks)")
                elif ev["fields_ok"] != sorted(fields):
                    con.execute("update publish_state set fields=?, summary=? where resort=?",
                                (json.dumps(ev["fields_ok"]), json.dumps(ev), rid))
                    print(f"{rid:16s} fields {sorted(fields)} -> {ev['fields_ok']}")
                else:
                    con.execute("update publish_state set summary=? where resort=?", (json.dumps(ev), rid))
                    print(f"{rid:16s} live, checking {ev['reads']}/{verify.SAMPLE_TARGET}, agreement {ev['agreement']}")
                continue
            ok, why = verify.spot_ok(con, rid, fields)
            if not ok:
                when = verify.now_iso()
                con.execute("update publish_state set publish=0, summary=?, changed=? where resort=?",
                            (json.dumps({"unpublished": why}), when, rid))
                verify.mark_unpublished(con, rid, when)
                print(f"{rid:16s} UNPUBLISHED: {why}")
            elif extra := verify.late_fields(con, rid, fields):
                con.execute("update publish_state set fields=? where resort=?",
                            (json.dumps(sorted(set(fields) | set(extra))), rid))
                print(f"{rid:16s} fields + {extra} (initial checks re-scored with current cam blocks)")
            continue
        ev = verify.evaluate(con, rid)
        if ev["ready"]:
            con.execute("insert or replace into publish_state(resort, publish, fields, summary, changed) values (?,?,?,?,?)",
                        (rid, 1, json.dumps(ev["fields_ok"]), json.dumps(ev), verify.now_iso()))
            print(f"{rid:16s} PUBLISHED fields={ev['fields_ok']} agreement={ev['agreement']}")
        elif ev["reads"]:
            again = " since taken off" if verify.window_start(con, rid) else ""
            print(f"{rid:16s} checking{again}: {ev['reads']}/{verify.SAMPLE_TARGET} reads over {ev['days']} days, "
                  f"agreement {ev['agreement']}, false fresh {ev['false_fresh']}")
    con.commit()


def reference_missing(reg, con) -> None:
    """Give cams without a clear-day reference this run's frame, if it is a clean daylight pass."""
    since = (now_utc() - timedelta(hours=1)).isoformat()
    for cam in reg.cams:
        if store.reference_path(cam.id).exists():
            continue
        row = con.execute("select path, gates from frames where cam=? and ts>=? and gate_status='pass' "
                          "and path is not null order by ts desc limit 1", (cam.id, since)).fetchone()
        if not row or not Path(row["path"]).exists():
            continue
        m = json.loads(row["gates"] or "{}").get("metrics", {})
        sun = m.get("sun_elevation", -90)
        if sun >= 15 or (sun >= gates.LOW_SUN_MIN and sun >= gates.daylight_floor(cam, now_utc(), 15)):
            set_reference(cam.id, row["path"])
    reference_refresh(reg, con)


# A cam that fails only the "moved" gate on nearly every daylight frame for a day has a new fixed
# view (re-aimed or a new preset): give it a new reference and a new profile instead of fetching it
# for nothing (2026-11-26; Park City Orange Bubble and Timberline were stuck like this for days).
MOVED_SHARE = 0.9
MOVED_MIN_FRAMES = 6
# 12-08: the window is 30 h, not 24, and "daylight" is 10 deg or the day's sun peak less 2 where the sun stays
# lower. In December a northern cam has only ~5-6 hourly frames above 10 deg a day (Windham 14Z-19Z), so a lost
# pass or pass-timing jitter at the 24 h edge left it under MOVED_MIN_FRAMES and its only cam "No read" for days
# after a re-aim; at 61 N (Alyeska) the sun never reaches 10 deg, so a moved cam could never reset at all.
MOVED_WINDOW_H = 30
MOVED_SUN = 10.0
# 12-10: Windham's re-aimed cam (steady 0.15 shift since 12-07 13Z) never reset because 1-6 low-sun glare frames a day
# could not be matched at all, holding the moved share at 80-85%. Unmatched frames now drop out of the share while they are
# at most a quarter of the window. Replay 11-24..12-10 (lab/moved_replay.py, resets only on a daylight pass's own frame):
# 19 -> 34 resets in 17 days, Windham 12-10 15Z; the rest steady new views (Killington 4893 0.09, Okemo roundhouse 0.31, Jay Peak).
MOVED_UNMATCHED_CAP = 0.25
# A reference the matcher can no longer match at all ("could not match features", gate degraded, not
# fail) on nearly every clear daylight frame of a day is just as stale (12-05: 37 of 250 cams, 12-04
# 05Z to 12-05 21Z). Most are mid-November references of the same view before snow (Breckenridge,
# Crested Butte, Okemo), some were taken in fog or into the sun (three Killington cams, Vail Eagle's
# Nest), so their visibility gate compares fog with fog; a few views really changed (Deer Valley
# XZjubaPbamE now shows lift towers, Taos base is re-framed). Same remedy, from a clear frame (no
# failed gate, visibility pass), at most UNMATCHED_PER_PASS cams a pass, and only while the API works:
# the cleared profile needs describe-new (Sonnet, ~$0.005 a cam), which API-off mode pauses.
UNMATCHED = "could not match"
UNMATCHED_PER_PASS = 6
# 12-19: at most once a week per cam. On flat or low light a fresh reference loses the matcher within a day as well (the frames
# are still read: "could not match" never holds one), so a replay of 12-16..12-18 with the API on reset 106 times at 82 cams, about
# 35 a day without end, each with a new Sonnet profile (~$0.20 a day). A cam that really turned is the moved rule's job.
UNMATCHED_EVERY_D = 7
# 12-08: both rules count only frames gated against the current reference. Before, the 30 h window kept
# frames judged against the reference just replaced, so a cam the matcher loses again within hours (Taos
# base, reset 17:19Z, "could not match" again by 19:18Z) qualified for another reset at once: every pass,
# each one clearing the profile (a new Sonnet describe, and no Haiku reads until it is done). Resets now
# record set_at in the reference's metrics.json; references without it keep the whole window.


def _ref_set_at(cam_id: str) -> str | None:
    mp = store.reference_path(cam_id).with_name("metrics.json")
    try:
        return json.loads(mp.read_text()).get("set_at")
    except (OSError, ValueError):
        return None


def reference_refresh(reg, con) -> None:
    from . import apistate
    now = now_utc()
    since = (now - timedelta(hours=MOVED_WINDOW_H)).isoformat()
    api_on = not apistate.off(con)[0]
    unmatched_cams = []
    for cam in reg.cams:
        if cam.pans or not store.reference_path(cam.id).exists():  # a panning cam has no one view to reset to
            continue
        rows = con.execute("select path, gates, gate_status from frames where cam=? and ts>=? and path is not null "
                           "order by ts", (cam.id, max(since, _ref_set_at(cam.id) or since))).fetchall()
        if len(rows) < MOVED_MIN_FRAMES:
            continue
        floor = gates.daylight_floor(cam, now, MOVED_SUN)
        day = []
        for r in rows:
            g = json.loads(r["gates"] or "{}")
            if (g.get("metrics", {}).get("sun_elevation") or -90) >= floor:
                day.append((r, g.get("checks", {})))
        if len(day) < MOVED_MIN_FRAMES:
            continue
        # Frames the matcher could not match at all (low-sun glare) say nothing about whether the view moved, so
        # they leave the share's denominator while they are at most MOVED_UNMATCHED_CAP of the window (12-10).
        matched = [d for d in day if d[1].get("moved", {}).get("status") != "degraded"]
        moved = [ch.get("moved", {}).get("status") == "fail" for _, ch in matched]
        # A stale frame repeats the frame before it, so it says nothing new about the view (12-07: Windham's
        # Brownrice snapshot re-aimed to a wider view at 13Z and repeats itself for hours; a stale fail among
        # the last 3 would hold the reset another day while its only cam stays "No read").
        only_moved = all(all(v.get("status") != "fail" for k, v in ch.items() if k not in ("moved", "stale"))
                         for _, ch in matched[-3:])
        if (len(matched) >= MOVED_MIN_FRAMES and len(day) - len(matched) <= MOVED_UNMATCHED_CAP * len(day)
                and matched[-1] is day[-1] and sum(moved) / len(matched) >= MOVED_SHARE and moved[-1] and only_moved):
            latest = day[-1][0]
            if not Path(latest["path"]).exists():
                continue
            set_reference(cam.id, latest["path"])
            con.execute("delete from cam_profiles where cam=?", (cam.id,))  # re-describe the new view
            con.commit()
            print(f"{cam.id:22s} new view: reference reset and profile cleared ({sum(moved)}/{len(day)} daylight frames moved)")
            continue
        set_at = _ref_set_at(cam.id)
        if set_at and set_at > (now - timedelta(days=UNMATCHED_EVERY_D)).isoformat():
            continue
        clear = [d for d in day if (ch := d[1]).get("visibility", {}).get("status") == "pass"
                 and all(v.get("status") != "fail" for v in ch.values())]
        unmatched = [UNMATCHED in (ch.get("moved", {}).get("note") or "") for _, ch in clear]
        if (len(clear) >= MOVED_MIN_FRAMES and sum(unmatched) / len(clear) >= MOVED_SHARE
                and clear[-1] is day[-1] and unmatched[-1] and Path(clear[-1][0]["path"]).exists()):
            unmatched_cams.append((sum(unmatched), cam.id, clear[-1][0]["path"], len(clear)))
    if unmatched_cams and not api_on:
        print(f"stale references held while the API is off (profiles can't be redone): {len(unmatched_cams)} cams")
        return
    for n, cam_id, path, of in sorted(unmatched_cams, reverse=True)[:UNMATCHED_PER_PASS]:
        set_reference(cam_id, path)
        con.execute("delete from cam_profiles where cam=?", (cam_id,))
        con.commit()
        print(f"{cam_id:22s} reference no longer matches: reset and profile cleared ({n}/{of} clear daylight frames unmatched)")


def set_reference(cam_id: str, frame_path: str) -> None:
    dst = store.reference_path(cam_id)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(frame_path, dst)
    m = gates.metrics(Image.open(dst).convert("RGB"))
    m["set_at"] = now_utc().isoformat()  # reference_refresh counts only frames gated against this reference
    dst.with_name("metrics.json").write_text(json.dumps(m))
    print(f"{cam_id:22s} reference <- {frame_path} (edges {m['edges']:.1f})")


def report(reg, con, out: Path) -> Path:
    """Contact sheet of the latest frame per cam with gate results; private, for review."""
    out.parent.mkdir(parents=True, exist_ok=True)
    cards = []
    for cam in reg.cams:
        f = con.execute("select * from frames where cam=? order by ts desc limit 1", (cam.id,)).fetchone()
        if not f:
            continue
        g = json.loads(f["gates"]) if f["gates"] else {}
        rd = con.execute("select fields, notes from readings where frame_id=?", (f["id"],)).fetchone()
        rel = os.path.relpath(f["path"], out.parent) if f["path"] else ""
        notes = "; ".join(f"{k}: {c['note']}" for k, c in g.get("checks", {}).items() if c.get("note"))
        reading = ""
        if rd:
            fl = json.loads(rd["fields"])
            reading = "<br>".join(f"{k}: {v.get('value')} ({v.get('conf')})" for k, v in fl.items() if isinstance(v, dict))
        cards.append(
            f"<figure class='{html.escape(f['gate_status'] or 'fail')}'>"
            + (f"<img src='{html.escape(rel)}' loading='lazy'>" if rel else "<div class='noimg'>no image</div>")
            + f"<figcaption><b>{html.escape(cam.resort_name)} · {html.escape(cam.name)}</b> "
            f"<span class='pill'>{html.escape((f['gate_status'] or 'fail').upper())}</span><br>"
            f"<small>{html.escape(f['ts'][:16].replace('T', ' '))} UTC · role {cam.role}</small><br>"
            f"<small>{html.escape(notes) or 'all checks pass'}</small>"
            + (f"<div class='rd'>{reading}</div>" if reading else "") + "</figcaption></figure>"
        )
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>Snow cam pass</title><style>
body{{font:14px system-ui;margin:16px;background:#f6f6f4;color:#222}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}}
figure{{margin:0;background:#fff;border-radius:8px;overflow:hidden;border:2px solid #ddd}}
figure.fail{{border-color:#d9534f}} figure.degraded{{border-color:#e0a800}} figure.pass{{border-color:#4a9a4a}}
img{{width:100%;display:block}} figcaption{{padding:8px}} .pill{{font-size:11px;padding:1px 6px;border-radius:8px;background:#eee}}
.rd{{margin-top:6px;font-size:12px;color:#444}}</style>
<h1>Snow cam pass</h1><div class=grid>{''.join(cards)}</div>"""
    out.write_text(page)
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="snowcam")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--loop", type=float, default=0, help="minutes between passes; 0 = once")
    c.add_argument("--hours", type=float, default=0, help="stop looping after this many hours")
    c.add_argument("--only", nargs="*")
    c.add_argument("--read", action="store_true", help="read usable frames after each pass")
    r = sub.add_parser("read")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--samples", type=int, default=1)
    r.add_argument("--since-hours", type=float, default=2)
    r.add_argument("--limit", type=int)
    sub.add_parser("fuse")
    s = sub.add_parser("set-reference")
    s.add_argument("cam")
    s.add_argument("frame")
    sub.add_parser("auto-reference")
    sub.add_parser("describe-new")
    sub.add_parser("verify")
    sub.add_parser("check-publish")
    sub.add_parser("reference-missing")
    fx = sub.add_parser("export-feed")
    fx.add_argument("--out", default=str(ROOT / "feed" / "conditions.json"))
    ar = sub.add_parser("archive", help="this pass's daytime reads as part zips (private dataset)")
    ar.add_argument("--since-hours", type=float, default=0.5)
    ar.add_argument("--out", default=str(ROOT / "data" / "archive"))
    ar.add_argument("--tag", default=datetime.now(timezone.utc).strftime("%H%M%S"))
    mg = sub.add_parser("archive-merge", help="merge a day's part zips into one zip")
    mg.add_argument("out")
    mg.add_argument("parts", nargs="+")
    rt = sub.add_parser("retractions", help="replay pre-fix fusions; list tie-picked values in snowcam/retractions.json (DR4)")
    rt.add_argument("--since", default="2026-11-27T00:00:00+00:00")
    rt.add_argument("--unlikely-since", help="instead: add passes since then that stored guns on / snowing the forecast rules out (12-16)")
    sub.add_parser("savings", help="model calls skipped per day")
    sub.add_parser("stake-gate", help="clean-board gate (shadow) against Sonnet stake reads")
    st = sub.add_parser("student-shadow", help="run the student reader beside this pass's reads (shadow)")
    st.add_argument("--since-hours", type=float, default=0.5)
    st.add_argument("--check-only", action="store_true", help="exit 0 only if there are frames to read")
    sub.add_parser("student-report", help="student vs Haiku against the random Sonnet checks")
    sub.add_parser("weather", help="refresh NWS forecasts (every 3 h per resort) and print snowy resorts")
    sub.add_parser("lab-spend", help="import lab-run spend (data/labcost/*.json from the labcost branch) into calls")
    cp = sub.add_parser("cost", help="actual model spend per day, from recorded token usage")
    cp.add_argument("--days", type=int, default=7)
    hc = sub.add_parser("health", help="daily health check, no model calls")
    hc.add_argument("--runs", help="gh run list JSON for collect.yml")
    hc.add_argument("--feeds", help='generated_at of the published feed copies: {"main": ..., "backup": ...}')
    hc.add_argument("--previous", help="file with the open health issue's body, to mark new findings")
    hc.add_argument("--out", default=str(ROOT / "data" / "health.md"))
    ys = sub.add_parser("yt-scan", help="frozen YouTube cams vs the IDs on the resort's own cam page (no model calls)")
    ys.add_argument("only", nargs="*", help="also scan these resorts")
    sub.add_parser("slim-gates", help="S8: slim gates JSON on frames older than 3 days (keeps the database small)")
    rp = sub.add_parser("report")
    rp.add_argument("--out", default=str(ROOT / "data" / "report.html"))
    a = ap.parse_args(argv)

    reg = load_registry()
    con = store.connect()
    from . import describe
    describe.apply(reg, con)
    from . import ytscan
    ytscan.apply_follow(reg, con)
    if a.cmd == "yt-scan":
        for row in ytscan.scan(reg, con, reg.defaults.get("user_agent", "snowcam/0.1"), a.only):
            print(json.dumps(row))
        return
    if a.cmd == "slim-gates":
        print(f"slim-gates: {store.slim_old_gates(con, now_utc())} frames slimmed")
        return
    if a.cmd == "retractions":
        from . import retract
        if a.unlikely_since:
            res = retract.merge(retract.replay_unlikely(con, a.unlikely_since), retract.replay_lean(reg, con, a.unlikely_since))
            res = retract.merge(res, retract.replay_no_run(reg, con, a.unlikely_since))
            res = retract.merge(res, retract.replay_clear(reg, con, a.unlikely_since))
            res = retract.merge(res, retract.replay_crowds(reg, con, a.unlikely_since))
            res = retract.merge(res, retract.replay_guns(reg, con, a.unlikely_since))
            res = retract.merge(res, retract.replay_new_snow(reg, con, a.unlikely_since))
            data = json.loads(retract.PATH.read_text())
            data.update(warm="guns on / snowing stored with the forecast above 5 C, or snowing with a chance of precipitation "
                             "of at most 10% (held at the read since 12-16); not snowing while a cam leaned snowing in a wet "
                             "hour (blank since 12-16); new snow / no new snow against the snow forecast (held since 12-17), and both against the snow that fell (12-19, 12-20)",
                        no_run="snow cover that leaned on a cam with no ski run in view (not read there since 12-17)",
                        clear="visibility clear while an upper cam was in fog, read or held back by the gate (blank since 12-17)",
                        crowds="base busyness from an unsure \"busy\" read or a cam with no base area in view (not read since 12-17), or quiet from a cam that sweeps between views (12-21)",
                        guns="snow guns off while a cam saw them running, or on from a cam that can never tell (12-18)",
                        new_snow="no new snow while another cam's new snow was held for want of forecast snow (blank since 12-18)",
                        retracted=retract.merge(data["retracted"], res))
            retract.PATH.write_text(json.dumps(data, indent=1) + "\n")
            print(f"{sum(len(v) for v in res.values())} reads at {len(res)} resorts added -> {retract.PATH}")
            return
        res = retract.replay(reg, con, a.since)
        retract.PATH.write_text(json.dumps({"why": "tied fusion votes broken at random before 2dc512b (DR3/DR4)",
                                            "until": retract.FIX_AT, "retracted": res}, indent=1) + "\n")
        print(f"{sum(len(v) for v in res.values())} reads at {len(res)} resorts -> {retract.PATH}")
        return
    if a.cmd == "collect":
        end = time.time() + a.hours * 3600 if a.hours else None
        while True:
            print(f"--- pass {now_utc().isoformat(timespec='seconds')}")
            collect_once(reg, con, a.only)
            if a.read:
                read_pending(reg, con, dry_run=not os.environ.get("ANTHROPIC_API_KEY"), samples=1, since_hours=0.5, limit=None)
                fuse_all(reg, con)
            if not a.loop or (end and time.time() > end):
                break
            time.sleep(a.loop * 60 + random.uniform(-60, 60))
    elif a.cmd == "read":
        read_pending(reg, con, a.dry_run, a.samples, a.since_hours, a.limit)
        if not a.dry_run:
            fog_held(reg, con, a.since_hours)
    elif a.cmd == "fuse":
        fuse_all(reg, con)
    elif a.cmd == "set-reference":
        set_reference(a.cam, a.frame)
    elif a.cmd == "auto-reference":
        auto_reference(reg, con)
    elif a.cmd == "verify":
        verify_run(reg, con)
    elif a.cmd == "weather":
        from . import weather
        weather.refresh(reg, con)
        try:
            print(weather.refresh_observed(reg, con))
        except Exception as e:  # the forecast rules still stand without it
            print(f"observed snow: not fetched ({type(e).__name__}: {str(e)[:100]})")
        print(weather.report(reg, con))
    elif a.cmd == "check-publish":
        check_publish(reg, con)
    elif a.cmd == "describe-new":
        describe_new(reg, con)
    elif a.cmd == "reference-missing":
        reference_missing(reg, con)
    elif a.cmd == "export-feed":
        from . import feed
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(feed.build(reg, con), indent=1) + "\n")
        print(out)
    elif a.cmd == "archive":
        from . import archive
        since = (now_utc() - timedelta(hours=a.since_hours)).isoformat()
        for p in archive.build_part(reg, con, since, Path(a.out), a.tag):
            print(p)
    elif a.cmd == "archive-merge":
        from . import archive
        archive.merge([Path(p) for p in a.parts], Path(a.out))
    elif a.cmd == "savings":
        from . import archive
        print(archive.savings(con))
    elif a.cmd == "health":
        from . import health
        runs = json.loads(Path(a.runs).read_text()) if a.runs and Path(a.runs).exists() else None
        prev = health.previous_keys(Path(a.previous).read_text()) if a.previous and Path(a.previous).exists() else set()
        now = now_utc()
        feeds = json.loads(Path(a.feeds).read_text()) if a.feeds and Path(a.feeds).exists() else None
        findings, spend_line = health.check(reg, con, runs, now, feeds)
        Path(a.out).write_text(health.render(findings, spend_line, now, prev))
        print(Path(a.out).read_text())
    elif a.cmd == "student-shadow":
        since = (now_utc() - timedelta(hours=a.since_hours)).isoformat()
        if a.check_only:
            n = con.execute("select count(*) from readings r join frames f on f.id=r.frame_id where r.ts>=? "
                            "and f.gates like '%sun_elevation%' and f.path is not null", (since,)).fetchone()[0]
            raise SystemExit(0 if n else 1)
        from . import student
        student.shadow(reg, con, since)
    elif a.cmd == "student-report":
        from . import student
        print(student.report(con))
    elif a.cmd == "stake-gate":
        from . import stakegate
        print(stakegate.report(con))
    elif a.cmd == "lab-spend":
        from . import labspend
        n, usd = labspend.import_dir(con, store.DATA / "labcost")
        print(f"lab spend: imported {n} run(s), ${usd:.2f}")
    elif a.cmd == "cost":
        print(cost_table(con, a.days))
    elif a.cmd == "report":
        print(report(reg, con, Path(a.out)))
    if reader.CALLS:
        store.flush_calls(con)


if __name__ == "__main__":
    main()
