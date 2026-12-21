"""Does each resort's forecast stand for its mountain? No model calls.

NWS forecasts are made for cells about 1.5 miles wide, each with one elevation. A map point a few hundred yards off can fall in a
valley cell: Sandia Peak's was 961 ft under the ski area's base and 8 F too warm (12-21). This compares the elevation of the
forecast cell in use (weather_ski.elev_ft) with the base and top elevation in the resort's Wikipedia article.

    python -m lab.map_points <snowcam.db> <pages dir> [--titles titles.json]

<pages dir> holds one saved article per resort (<resort id>.html); a missing one is fetched once from en.wikipedia.org/wiki/ (its
robots.txt allows articles; not /w/ or /api/). --titles maps resort id -> article title where the resort's name is not the title.
A flag is a lead, not a verdict: Wikipedia's own numbers can be wrong (Afton Alps' top is).
Fix: move the registry's lat/lon to a point on the slopes, then check the new cell's elevation.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

import requests
import yaml

UA = "snowcam/0.1 (research prototype; https://github.com/agarg21/snowcam)"
BELOW_FT, ABOVE_FT = 200, 50


def elevations(page: str) -> tuple[int | None, int | None]:
    """(base ft, top ft) from the article's infobox."""
    base = top = None
    for th, td in re.findall(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", page, re.S):
        label = html.unescape(re.sub("<[^>]+>", "", th)).lower()
        text = html.unescape(re.sub("<[^>]+>", " ", td)).replace(",", "").replace("\xa0", " ")
        feet = [int(float(x)) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:ft|feet)", text)]
        if not feet or "elev" not in label:
            continue
        if re.search("base|bottom|lowest", label):
            base = min(feet)
        elif re.search("top|summit|highest", label):
            top = max(feet)
    return base, top


def flag(cell: int, base: int | None, top: int | None) -> str | None:
    if base is not None and cell < base - BELOW_FT:
        return f"{base - cell} ft below the base"
    if top is not None and cell > top + ABOVE_FT:
        return f"{cell - top} ft above the top"
    return None


def main(argv: list[str]) -> None:
    db, pages = argv[0], Path(argv[1])
    titles = json.loads(Path(argv[3]).read_text()) if len(argv) > 3 else {}
    resorts = yaml.safe_load(open("registry.yaml"))["resorts"]
    cells = dict(sqlite3.connect(db).execute("select resort, elev_ft from weather_ski"))
    pages.mkdir(parents=True, exist_ok=True)
    unknown, checked = [], 0
    for rid, cell in cells.items():
        f = pages / f"{rid}.html"
        if not f.exists():
            r = requests.get("https://en.wikipedia.org/wiki/" + titles.get(rid, resorts[rid]["name"]).replace(" ", "_"),
                             headers={"User-Agent": UA}, timeout=30)
            f.write_text(r.text if r.ok else "")
            time.sleep(1.2)
        base, top = elevations(f.read_text())
        if cell is None or base is None or top is None:
            unknown.append(rid)
            continue
        checked += 1
        if why := flag(cell, base, top):
            print(f"{rid:24} cell {cell} ft, base {base}, top {top}: {why}")
    print(f"{checked} checked; no elevations for {len(unknown)}: {', '.join(unknown)}")


if __name__ == "__main__":
    main(sys.argv[1:])
