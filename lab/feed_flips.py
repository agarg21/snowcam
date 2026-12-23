"""Same-day flips of published fields, from the `feed` branch history (QUEUE S1, 12-20 17Z note (b)).

A "flip" is a published value that changes and changes back within one local day (A -> B -> A),
which is what a parent refreshing the page sees as the cam reads "turning over" by the hour.
A single change (off -> on in the morning) is not counted as a flip. No network, no model calls.

    python lab/feed_flips.py [--since 2026-12-20T17:00] [--field snowmaking] [--resort canaan-valley]
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

FIELDS = ("snowmaking", "base_busyness", "fresh_snow", "snow_cover", "falling_snow", "visibility")


def feed_history(since: str):
    log = subprocess.run(["git", "log", "origin/feed", f"--since={since}", "--format=%H"],
                         capture_output=True, text=True, check=True).stdout.split()
    for sha in reversed(log):
        raw = subprocess.run(["git", "show", f"{sha}:conditions.json"], capture_output=True, check=False).stdout
        try:
            yield json.loads(raw)
        except ValueError:
            continue


def series(feeds) -> dict:
    """(resort, field, local date) -> [(generated_at, value or None)], published resorts, one per feed."""
    out: dict = defaultdict(list)
    for feed in feeds:
        at = datetime.fromisoformat(feed["generated_at"])
        for rid, r in (feed.get("resorts") or {}).items():
            if not r.get("publish") or not r.get("tz"):
                continue
            day = at.astimezone(ZoneInfo(r["tz"])).date().isoformat()
            for f in FIELDS:
                v = (r.get("fields") or {}).get(f)
                out[(rid, f, day)].append((feed["generated_at"], v["value"] if v else None))
    return out


def flips(points) -> tuple[int, int]:
    """(changes, flips) over the non-blank values of a day; a flip is A -> B -> A."""
    vals = [v for _, v in points if v is not None]
    runs = [v for i, v in enumerate(vals) if i == 0 or v != vals[i - 1]]
    return max(len(runs) - 1, 0), sum(1 for i in range(2, len(runs)) if runs[i] == runs[i - 2])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-12-20T17:00")
    ap.add_argument("--field")
    ap.add_argument("--resort")
    a = ap.parse_args()
    s = series(feed_history(a.since))
    if a.resort:
        for (rid, f, day), pts in sorted(s.items()):
            if rid == a.resort and (not a.field or f == a.field):
                print(day, f, " ".join(f"{t[11:16]}:{v or '-'}" for t, v in pts))
        return
    per_field: dict = defaultdict(Counter)
    per_resort: dict = defaultdict(Counter)
    for (rid, f, day), pts in s.items():
        if a.field and f != a.field:
            continue
        ch, fl = flips(pts)
        c = per_field[f]
        c["resort_days"] += any(v for _, v in pts)
        c["changed"] += ch > 0
        c["flipped"] += fl > 0
        c["flips"] += fl
        if fl:
            per_resort[f][rid] += fl
    for f, c in per_field.items():
        top = ", ".join(f"{r} {n}" for r, n in per_resort[f].most_common(6))
        print(f"{f}: {c['resort_days']} resort-days with a value, changed {c['changed']}, flipped {c['flipped']} "
              f"({c['flips']} flips). Most: {top}")


if __name__ == "__main__":
    main()
