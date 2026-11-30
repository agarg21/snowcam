"""Frozen YouTube cams: is the stream still on the resort's own cam page? (health cam:<id> held by stale)

11-30: Donner Ski Ranch's only cam (yt:ArDIIhAHwWE) served one night frame for days; the official webcams
page had moved to a new stream ID with the same view. Sierra-at-Tahoe and Solitude have frozen YouTube cams
too. This scan fetches each affected resort's cam page once (robots.txt read with the collector's own agent,
a 401/403 respected), lists the YouTube IDs it embeds, and reports which registered IDs are gone and which
page IDs are not registered. It never edits the registry: the operator retires/adds cams from the report.
No model calls."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.robotparser
from datetime import datetime, timedelta, timezone

import requests

YT_ID = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|live/)|youtu\.be/|i\.ytimg\.com/vi/)"
                   r"([A-Za-z0-9_-]{11})")
STALE_LAST = 6  # judged frames, all held by stale (about half a day of daylight passes)


def yt_id(cam) -> str | None:
    m = YT_ID.search(cam.url or cam.stream or "")
    return m.group(1) if m else None


def page_ids(html: str) -> list[str]:
    """YouTube IDs a page embeds, in page order, without duplicates."""
    return list(dict.fromkeys(YT_ID.findall(html or "")))


def stale_yt_cams(reg, con, now: datetime, hours: int = 48) -> list:
    """Usable YouTube cams whose last STALE_LAST frames where the stale gate ran (night frames stop at the dark
    gate) all failed it, within the window."""
    since = (now - timedelta(hours=hours)).isoformat()
    out = []
    for cam in reg.cams:
        if not cam.usable or not yt_id(cam):
            continue
        rows = con.execute("select gates from frames where cam=? and ts>=? order by ts desc", (cam.id, since))
        judged = []
        for (g,) in rows:
            st = (json.loads(g).get("checks", {}).get("stale") if g else None)
            if isinstance(st, dict):
                judged.append(st.get("status") == "fail")
            if len(judged) == STALE_LAST:
                break
        if len(judged) == STALE_LAST and all(judged):
            out.append(cam)
    return out


def robots_ok(url: str, ua: str) -> tuple[bool, str]:
    p = urllib.parse.urlparse(url)
    try:
        r = requests.get(f"{p.scheme}://{p.netloc}/robots.txt", headers={"User-Agent": ua}, timeout=15)
    except requests.RequestException as e:
        return True, f"robots.txt unreadable ({type(e).__name__})"
    if r.status_code in (401, 403):
        return False, f"robots.txt refused ({r.status_code})"
    if r.status_code >= 400:
        return True, f"no robots.txt ({r.status_code})"
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(ua.split("/")[0], url), "robots.txt"


def compare(usable: dict[str, str], on_page: list[str], known: set[str] | None = None) -> dict:
    """usable: cam id -> YouTube id of the resort's usable cams; known: every YouTube id registered for the resort
    (retired or unusable included). Returns gone (usable cams whose stream left the page) and new page IDs. A page
    with no YouTube IDs in its HTML (players loaded by script) proves nothing, so nothing is called gone."""
    if not on_page:
        return {"gone": [], "new": [], "note": "page HTML lists no YouTube IDs"}
    have = set(usable.values()) | (known or set())
    return {"gone": sorted(c for c, y in usable.items() if y not in on_page),
            "new": [y for y in on_page if y not in have]}


def scan(reg, con, ua: str, only: list[str] | None = None, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    stale = stale_yt_cams(reg, con, now)
    resorts = sorted({c.resort_id for c in stale} | set(only or []))
    out = []
    for rid in resorts:
        cams = [c for c in reg.cams if c.resort_id == rid and yt_id(c)]
        page = next((c.cam_page for c in reg.cams if c.resort_id == rid and c.cam_page), None)
        row = {"resort": rid, "page": page, "stale": [c.id for c in stale if c.resort_id == rid]}
        if not page:
            row["error"] = "no cam_page"
        else:
            ok, why = robots_ok(page, ua)
            if not ok:
                row["error"] = f"robots: {why}"
            else:
                try:
                    r = requests.get(page, headers={"User-Agent": ua}, timeout=20)
                    if r.status_code != 200:
                        row["error"] = f"HTTP {r.status_code}"
                    else:
                        row.update(compare({c.id: yt_id(c) for c in cams if c.usable}, page_ids(r.text),
                                           {yt_id(c) for c in cams}))
                except requests.RequestException as e:
                    row["error"] = type(e).__name__
        out.append(row)
    return out
