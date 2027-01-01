"""Frozen YouTube cams: is the stream still on the resort's own cam page? (health cam:<id> held by stale)

11-30: Donner Ski Ranch's only cam (yt:ArDIIhAHwWE) served one night frame for days; the official webcams
page had moved to a new stream ID with the same view. Sierra-at-Tahoe and Solitude have frozen YouTube cams
too. This scan fetches each affected resort's cam page once (robots.txt read with the collector's own agent,
a 401/403 respected), lists the YouTube IDs it embeds, and reports which registered IDs are gone and which
page IDs are not registered. It never edits the registry: the operator retires/adds cams from the report.

12-19: Donner's stream got a new ID for the third time in three weeks, each one a dark resort until someone looked.
A cam marked `follow: true` in registry.yaml (a page with one stream, same view each time) now follows it by itself:
see follow(). Other cams stay with the report: a page with several streams can't say which replaced which, and new
IDs are often promo clips (Solitude 12-19). No model calls.

12-31: Boreal moved both streams to new IDs on 12-30 and the scan saw none: its cam pages are Gatsby sites whose HTML
carries no players; the IDs are in the page's /page-data/<path>/page-data.json. A Gatsby page without IDs in its HTML is
now read there too (same host, robots honoured). A cam may name its own `cam_page` (Boreal keeps each stream on its own
page), and a resort may list `yt_ignore` IDs (promo clips on a cam page) that are never taken as a new stream.

01-01: Bear Valley's cam page is a Wix site: its HTML has empty YouTube players and the scan said "no YouTube IDs" while
one of its two streams sat frozen. Wix keeps each player's video URL in the page's data files on
siteassets.parastorage.com, whose addresses the HTML lists; a Wix page without IDs in its HTML is now read there too
(at most WIX_FILES files, robots honoured)."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.robotparser
from datetime import datetime, timedelta, timezone

import requests

YT_ID = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|live/)|youtu\.be/|i\.ytimg\.com/vi/)"
                   r"([A-Za-z0-9_-]{11})")
WIX_DATA = re.compile(r"https://siteassets\.parastorage\.com/pages/pages/thunderbolt[^\"'\s<>]+")
WIX_FILES = 6
STALE_LAST = 6  # judged frames, all held by stale (about half a day of daylight passes)


def yt_id(cam) -> str | None:
    m = YT_ID.search(cam.url or cam.stream or "")
    return m.group(1) if m else None


def page_ids(html: str) -> list[str]:
    """YouTube IDs a page embeds, in page order, without duplicates."""
    return list(dict.fromkeys(YT_ID.findall(html or "")))


def stale_yt_cams(reg, con, now: datetime, hours: int = 48, last: int = STALE_LAST) -> list:
    """Usable YouTube cams whose last STALE_LAST daylight frames all failed the stale gate, within the window. Frames
    the dark gate held don't count: the stale gate records "pass" on them (until 12-19 they did count, so a short
    winter day's frozen frames never reached STALE_LAST and Donner went unlisted for 4 days)."""
    since = (now - timedelta(hours=hours)).isoformat()
    out = []
    for cam in reg.cams:
        if not cam.usable or not yt_id(cam):
            continue
        rows = con.execute("select gates from frames where cam=? and ts>=? order by ts desc", (cam.id, since))
        judged = []
        for (g,) in rows:
            checks = (json.loads(g).get("checks") or {}) if g else {}
            st, dark = checks.get("stale"), checks.get("dark")
            if isinstance(st, dict) and not (isinstance(dark, dict) and dark.get("status") == "fail"):
                judged.append(st.get("status") == "fail")
            if len(judged) == last:
                break
        if len(judged) == last and all(judged):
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


def page_data_url(page: str) -> str:
    """Gatsby's data file for a page: /explore/webcams/x/ -> /page-data/explore/webcams/x/page-data.json."""
    p = urllib.parse.urlparse(page)
    path = p.path.strip("/") or "index"
    return f"{p.scheme}://{p.netloc}/page-data/{path}/page-data.json"


def wix_data_urls(html: str) -> list[str]:
    """The page-data files a Wix page names (its players' video URLs live there), without duplicates. Only &amp; is
    undone: a full HTML unescape turns the URL's "&registry..." parameter into "\u00aeistry..." (01-01)."""
    return list(dict.fromkeys(u.replace("&amp;", "&") for u in WIX_DATA.findall(html or "")))[:WIX_FILES]


def fetch_ids(page: str, ua: str) -> tuple[list[str], str | None]:
    """YouTube IDs on a cam page (and in its Gatsby or Wix data files when the HTML has none). Returns (ids, error)."""
    ok, why = robots_ok(page, ua)
    if not ok:
        return [], f"robots: {why}"
    try:
        r = requests.get(page, headers={"User-Agent": ua}, timeout=20)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}"
        ids = page_ids(r.text)
        if not ids and "gatsby" in (r.text or "").lower():
            data = page_data_url(page)
            if robots_ok(data, ua)[0]:
                d = requests.get(data, headers={"User-Agent": ua}, timeout=20)
                if d.status_code == 200:
                    ids = page_ids(d.text)
        if not ids:
            for data in wix_data_urls(r.text):
                if robots_ok(data, ua)[0]:
                    d = requests.get(data, headers={"User-Agent": ua}, timeout=20)
                    if d.status_code == 200:
                        ids += [i for i in page_ids(d.text) if i not in ids]
        return ids, None
    except requests.RequestException as e:
        return [], type(e).__name__


def _ignored(reg, rid: str) -> set[str]:
    return set((getattr(reg, "resorts", None) or {}).get(rid, {}).get("yt_ignore") or [])


def compare(usable: dict[str, str], on_page: list[str], known: set[str] | None = None) -> dict:
    """usable: cam id -> YouTube id of the resort's usable cams; known: every YouTube id registered for the resort
    (retired or unusable included). Returns gone (usable cams whose stream left the page) and new page IDs. A page
    with no YouTube IDs in its HTML (players loaded by script) proves nothing, so nothing is called gone."""
    if not on_page:
        return {"gone": [], "new": [], "note": "page HTML lists no YouTube IDs"}
    have = set(usable.values()) | (known or set())
    return {"gone": sorted(c for c, y in usable.items() if y not in on_page),
            "new": [y for y in on_page if y not in have]}


def scan(reg, con, ua: str, only: list[str] | None = None, now: datetime | None = None,
         frozen: bool = True) -> list[dict]:
    """One row per resort with a frozen YouTube cam (unless frozen=False) and per resort in `only`."""
    now = now or datetime.now(timezone.utc)
    stale = stale_yt_cams(reg, con, now) if frozen else []
    resorts = sorted({c.resort_id for c in stale} | set(only or []))
    out = []
    for rid in resorts:
        cams = [c for c in reg.cams if c.resort_id == rid and yt_id(c)]
        pages = list(dict.fromkeys(c.cam_page for c in reg.cams if c.resort_id == rid and c.cam_page))
        row = {"resort": rid, "page": pages[0] if len(pages) == 1 else pages or None,
               "stale": [c.id for c in stale if c.resort_id == rid]}
        if not pages:
            row["error"] = "no cam_page"
        else:
            ids, errors = [], []
            for page in pages:
                got, err = fetch_ids(page, ua)
                ids += [i for i in got if i not in ids]
                if err:
                    errors.append(err)
            if errors and not ids:
                row["error"] = "; ".join(errors)
            else:
                row.update(compare({c.id: yt_id(c) for c in cams if c.usable}, ids,
                                   {yt_id(c) for c in cams} | _ignored(reg, rid)))
                if errors:
                    row["note"] = "; ".join(errors)
        out.append(row)
    return out


FOLLOW_LAST = 3  # frozen daylight frames before a follow cam's page is looked at
FOLLOW_EVERY_H = 12  # and at most this often
FOLLOW_SCHEMA = "create table if not exists yt_follow (cam text primary key, yt text, checked text, since text)"


def apply_follow(reg, con) -> None:
    """Point each `follow` cam at the stream its page showed last (the registry's own URL until a first move)."""
    con.execute(FOLLOW_SCHEMA)
    rows = dict(con.execute("select cam, yt from yt_follow where yt is not null").fetchall())
    for cam in reg.cams:
        if cam.follow and cam.id in rows:
            cam.url = f"https://i.ytimg.com/vi/{rows[cam.id]}/maxresdefault_live.jpg"


def follow(reg, con, ua: str, now: datetime | None = None) -> list[str]:
    """For each `follow` cam that is frozen, read its page (at most every FOLLOW_EVERY_H hours) and move it to the new
    stream when the old one is gone from the page and exactly one unregistered ID is there. The cam keeps its id, so
    its reference stays and the moved gate judges whether the new stream shows the same view. Returns log lines."""
    now = now or datetime.now(timezone.utc)
    con.execute(FOLLOW_SCHEMA)
    out = []
    for cam in stale_yt_cams(reg, con, now, last=FOLLOW_LAST):
        if not cam.follow:
            continue
        seen = con.execute("select checked from yt_follow where cam=?", (cam.id,)).fetchone()
        if seen and datetime.fromisoformat(seen[0]) > now - timedelta(hours=FOLLOW_EVERY_H):
            continue
        if cam.cam_page:  # the cam's own page only: other pages of the resort carry other streams (Boreal 12-31)
            ids, err = fetch_ids(cam.cam_page, ua)
            known = {yt_id(c) for c in reg.cams if c.resort_id == cam.resort_id} | _ignored(reg, cam.resort_id)
            row = {"error": err} if err else compare({cam.id: yt_id(cam)}, ids, known)
        else:
            row = {"error": "no cam_page"}
        con.execute("insert into yt_follow (cam, checked) values (?,?) on conflict(cam) do update set checked=excluded.checked",
                    (cam.id, now.isoformat()))
        new = row.get("new") or []
        if cam.id in (row.get("gone") or []) and len(new) == 1:
            old = yt_id(cam)
            con.execute("update yt_follow set yt=?, since=? where cam=?", (new[0], now.isoformat(), cam.id))
            out.append(f"{cam.id}: stream moved on the resort's page, {old} -> {new[0]}")
        else:
            why = row.get("error") or row.get("note") or f"gone from the page: {row.get('gone')}, new there: {new}"
            out.append(f"{cam.id}: frozen, not moved ({why})")
    con.commit()
    apply_follow(reg, con)
    return out
