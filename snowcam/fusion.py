"""Combine the latest cam readings per resort into a verdict and one line.

Rules, not the model, decide the verdict. Cams answer by role: summit/trail for snow
and visibility, base for busyness and lifts, stake for measured snow.
"""
from __future__ import annotations

from dataclasses import dataclass

MIN_CONF = 0.6  # below this a field is treated as unknown for publishing

SNOW_RANK = {"none": 0, "dusting": 1, "light": 2, "heavy": 3}
BUSY_RANK = {"empty": 0, "light": 1, "normal": 2, "busy": 3, "packed": 4}
# Public scales (also what the D49 check compares): cover in two grades, busyness in three.
# Patchy and bare were split by the two readers too often to publish apart (D49, 2026-11-16).
COVER = {"full": "good", "mostly": "good", "patchy": "thin", "bare": "thin",
         "good": "good", "thin": "thin"}  # student solo reads (S0c) store the public grade itself
BUSY3 = {"empty": "quiet", "light": "quiet", "normal": "normal", "busy": "busy", "packed": "busy"}
FUSED_FIELDS = ["fresh_snow", "stake_new_snow", "snow_cover", "visibility", "snowmaking",
                "lifts_moving", "base_busyness", "lift_line", "precip_now"]
SLOPE_ROLES = ("summit", "trail", "base")
# Guns running on one slope are guns running, so cams that see none elsewhere do not outvote a cam that plainly does. Blind
# eyeball 12-18, 182 frames 12-04..12-17 whose "on" lost the vote: at 0.90+ 90 right / 4 wrong, under it 37 / 14 (rest can't be
# told). Haiku at 0.90+ against Sonnet's checks: 69 of 69. So a sure "on" decides; a weaker one only blanks "off".
GUNS_SURE = 0.90
NEW_SNOW_HELD = 0.90  # weather.NEW_SNOW_SURE


@dataclass
class ResortState:
    verdict: str          # Go | OK | Busy | Thin cover | Lifts idle | No read
    line: str
    fused: dict


def _val(reading: dict, field: str):
    f = reading.get(field)
    if not isinstance(f, dict) or f.get("value") in (None, "unknown"):
        return None
    if f.get("conf", 0) < MIN_CONF:
        return None
    return f["value"]


def sweep_fields(fields: dict) -> dict:
    """A sweeping cam's (`pans: true`) read without a "quiet" base: it only says the cam faced away from the people. Wintergreen's
    lift cam on 12-20: "busy" at 2 pm (about 60 in line), "quiet" at 1 and 3 pm from the empty end of the run. Of its 9 "quiet" reads
    that weekend 6 had no lift in view. "Normal" and "busy" stand: what a slice of the base shows, the whole base has."""
    if BUSY3.get((fields.get("base_busyness") or {}).get("value")) != "quiet":
        return fields
    return {k: v for k, v in fields.items() if k != "base_busyness"}


def fuse(resort_name: str, readings: list[tuple[str, dict]], no_read_reasons: list[str], fogged: int = 0) -> ResortState:
    """readings: list of (role, fields) for usable recent frames. fogged: summit/trail cams whose frame was held back
    for fog and the student agreed (student.fogged)."""
    if not readings:
        why = no_read_reasons[0] if no_read_reasons else "no usable cam frames"
        return ResortState("No read", f"{resort_name}: no clear view right now ({why}).", {"reasons": no_read_reasons})

    by_role: dict[str, list[dict]] = {}
    for role, fields in readings:
        by_role.setdefault(role, []).append(fields)

    conf: dict[str, float] = {}

    def best(field: str, roles: list[str], rank: dict | None = None, scale: dict | None = None):
        # scale: vote on the public grade, so a fine read ("patchy") and a graded one ("thin") agree
        val = (lambda f: scale.get(_val(f, field), _val(f, field))) if scale else (lambda f: _val(f, field))
        vals = [v for r in roles for f in by_role.get(r, []) if (v := val(f)) is not None]
        if not vals:
            return None
        if rank:
            v = max(vals, key=lambda v: rank.get(v, -1))
        else:
            # Majority vote. A tied vote used to fall to set order, which Python randomises per
            # process, so a resort split one cam each way flipped hour to hour (Vail cover good/thin,
            # DR3 12-03). Ties go to the higher summed confidence; an even split says nothing.
            weight = {}
            for r in roles:
                for f in by_role.get(r, []):
                    if (x := val(f)) is not None:
                        weight[x] = weight.get(x, 0.0) + f[field]["conf"]
            key = lambda x: (vals.count(x), round(weight[x], 6))
            ranked = sorted(set(vals), key=key, reverse=True)
            if len(ranked) > 1 and key(ranked[0]) == key(ranked[1]):
                return None
            v = ranked[0]
        conf[field] = max(f[field]["conf"] for r in roles for f in by_role.get(r, []) if val(f) == v)
        return v

    fused = {
        "fresh_snow": best("fresh_snow", ["summit", "trail", "base"], SNOW_RANK),
        "stake_new_snow": best("stake_new_snow", ["stake"], SNOW_RANK),
        "snow_cover": best("snow_cover", ["trail", "summit", "base"], scale=COVER),
        "visibility": best("visibility", ["summit", "trail"]),
        "snowmaking": best("snowmaking", ["summit", "trail", "base"]),
        "lifts_moving": best("lifts_moving", ["base", "trail", "summit"]),
        "base_busyness": best("base_busyness", ["base"], BUSY_RANK),
        "lift_line": best("lift_line", ["base"]),
        "precip_now": best("precip_now", ["summit", "trail", "base", "stake"]),
    }
    # "Clear" is for the whole mountain: one upper cam in fog, read or held back, and the page says nothing (12-17).
    if fused["visibility"] == "clear" and (fogged or any(_val(f, "visibility") in ("fog", "whiteout")
                                                         for r in ("summit", "trail") for f in by_role.get(r, []))):
        fused["visibility"] = None
        conf.pop("visibility", None)
    # An unsure "snowing" in a wet hour (weather.snow_lean): not enough to say snowing, too much to say "not snowing".
    if fused["precip_now"] == "none" and any((f.get("precip_now") or {}).get("lean") for fs in by_role.values() for f in fs
                                             if isinstance(f.get("precip_now"), dict)):
        fused["precip_now"] = None
        conf.pop("precip_now", None)
    # "New snow" under NEW_SNOW_HELD held because none was forecast: right 10 of 26 times, so too much for another cam's "no new snow" to be
    # the page's line (12-18: of 18 such passes labelled blind, new snow lay there in 6). A surer read held for three dry days was right 1 of 21 times: ignored.
    if fused["fresh_snow"] == "none" and any(x.get("value") != "none" and 0 < (x.get("held") or 0) < NEW_SNOW_HELD
                                             for r in SLOPE_ROLES for f in by_role.get(r, []) if isinstance(x := f.get("fresh_snow"), dict)):
        fused["fresh_snow"] = None
        conf.pop("fresh_snow", None)
    # An unsure "thin" (student.COVER_LEAN) is right more often than not (21 of 30, 12-20): where it would have won the vote, "good" is not the line.
    if fused["snow_cover"] == "good":
        reads = [f["snow_cover"] for r in SLOPE_ROLES for f in by_role.get(r, []) if isinstance(f.get("snow_cover"), dict)]
        leans = [x["lean"] for x in reads if x.get("lean")]
        votes = {g: [x["conf"] for x in reads if COVER.get(x.get("value")) == g and x.get("conf", 0) >= MIN_CONF] for g in ("good", "thin")}
        votes["thin"] += leans
        tally = lambda g: (len(votes[g]), round(sum(votes[g]), 6))
        if leans and tally("thin") >= tally("good"):
            fused["snow_cover"] = None
            conf.pop("snow_cover", None)
    # An unsure "busy" (student.BUSY_LEAN): not enough to say busy, too much for another cam's "quiet" to be the page's line (12-17).
    if BUSY3.get(fused["base_busyness"]) == "quiet" and any((f.get("base_busyness") or {}).get("lean") for f in by_role.get("base", [])
                                                           if isinstance(f.get("base_busyness"), dict)):
        fused["base_busyness"] = None
        conf.pop("base_busyness", None)
    if fused["snowmaking"] != "on":
        on = [f["snowmaking"]["conf"] for r in SLOPE_ROLES for f in by_role.get(r, []) if _val(f, "snowmaking") == "on"]
        if on:
            fused["snowmaking"] = "on" if max(on) >= GUNS_SURE else None
            conf.pop("snowmaking", None)
            if fused["snowmaking"]:
                conf["snowmaking"] = max(on)
    stake = [f.get("stake_inches", {}).get("value") for f in by_role.get("stake", [])
             if isinstance(f.get("stake_inches"), dict) and f["stake_inches"].get("conf", 0) >= MIN_CONF]
    fused["stake_inches"] = next((s for s in stake if s is not None), None)
    if fused["stake_inches"] is not None:
        conf["stake_inches"] = max(f["stake_inches"]["conf"] for f in by_role.get("stake", [])
                                   if isinstance(f.get("stake_inches"), dict)
                                   and f["stake_inches"].get("value") == fused["stake_inches"])

    verdict, line = judge(resort_name, fused, any(by_role.get(r) for r in SLOPE_ROLES))
    fused["conf"] = conf
    return ResortState(verdict, line, fused)


def judge(resort_name: str, fused: dict, slope_cams: bool) -> tuple[str, str]:
    """Verdict and one line from fused fields. The feed re-runs this on only the fields that
    passed the D49 check, so a published line never leans on an unchecked field."""
    g = lambda k: fused.get(k)
    snow = max(SNOW_RANK.get(g("fresh_snow") or "", -1), SNOW_RANK.get(g("stake_new_snow") or "", -1))
    busy = BUSY_RANK.get(g("base_busyness") or "", -1)
    cover = COVER.get(g("snow_cover") or "")

    parts = []
    if snow >= 2:
        parts.append("fresh snow")
    elif snow == 1:
        parts.append("a dusting of new snow")
    elif snow == 0:
        parts.append("no new snow")
    if g("stake_inches"):
        parts.append(f"stake reads about {g('stake_inches'):g} in.")
    if g("snowmaking") == "on":
        parts.append("snowmaking on")
    if cover:
        parts.insert(0, f"{cover} cover")
    if g("visibility") in ("fog", "whiteout"):
        parts.append(f"{g('visibility')} up top")
    if g("base_busyness"):
        parts.append(f"base {BUSY3[g('base_busyness')]}")
    if g("lift_line") in ("moderate", "long"):
        parts.append(f"{g('lift_line')} lift line")
    if g("precip_now") in ("snow", "rain_or_mix"):
        parts.append("snowing now" if g("precip_now") == "snow" else "rain or mix now")
    elif g("precip_now") == "none":
        parts.append("not snowing")

    # Pages may only say what the cams show (Family Tripwise D47), never an official open/closed
    # status, so thin cover and idle lifts are reported as exactly that. A snow stake piles up
    # snow the slopes may not hold, so "Go" needs new snow seen on a slope cam and real cover.
    slope_snow = SNOW_RANK.get(g("fresh_snow") or "", -1)
    thin = cover == "thin"
    if thin and g("lifts_moving") != "yes":
        verdict = "Thin cover"
    elif g("lifts_moving") == "no" and snow < 1:
        verdict = "Lifts idle"
    elif busy >= 3 or g("lift_line") == "long":
        verdict = "Busy"
    elif slope_snow >= 2 and not thin and g("visibility") not in ("fog", "whiteout") and busy <= 2:
        verdict = "Go"
    elif any(g(k) is not None for k in FUSED_FIELDS + ["stake_inches"]):
        verdict = "OK"
    else:
        verdict = "No read"

    # A snow stake alone says nothing about the slopes, lifts or crowds: report its snow, no verdict.
    if not slope_cams:
        verdict = "No read"
        parts.append("snow stake only, slopes not in view")

    line = f"{resort_name}: " + (", ".join(parts) if parts else "nothing notable visible") + "."
    return verdict, line[0].upper() + line[1:]
