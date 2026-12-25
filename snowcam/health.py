"""Daily health check: no model calls, only the database and the run list.

Each finding has a stable key (so a daily issue can say "new" or "still open since"), a short
line, and the standard fix from docs/operations.md. The check is deliberately dumb: it finds the
recurring failure shapes we have already seen (a resort stuck before publishing, a cam that never
gets read, a run that failed or never started, spend creeping up) and points at the playbook.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .cli import EST_COST
from . import apistate, verify
from .verify import SAMPLE_TARGET

STUCK_DAYS = 3          # a resort still unpublished this long after its first read
STALL_HOURS = 48        # no new accuracy checks for an unpublished resort in this long
NO_READ_HOURS = 24      # a resort with no usable read in this long
CAM_MIN_FRAMES = 8      # frames a cam must have in the window before "never read" counts
CAM_WINDOW_HOURS = 48
RUNS_EXPECTED = 13      # collect.yml schedules about 13 passes a day
RUNS_MIN = 9            # fewer than this in 24 h means GitHub dropped or delayed many runs
SPEND_RATIO = 1.5       # a day above 1.5x the median of the 7 days before it
RECURRING_BUDGET = 3.00  # owner 11-29: recurring spend at most $100/month (7-day average $/day)
DAY_CAP = 10.0          # owner 11-29: any day above this, stop adding spend and tell the owner
ONBOARD_DAYS = 14       # checks of resorts added in the last 14 days count as one-time onboarding
FEED_PUSH_STEP = "Publish the text feed"  # the step name in collect.yml
FEED_STALE_H = 4.5      # the longest gap between passes is 4 h (03Z to 07Z); the pages hide a read after 6 h
BACKUP_STALE_H = 24     # the copy in snowcam-feed, which pages ask only when this repo's copy fails or is old
DUP_MIN_PASSES = 8      # two cams of a resort with near-identical lit frames in this many passes ...
DUP_SHARE = 0.9         # ... and in this share of their shared passes are one stream read twice
DUP_HASH = 2            # perceptual-hash distance counted as "the same frame"


@dataclass
class Finding:
    key: str
    kind: str
    line: str
    fix: str


FIX = {
    "stuck": "Playbook 1: look at the per-field agreement in the line; if one field drags it down, "
             "block that field for the weak cam (registry `block:`) rather than lowering the bar.",
    "stalled": "Playbook 2: the resort gets no new checks. Usually every cam is gated out or not read; "
               "see the cam findings for the same resort, then the latest report.html.",
    "recheck": "Playbook 2b: re-checks run at 2 a pass and only checks since it was taken off count. "
               "If it is still under the bar after 100, find the cam and field that fail most and fix or block them.",
    "unpublished": "Playbook 3: taken off the pages (early-release snow fields below 85%, or spot checks slipped). Read the reason; fix the cam or field, never the threshold.",
    "no_read": "Playbook 4: no usable read in 24 h. Check the cam URLs still serve images (feed moved, "
               "player changed) and whether it is night or fog everywhere.",
    "cam": "Playbook 5: this cam is fetched but never read. If the gate reason is the same every time, "
           "fix the gate input (crop, reference frame) or mark the cam unusable; don't keep paying to fetch it. "
           "A YouTube cam held by stale: run `python -m snowcam.cli yt-scan` (is the stream still on the resort's page?).",
    "dup": "Playbook 5b: two cams of this resort return the same frames (one stream registered twice, e.g. an "
           "ipcamlive stream path and its alias). Mark the less stable URL `usable: false`; it is read and paid twice.",
    "runs_failed": "Playbook 6: open the failed run's log; a failure in two runs in a row is a code fix, not a re-run.",
    "feed_stale": "Playbook 8b: the resort pages lose their cam reads 6 h after the last feed. Open the latest collect run: did it "
                  "run, and did \"Publish the feed copy in this repo\" pass?",
    "forecast": "Playbook 9: read the `weather:` line of the latest collect run. A closed robots.txt or a refusal is final: find "
                "another official NWS source, never go around it.",
    "feed_backup": "Playbook 8: FEED_TOKEN expired or was refused; only the owner can renew it. The pages read this repo's "
                   "feed branch first, so nothing is missing on them. Don't re-run.",
    "api_off": "Nothing to fix: ends by itself when the API has credits again (AGENTS.md API-off mode).",
    "runs_missing": "Playbook 6: GitHub delayed or dropped scheduled runs. Nothing to fix unless it repeats 3 days.",
    "spend": "Playbook 7: more model calls than usual. Check for a new resort, a skip rule that stopped "
             "firing (savings line), or verification picking too many reads.",
    "spend_cap": "Owner rule: a day above $10 means stop adding spend and tell the owner.",
    "spend_budget": "Owner rule: recurring average above $3.00/day makes cutting cost the top item and no "
                    "resorts are added (ops/QUEUE.md S0).",
}


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _parse(ts: str) -> datetime:
    d = datetime.fromisoformat(ts)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _frozen_since(con, ids: list[str], now: datetime) -> str | None:
    """When every cam of a resort repeated one image through the last NO_READ_HOURS (resort-side freeze):
    every frame that wasn't night failed the stale check, with 3+ such frames per cam. Returns the
    earliest time the cams' current images were first seen, else None."""
    since = _iso(now - timedelta(hours=NO_READ_HOURS))
    starts = []
    for cam in ids:
        rows = con.execute("select ts, phash, gates from frames where cam=? and ts>=? order by ts", (cam, since)).fetchall()
        day = []
        for r in rows:
            try:
                checks = (json.loads(r["gates"] or "{}").get("checks") or {})
            except ValueError:
                return None
            if "below horizon" in ((checks.get("dark") or {}).get("note") or ""):
                continue
            if (checks.get("fetch") or {}).get("status") == "fail":
                continue  # no image came back (timeout, HTML page): says nothing about a freeze (Plattekill 12-24)
            day.append((r, (checks.get("stale") or {}).get("status")))
        if len(day) < 3 or any(s != "fail" for _, s in day):
            return None
        ph, first = day[-1][0]["phash"], day[-1][0]["ts"]
        for ts, p in con.execute("select ts, phash from frames where cam=? and ts>=? and ts<=? and phash is not null"
                                 " order by ts desc",
                                 (cam, _iso(now - timedelta(days=3)), first)):
            if p != ph:
                break
            first = ts  # walk back through the unbroken run of this image
        starts.append(first)
    return min(starts) if starts else None


def _api_off(con, now: datetime) -> bool:
    """API-off mode per the pipeline's own record (not this process's env: health may run without the key).
    The record is deleted when a call works again, so a just-lapsed one means the next pass hasn't tried yet."""
    con.execute(apistate.SCHEMA)
    row = con.execute("select value from api_state where key='off_until'").fetchone()
    return bool(row and _parse(row[0]) + timedelta(hours=apistate.PROBE_EVERY_H) > now)


def resort_findings(reg, con, now: datetime) -> list[Finding]:
    out: list[Finding] = []
    stalled: list[str] = []
    api_off = _api_off(con, now)
    for rid, r in reg.resorts.items():
        name = r.get("name", rid)
        ids = [c.id for c in reg.by_resort(rid)]
        if not ids:
            continue
        first, last = con.execute(f"select min(ts), max(ts) from readings where cam in ({','.join('?' * len(ids))})",
                                  ids).fetchone()
        ps = con.execute("select publish, summary, changed from publish_state where resort=?", (rid,)).fetchone()
        published = bool(r.get("publish")) or bool(ps and ps["publish"])
        summary = json.loads(ps["summary"]) if ps and ps["summary"] else {}

        if last is None or now - _parse(last) > timedelta(hours=NO_READ_HOURS):
            when = f"last read {last[:16]}Z" if last else "never read"
            note = ""
            if api_off and all(c.role == "stake" for c in reg.by_resort(rid)):
                note = " Expected: stake-only resort, and stake reads pause while the API is off."
            elif api_off and last is None:
                note = " Expected: new resort, its cam profiles wait for the API (off)."
            else:
                frozen = _frozen_since(con, ids, now)
                if frozen:
                    note = (f" Expected: every cam has served the same image since {frozen[:16]}Z"
                            " (frozen on the resort's side); it reads again once the images update.")
            out.append(Finding(f"no_read:{rid}", "no_read", f"{name}: no usable read in {NO_READ_HOURS} h ({when}).{note}",
                               FIX["no_read"]))
        if published or first is None:
            continue
        age = now - _parse(first)
        recent = con.execute("select count(*) from verifications where resort=? and ts>=?",
                             (rid, _iso(now - timedelta(hours=STALL_HOURS)))).fetchone()[0]
        if "unpublished" in summary:
            out.append(Finding(f"unpublished:{rid}", "unpublished",
                               f"{name}: taken off the pages {str(ps['changed'])[:10]}: {summary['unpublished']}.",
                               FIX["unpublished"]))
        elif age > timedelta(days=STUCK_DAYS):
            # A resort never published has no publish_state summary: score it live (same evaluate() the
            # publish step uses), so the line says what holds it back instead of "None checks".
            ev = summary if summary.get("detail") else verify.evaluate(con, rid)
            reads, agr = ev.get("reads"), ev.get("agreement")
            detail = ev.get("detail") or {}
            weak = sorted(((k, v.get("agreement")) for k, v in detail.items()
                           if isinstance(v, dict) and v.get("agreement") is not None), key=lambda kv: kv[1])[:2]
            weak_s = ", ".join(f"{k} {a:.0%}" for k, a in weak)
            snow = []  # what the snow fields still lack: count (FIELD_MIN) or agreement (90%)
            for f in sorted(verify.SNOW_FIELDS):
                d = detail.get(f) or {}
                n, a = d.get("n", 0), d.get("agreement", d.get("within_1in"))
                if f in (ev.get("fields_ok") or []):
                    snow = None
                    break
                snow.append(f"{f} {n}/{verify.FIELD_MIN}" + (f" at {a:.0%}" if a is not None else ""))
            snow_s = f"; no snow field passes yet ({', '.join(snow)})" if snow else ""
            out.append(Finding(f"stuck:{rid}", "stuck",
                               f"{name}: not published {age.days} days after its first read "
                               f"({reads or 0} checks, agreement {agr if agr is not None else 'n/a'}"
                               f"{'; weakest ' + weak_s if weak_s else ''}{snow_s}).",
                               FIX["stuck"]))
        since = verify.window_start(con, rid)
        if since:
            n = verify.checks_in_window(con, rid)
            ev = verify.evaluate(con, rid)
            out.append(Finding(f"recheck:{rid}", "recheck",
                               f"{name}: re-checking since taken off {since[:10]}: {n}/{SAMPLE_TARGET} fresh checks, "
                               f"agreement {ev['agreement']}, snow fields passing: {', '.join(ev['fields_ok']) or 'none'}.",
                               FIX["recheck"]))
        elif recent == 0 and age > timedelta(hours=STALL_HOURS) and api_off:
            stalled.append(name)
        elif recent == 0 and age > timedelta(hours=STALL_HOURS):
            out.append(Finding(f"stalled:{rid}", "stalled",
                               f"{name}: no new accuracy checks in {STALL_HOURS} h, so it can't publish.",
                               FIX["stalled"]))
    if stalled:
        out.append(Finding("stalled:api-off", "stalled",
                           f"{len(stalled)} unpublished resorts get no accuracy checks. Expected: checks pause while the "
                           f"API is off ({', '.join(stalled)}).", FIX["api_off"]))
    return out


def _is_stake(con, cam) -> bool:
    """A stake by its role, or by its last read: a cleared profile (describe.apply) leaves a stake cam with the view role it
    was registered with until the API writes a new one (12-21: five stakes were listed as broken trail cams)."""
    if cam.role == "stake" or cam.describe:
        return cam.role == "stake"
    last = con.execute("select fields from readings where cam=? order by ts desc limit 1", (cam.id,)).fetchone()
    return bool(last and last[0] and "stake_new_snow" in json.loads(last[0]))


def cam_findings(reg, con, now: datetime) -> list[Finding]:
    out: list[Finding] = []
    paused: list[str] = []
    api_off = _api_off(con, now)
    since = _iso(now - timedelta(hours=CAM_WINDOW_HOURS))
    for cam in reg.cams:
        if not cam.usable:
            continue
        frames = con.execute("select gate_status, gates, error from frames where cam=? and ts>=?", (cam.id, since)).fetchall()
        if len(frames) < CAM_MIN_FRAMES:
            continue
        reads = con.execute("select count(*) from readings where cam=? and ts>=?", (cam.id, since)).fetchone()[0]
        if reads:
            continue
        reasons: Counter = Counter()
        for f in frames:
            checks = json.loads(f["gates"] or "{}").get("checks", {}) if f["gates"] else {}
            failed = [k for k, c in checks.items() if isinstance(c, dict) and c.get("status") == "fail"]
            reasons.update(failed or [f["gate_status"] or "no gate"])
        # A stake cam with frames that pass the gates is only waiting for its reader. One with none is still
        # listed: its gates would hold it when the API is back too.
        if api_off and _is_stake(con, cam) and any(f["gate_status"] in ("pass", "degraded") for f in frames):
            paused.append(cam.id)
            continue
        top = ", ".join(f"{k} {n}" for k, n in reasons.most_common(2))
        if frames and all(f["error"] for f in frames):  # nothing arrives at all: the address is dead, not the view
            good = con.execute("select max(ts) from frames where cam=? and error is null", (cam.id,)).fetchone()[0]
            top = f"{frames[-1]['error']} every time; last image {good[:16] + 'Z' if good else 'never'}. Look for a new " \
                  "address on the resort's cam page"
        out.append(Finding(f"cam:{cam.id}", "cam",
                           f"{cam.resort_name} / {cam.name}: {len(frames)} frames in {CAM_WINDOW_HOURS} h, none read "
                           f"(held by: {top}).", FIX["cam"]))
    if paused:
        out.append(Finding("cam:stakes-api-off", "cam",
                           f"{len(paused)} snow stake cams send readable frames but are not read. Expected: stake reads pause "
                           f"while the API is off ({', '.join(paused)}).", FIX["api_off"]))
    return out


def dup_findings(reg, con, now: datetime) -> list[Finding]:
    """Cams of one resort that serve the same stream (11-30: Canaan Valley x2 and Terry Peak were each read
    twice). Same pass = same 10-minute bucket; only lit frames (gate pass/degraded) count, so night black
    frames from different cams never look alike."""
    import imagehash
    since = _iso(now - timedelta(hours=CAM_WINDOW_HOURS))
    usable = {c.id: c for c in reg.cams if c.usable}
    passes: dict[tuple, dict] = {}
    for r in con.execute("select cam, ts, phash from frames where ts>=? and phash is not null and phash!='' "
                         "and gate_status in ('pass', 'degraded')", (since,)):
        cam = usable.get(r["cam"])
        if cam:
            passes.setdefault((cam.resort_id, r["ts"][:15]), {})[cam.id] = r["phash"]
    same: dict[tuple, list] = {}
    for cams in passes.values():
        ids = sorted(cams)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                d = imagehash.hex_to_hash(cams[a]) - imagehash.hex_to_hash(cams[b])
                same.setdefault((a, b), []).append(d <= DUP_HASH)
    out = []
    for (a, b), xs in sorted(same.items()):
        if sum(xs) >= DUP_MIN_PASSES and sum(xs) / len(xs) >= DUP_SHARE:
            out.append(Finding(f"dup:{b}", "dup", f"{usable[a].resort_name}: {usable[b].name} ({b}) shows the same "
                               f"frames as {usable[a].name} ({a}) in {sum(xs)} of {len(xs)} passes.", FIX["dup"]))
    return out


def run_findings(runs: list[dict] | None, now: datetime) -> list[Finding]:
    """runs: `gh run list --json conclusion,createdAt,databaseId,event,url` for collect.yml, plus `failed_steps`
    (names of the steps that failed) on the failed ones."""
    if runs is None:
        return []
    # Passes come from the cron and from a timed dispatch (GitHub's cron is often late), so count both.
    day = [r for r in runs if now - _parse(r["createdAt"].replace("Z", "+00:00")) <= timedelta(hours=24)]
    out: list[Finding] = []
    failed = [r for r in day if r.get("conclusion") in ("failure", "timed_out", "startup_failure")]
    if failed:
        links = " ".join(r.get("url", str(r.get("databaseId"))) for r in failed[:3])
        steps = ", ".join(dict.fromkeys(s for r in failed for s in r.get("failed_steps") or []))
        out.append(Finding("runs_failed", "runs_failed", f"{len(failed)} of {len(day)} runs failed in 24 h: {links}"
                           + (f" (failed at: {steps})" if steps else ""),
                           FIX["runs_failed"]))
    if len(day) < RUNS_MIN:
        out.append(Finding("runs_missing", "runs_missing",
                           f"Only {len(day)} runs started in 24 h (about {RUNS_EXPECTED} expected).",
                           FIX["runs_missing"]))
    return out


def feed_findings(feeds: dict | None, now: datetime) -> list[Finding]:
    """feeds: `generated_at` of the two published copies, {"main": this repo's feed branch, "backup": snowcam-feed}; None
    where a copy could not be read. What was published counts, not whether a step was green."""
    if feeds is None:
        return []
    out = []
    for name, kind, where, most in (("main", "feed_stale", "The feed the resort pages read (this repo's feed branch)", FEED_STALE_H),
                                    ("backup", "feed_backup", "The backup copy of the feed (snowcam-feed)", BACKUP_STALE_H)):
        at = feeds.get(name)
        if not at:
            out.append(Finding(kind, kind, f"{where} could not be read.", FIX[kind]))
        elif (age := (now - _parse(at)).total_seconds() / 3600) > most:
            out.append(Finding(kind, kind, f"{where} was last written {at[:16]}Z, {age:.0f} h ago.", FIX[kind]))
    return out


FORECAST_STALE_H = 9  # refetched every 3 h; the feed drops a forecast after 12 (weather.FEED_MAX_AGE_H)


def forecast_findings(reg, con, now: datetime) -> list[Finding]:
    """Resorts whose weather forecast stopped coming (12-21: the holds, storm picks and the pages' forecast tile rest on it)."""
    try:
        rows = [r for r in con.execute("select resort, fetched, note from weather_fetch") if r[0] in reg.resorts]
    except sqlite3.OperationalError:
        return []
    old = [(r, n) for r, f, n in rows if f < _iso(now - timedelta(hours=FORECAST_STALE_H))]
    if not old:
        return []
    why = next((f" Last error: {n}" for _, n in old if n), "")
    return [Finding("forecast", "forecast", f"No new weather forecast in {FORECAST_STALE_H} h for {len(old)} of {len(rows)} resorts "
                    f"({', '.join(r for r, _ in old[:5])}{'...' if len(old) > 5 else ''}).{why}", FIX["forecast"])]


def estimated_spend(con) -> dict[str, float]:
    """Estimated $ per UTC day from read and check counts (only for days before the calls table)."""
    spend: Counter = Counter()
    for table in ("readings", "verifications"):
        for d, model, n in con.execute(f"select substr(ts,1,10), model, count(*) from {table} group by 1, 2"):
            spend[d] += n * EST_COST.get(model, 0.0006)
    return dict(sorted(spend.items()))


def daily_spend(con) -> dict[str, float]:
    """Real $ per UTC day from recorded token usage (calls table); estimates only for older days."""
    real = {d: v or 0.0 for d, v in con.execute("select substr(ts,1,10), sum(cost) from calls group by 1")}
    first = min(real) if real else None
    est = {d: v for d, v in estimated_spend(con).items() if first is None or d < first}
    return dict(sorted({**est, **real}.items()))


def onboarding_spend(con, onboard_days: int = ONBOARD_DAYS) -> dict[str, float]:
    """One-time onboarding $ per UTC day (owner 11-29): profile calls, plus the first SAMPLE_TARGET
    initial checks of resorts whose first check is under `onboard_days` old at the time. Check calls
    are priced at that day's average Sonnet check cost from the calls table."""
    out: Counter = Counter()
    for d, v in con.execute("select substr(ts,1,10), sum(cost) from calls where kind='profile' group by 1"):
        out[d] += v or 0.0
    per_check = {d: v / n for d, v, n in con.execute(
        "select substr(ts,1,10), sum(cost), count(*) from calls where kind like 'check%' "
        "and model like '%sonnet%' group by 1") if n}
    first: dict[str, datetime] = {}
    seen: Counter = Counter()
    for resort, ts, created in con.execute(
            "select resort, ts, coalesce(created, ts) from verifications where phase='initial' order by ts, id"):
        t = datetime.fromisoformat(ts)
        first.setdefault(resort, t)
        seen[resort] += 1
        if seen[resort] <= SAMPLE_TARGET and (t - first[resort]).days < onboard_days:
            d = created[:10]
            out[d] += per_check.get(d, 0.0)
    return dict(out)


def lab_spend(con) -> dict[str, float]:
    """Lab-run $ per UTC day (kind 'lab', imported from the labcost branch; 12-03)."""
    return {d: v or 0.0 for d, v in con.execute("select substr(ts,1,10), sum(cost) from calls where kind='lab' group by 1")}


def spend_findings(con, now: datetime) -> tuple[list[Finding], str]:
    spend = daily_spend(con)
    onboard = onboarding_spend(con)
    lab = lab_spend(con)
    recurring = {d: max(0.0, v - onboard.get(d, 0.0) - lab.get(d, 0.0)) for d, v in spend.items()}
    yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    week = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, 8)]
    y, yo, yl = spend.get(yday, 0.0), onboard.get(yday, 0.0), lab.get(yday, 0.0)
    avg = sum(recurring.get(d, 0.0) for d in week) / 7
    line = (f"Model spend {yday}: ${y:.2f} (recurring ${recurring.get(yday, 0.0):.2f}, one-time onboarding ${yo:.2f}, "
            f"lab ${yl:.2f}); "
            f"7-day recurring average ${avg:.2f}/day (budget ${RECURRING_BUDGET:.2f})")
    found = []
    if y > DAY_CAP:
        found.append(Finding("spend_cap", "spend", f"Spend {yday} was ${y:.2f}, above the ${DAY_CAP:.0f} day cap.",
                             FIX["spend_cap"]))
    if avg > RECURRING_BUDGET:
        found.append(Finding("spend_budget", "spend", f"7-day recurring average ${avg:.2f}/day is above "
                             f"${RECURRING_BUDGET:.2f}.", FIX["spend_budget"]))
    prior = [v for d, v in recurring.items() if d < yday][-7:]
    if prior:
        med = statistics.median(prior)
        if med and recurring.get(yday, 0.0) > SPEND_RATIO * med:
            found.append(Finding("spend", "spend", f"Recurring spend {yday} ${recurring[yday]:.2f} is "
                                 f"{recurring[yday] / med:.1f}x the 7-day median ${med:.2f}.", FIX["spend"]))
    return found, line


def check(reg, con, runs: list[dict] | None, now: datetime | None = None, feeds: dict | None = None) -> tuple[list[Finding], str]:
    now = now or datetime.now(timezone.utc)
    findings = resort_findings(reg, con, now) + cam_findings(reg, con, now) + dup_findings(reg, con, now) + run_findings(runs, now) \
        + feed_findings(feeds, now) + forecast_findings(reg, con, now)
    sp, spend_line = spend_findings(con, now)
    return findings + sp, spend_line


def render(findings: list[Finding], spend_line: str, now: datetime, previous: set[str] | None = None) -> str:
    previous = previous or set()
    lines = [f"Health check {now.strftime('%Y-%m-%d %H:%MZ')}: {len(findings)} finding(s). No model calls were made.", "",
             spend_line, ""]
    order = ["feed_stale", "runs_failed", "feed_backup", "forecast", "no_read", "unpublished", "recheck", "stalled", "stuck", "cam", "dup", "spend", "runs_missing"]
    for kind in order:
        group = [f for f in findings if f.kind == kind]
        if not group:
            continue
        lines.append(f"### {kind.replace('_', ' ')}")
        for f in group:
            tag = "" if f.key in previous else " **(new)**"
            lines.append(f"- {f.line}{tag} `{f.key}`")
        for fix in dict.fromkeys(f.fix for f in group):
            lines.append(f"  - Fix: {fix}")
        lines.append("")
    if not findings:
        lines.append("All clear.")
    lines.append("<!-- keys: " + " ".join(sorted(f.key for f in findings)) + " -->")
    return "\n".join(lines) + "\n"


def previous_keys(body: str | None) -> set[str]:
    if not body or "<!-- keys:" not in body:
        return set()
    return set(body.split("<!-- keys:", 1)[1].split("-->", 1)[0].split())
