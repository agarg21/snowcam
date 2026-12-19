"""Public text feed for the resort conditions pages (Family Tripwise D47/D48).

Only text leaves the pipeline: status, one line, fields that passed the confidence bar, read
times and the resort's own cam page. No images, no frame paths, nothing about people.
A resort whose `publish` flag is false in registry.yaml is shown as "No read" with no claims,
so pages can be built while its reads are still being checked.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from .fusion import BUSY3, COVER, FUSED_FIELDS, SLOPE_ROLES, judge

LABELS = {"Go": "Looks good", "OK": "Fair", "Busy": "Busy", "Thin cover": "Thin cover",
          "Lifts idle": "Lifts not moving", "No read": "No read"}
NO_READ = {"offline": "feed offline", "dark": "dark", "stale": "feed frozen",
           "visibility": "fogged in", "moved": "view moved", "fetch": "no recent frame"}
# The same reasons inside the public line (pages print it; avoid their blocked words: open, closed, trail, run ...).
NO_READ_LINE = {"fogged in": "fog, whiteout or a covered lens", "dark": "dark", "feed frozen": "the cam image is frozen",
                "feed offline": "cam offline", "no recent frame": "no new cam image", "view moved": "the cam view moved",
                "not read yet": "not read yet", "unclear view": "unclear view"}
PUBLIC_FIELDS = ["fresh_snow", "stake_new_snow", "snow_cover", "visibility", "snowmaking",
                 "lifts_moving", "base_busyness", "lift_line", "precip_now"]
# Public names and values: the page script shows "<label>: <value>" and accepts only these keys.
PUBLIC_NAME = {"precip_now": "falling_snow"}
PUBLIC_VALUE = {
    "snow_cover": COVER,
    "base_busyness": BUSY3,
    "lifts_moving": {"yes": "moving", "no": "not moving"},
    "precip_now": {"none": "no", "snow": "yes", "rain_or_mix": "rain or mix"},
}
VALIDATING = "Cam reads for this resort are still being checked before we publish them."


def _iso(ts: str | None) -> str | None:
    return datetime.fromisoformat(ts).astimezone(timezone.utc).isoformat(timespec="seconds") if ts else None


def no_read_reason(gates_json: str | None) -> str:
    """Public reason for a failed frame. A frame that repeats the same image in daylight is a
    frozen feed even when that image is a night shot (Bristol 12-07..12-09 showed "dark" all day)."""
    g = json.loads(gates_json or "{}")
    checks = g.get("checks", {})
    failed = [k for k, c in checks.items() if c.get("status") == "fail"]
    if not failed:
        return "unclear view"
    sun = (g.get("metrics") or {}).get("sun_elevation")
    if "stale" in failed and "dark" in failed and sun is not None and sun > 0:
        return NO_READ["stale"]
    return NO_READ.get(failed[0], "unclear view")


def no_read_line(name: str, cams: list[dict]) -> str:
    """Plain "No read" line for parents, from the cams' public reasons. Fusion's own line names cam ids, gates
    and reader state ("6526ffaa1c3b... visibility: ... edges far below clear-day reference"): for logs only."""
    view = [c for c in cams if c["role"] != "stake"] or cams  # a clear snow stake is not a clear view
    why = Counter(NO_READ_LINE.get(c["no_read"], "unclear view") for c in view if c["no_read"])
    if not why:
        return f"{name}: no clear view right now."
    return f"{name}: no clear view right now ({'; '.join(k for k, _ in why.most_common(2))})."


def ps_changed(con, rid):
    r = con.execute("select changed from publish_state where resort=?", (rid,)).fetchone()
    return r["changed"] if r else None


def build(reg, con, window_min: int = 45, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(minutes=window_min)).isoformat()
    from .store import CARRY_MAX_H, current_reading
    carry_since = (now - timedelta(hours=CARRY_MAX_H, minutes=window_min)).isoformat()
    out = {"generated_at": now.isoformat(timespec="seconds"), "window_minutes": window_min, "resorts": {}}
    # Values earlier snapshots published that are known artifacts (DR4): resort -> read_at -> fields.
    from . import retract
    out["retracted"] = retract.load(now)
    for rid, r in reg.resorts.items():
        ps = None
        try:
            ps = con.execute("select publish, fields, summary from publish_state where resort=?", (rid,)).fetchone()
        except Exception:
            pass
        # Owner D49: the automated check decides; registry `publish: true` is a manual override.
        publish = bool(r.get("publish", False)) or bool(ps and ps["publish"])
        allowed = set(json.loads(ps["fields"])) if ps and ps["publish"] and ps["fields"] else None
        st = con.execute("select ts, verdict, line, fused from resort_state where resort=? order by id desc limit 1",
                         (rid,)).fetchone()
        cams, used = [], 0
        for cam in [c for c in reg.by_resort(rid) if c.usable]:
            # Same rule as fusion: a read carried over a same-view or calm skip counts (with its own time).
            rd = current_reading(con, cam.id, since, carry_since)
            fr = con.execute("select ts, gate_status, gates from frames where cam=? and ts>=? order by ts desc limit 1",
                             (cam.id, since)).fetchone()
            no_read = None
            if not rd:
                if not fr:
                    no_read = "no recent frame"
                elif fr["gate_status"] == "fail":
                    no_read = no_read_reason(fr["gates"])
                else:
                    no_read = "not read yet"
            used += bool(rd)
            cams.append({"name": cam.name, "role": cam.role,
                         "read_at": _iso(rd["ts"]) if rd else None, "no_read": no_read})
        entry = {"publish": publish, "name": r["name"], "state": r.get("state"),
                 "lat": r.get("lat"), "lon": r.get("lon"), "tz": r.get("tz"), "cam_page": r.get("cam_page"),
                 "cams_used": used, "cams_total": len(cams), "cams": cams}
        try:  # NWS snow forecast (owner 11-29); omitted when stale or missing, never guessed
            from . import weather
            fc = weather.forecast(con, rid, r, now) if r.get("lat") is not None else None
        except Exception:
            fc = None
        if fc:
            entry["forecast"] = fc
        try:  # snow that fell in the last 24 h, NOAA analysis (12-19); omitted when missing or old
            from . import weather
            fell = weather.observed_block(con, rid, now)
        except Exception:
            fell = None
        if fell:
            entry["observed_snow"] = fell
        fused = json.loads(st["fused"]) if st and st["fused"] else {}
        if publish and st:
            conf = fused.get("conf", {})
            ok = lambda k: allowed is None or k in allowed
            # Verdict and line come only from fields that passed the check.
            checked = {k: fused.get(k) if ok(k) else None for k in FUSED_FIELDS + ["stake_inches"]}
            slope = any(c["read_at"] and c["role"] in SLOPE_ROLES for c in cams)
            # No cam read stands: say so; never publish fusion's own line (it is not limited to checked fields).
            verdict, line = (judge(r["name"], checked, slope) if used
                             else ("No read", no_read_line(r["name"], cams) if st["verdict"] == "No read" else None))
            stake = checked["stake_inches"] if used else None
            entry.update(status=LABELS.get(verdict, "No read"), label=LABELS.get(verdict, "No read"),
                         verdict=verdict, line=line, read_at=_iso(st["ts"]),
                         fields={PUBLIC_NAME.get(k, k): {"value": PUBLIC_VALUE.get(k, {}).get(v, v).replace("_", " "),
                                                         "conf": conf.get(k)}
                                 for k in PUBLIC_FIELDS if (v := checked.get(k)) is not None} if used else {},
                         stake_inches=stake, stake_conf=conf.get("stake_inches") if stake is not None else None)
            if ps and ps["publish"] and ps["summary"]:
                sm = json.loads(ps["summary"])
                # Agreement over the fields shown, not fields still being checked.
                shown = [sm.get("detail", {}).get(k, {}) for k in (allowed or []) if k != "stake_inches"]
                n = sum(d.get("n", 0) for d in shown)
                agree = round(sum(d["agreement"] * d["n"] for d in shown if "n" in d) / n, 3) if n else None
                entry["check"] = {"reads": sm.get("reads"), "agreement": agree, "at": ps_changed(con, rid)}
        else:
            entry.update(status="No read", label="No read",
                         line=None if publish else VALIDATING,
                         read_at=None, fields={}, stake_inches=None)
        out["resorts"][rid] = entry
    return out
