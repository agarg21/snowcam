"""How far ahead can the ski-day outlook be trusted? (QUEUE S12 (b))

Reads every conditions.json in the `feed` branch history and compares each resort's day-by-day
outlook (`forecast.days`, 9 am to 4 pm local) made 1, 2 and 3 days ahead with the last one made
before 9 am local on that day ("same morning"). This is forecast against a later forecast, not
against measured weather: it shows how much the outlook moves as the day nears, which is what a
parent planning a ski day from the page sees. No network, no model calls.

    python lab/forecast_skill.py [--since 2026-12-21T13:00] [--out out.json]
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def feed_history(since: str):
    log = subprocess.run(["git", "log", "origin/feed", f"--since={since}", "--format=%H"],
                         capture_output=True, text=True, check=True).stdout.split()
    for sha in reversed(log):
        raw = subprocess.run(["git", "show", f"{sha}:conditions.json"], capture_output=True, check=False).stdout
        try:
            yield json.loads(raw)
        except ValueError:
            continue


def rain_named(day: dict) -> bool:
    p = day.get("precip") or []
    p = [p] if isinstance(p, str) else p
    return any(k in ("rain", "freezing rain", "sleet") for k in p)


def rainy(day: dict) -> bool:
    """The pages' "likely rain day": rain named and a chance of 60% or more."""
    return rain_named(day) and (day.get("precip_chance_pct") or 0) >= 60


def collect(feeds) -> dict:
    """(resort, date) -> list of (fetched_at, day dict), one per distinct fetch."""
    out: dict = defaultdict(dict)
    for feed in feeds:
        for rid, r in (feed.get("resorts") or {}).items():
            f = r.get("forecast") or {}
            at = f.get("fetched_at")
            tz = r.get("tz")
            if not at or not tz or not f.get("days"):
                continue
            for day in f["days"]:
                out[(rid, day["date"], tz)][at] = day
    return out


def pick(fetches: dict, before: datetime):
    best = None
    for at, day in fetches.items():
        t = datetime.fromisoformat(at)
        if t <= before and (best is None or t > best[0]):
            best = (t, day)
    return best


def score(series: dict, leads=(1, 2, 3)) -> dict:
    res = {lead: defaultdict(list) for lead in leads}
    for (rid, date, tz), fetches in series.items():
        nine = datetime.fromisoformat(date).replace(hour=9, tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)
        ref = pick(fetches, nine)
        if not ref or nine - ref[0] > timedelta(hours=6):
            continue
        ref = ref[1]
        for lead in leads:
            old = pick(fetches, nine - timedelta(days=lead))
            if not old or (nine - timedelta(days=lead)) - old[0] > timedelta(hours=6):
                continue
            old = old[1]
            r = res[lead]
            r["resort_days"].append((rid, date))
            for k in ("temp_high_f", "wind_chill_low_f", "wind_max_mph"):
                if old.get(k) is not None and ref.get(k) is not None:
                    r[k].append(old[k] - ref[k])
            r["rain"].append((rainy(old), rainy(ref)))
            r["rain_named"].append((rain_named(old), rain_named(ref)))
            if "snow_in" in old and "snow_in" in ref:
                r["snow"].append((old["snow_in"], ref["snow_in"]))
    return res


def summarise(res: dict) -> dict:
    out = {}
    for lead, r in res.items():
        n = len(r["resort_days"])
        if not n:
            out[lead] = {"resort_days": 0}
            continue
        o = {"resort_days": n, "days": sorted({d for _, d in r["resort_days"]})}
        for k in ("temp_high_f", "wind_chill_low_f", "wind_max_mph"):
            v = r[k]
            if v:
                a = sorted(abs(x) for x in v)
                o[k] = {"n": len(v), "median_abs": st.median(a), "p90_abs": a[int(0.9 * (len(a) - 1))],
                        "within_3": round(sum(x <= 3 for x in a) / len(a), 3),
                        "within_5": round(sum(x <= 5 for x in a) / len(a), 3), "bias": round(st.mean(v), 2)}
        rain = r["rain"]
        tp = sum(a and b for a, b in rain)
        o["rain_day"] = {"said_rain": sum(a for a, _ in rain), "same_morning_rain": sum(b for _, b in rain),
                         "both": tp, "n": len(rain)}
        rn = r["rain_named"]
        o["rain_named"] = {"said": sum(a for a, _ in rn), "same_morning": sum(b for _, b in rn),
                           "both": sum(a and b for a, b in rn), "n": len(rn)}
        sn = r["snow"]
        if sn:
            o["snow_in"] = {"n": len(sn), "median_abs": st.median(abs(a - b) for a, b in sn),
                            "said_0_got_2plus": sum(a < 0.1 and b >= 2 for a, b in sn),
                            "said_2plus_got_0": sum(a >= 2 and b < 0.1 for a, b in sn)}
        out[lead] = o
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-12-21T13:00:00Z")
    ap.add_argument("--out")
    a = ap.parse_args()
    s = summarise(score(collect(feed_history(a.since))))
    print(json.dumps(s, indent=1, default=str))
    if a.out:
        with open(a.out, "w") as fh:
            json.dump(s, fh, indent=1, default=str)


if __name__ == "__main__":
    main()
