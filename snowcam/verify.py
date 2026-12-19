"""Automated accuracy check that gates publishing (Family Tripwise owner D49).

1. Before a resort is published, a sample of its daytime reads is re-read by an independent
   verifier: a different model (Sonnet) with a differently worded prompt, shown the images in a
   different order and never shown the first read.
2. A resort passes after 100 verified reads over at least 3 days when every published field
   agrees at least 90% of the time, no read claims fresh snow the verifier does not see, and
   stake depth is within 1 inch in 90% of reads and never off by more than 2 inches.
   Fields that fail stay out of the feed; the resort can publish the rest.
3. After publishing, 10% of reads are re-read by Haiku with the verifier prompt; where it
   disagrees, Sonnet breaks the tie. A published field whose agreement over its last 50 checks
   drops below 85%, or any false fresh-snow read, unpublishes the resort automatically.
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone

from PIL import Image

from . import reader
from .fusion import BUSY3 as BUSY, COVER, MIN_CONF

INITIAL_MODEL = reader.ESCALATE_MODEL
SPOT_MODEL = reader.DEFAULT_MODEL
# Owner, 2026-11-16: release early and keep checking. A resort publishes after 20 checks over
# 2+ days (fields with 20+ checks at 90%+); checks continue at full rate to 100, a published
# field drops below 85%, and spot checks take over after 100.
SAMPLE_TARGET = 100
# API cost (owner 12-03, "credits are burning"): resorts already on the pages finish their first 100
# checks at 1 per pass instead of PER_RESORT_PER_RUN, and all initial checks (first-100 and re-checks)
# share a daily budget, resorts not yet on the pages first. The bar is unchanged; it is reached slower.
PUBLISHED_INITIAL_PER_RUN = 1
# 12-03 21Z (S0d step 4): 150 -> 80. On 12-03 the 150 went 65 to resorts off the pages (first 100 and re-checks)
# and 85 to 36 published resorts still short of 100; 80 keeps every off-page check and ~15/day for the published
# ones (shuffled, so no resort starves). Saves ~70 batched Sonnet checks (~$0.29/day). Same bar, reached slower.
INITIAL_PER_DAY = 80
PUBLISH_MIN_READS = 20
FIELD_MIN = 20
MIN_DAYS = 2
PASS_AGREE = 0.90
DROP_AGREE = 0.85
DROP_WINDOW = 50
SPOT_SHARE = 0.10
PER_RESORT_PER_RUN = 4
# Re-checks (owner, 2026-11-26): a resort taken off the pages, or one that used all 100 checks
# without passing, keeps getting 2 checks a pass. It is judged only on checks made after it was
# taken off (the latest 100), at the same bar, so a fixed cam can earn its way back on fresh
# frames and old passing checks never re-publish it. About $0.03 a pass per resort.
RECHECK_PER_RUN = 2
# 12-02 (S0/S1): a resort off the pages lacks only a checked snow field, so a re-check goes to a read
# that can score one: confident on a snow field its cam is not blocked on (or whose block is still
# waiting on current-definition checks, so blocks can lift). On 12-01 only 46 of 128 re-checks could
# score a snow field; reads that cannot are no longer re-checked (fewer Sonnet calls, faster returns).

# Fields compared, by role. Busyness (quiet / normal / busy) and snow cover (good / thin)
# are compared on the same three-grade scales the feed publishes.
CHECK_FIELDS = ["fresh_snow", "snow_cover", "snowmaking", "lifts_moving", "base_busyness",
                "visibility", "precip_now", "stake_new_snow"]
SCALES = {"base_busyness": BUSY, "snow_cover": COVER}
SNOWY = {"dusting", "light", "heavy"}

SCHEMA = """
create table if not exists verifications (
  id integer primary key, reading_id integer unique, cam text, resort text, ts text,
  phase text, model text, fields json, tiebreak json, created text
);
create table if not exists publish_state (
  resort text primary key, publish integer, fields json, summary json, changed text
);
create table if not exists recheck (resort text primary key, since text);
"""

VERIFY_SYSTEM = (
    "You are checking a ski-resort webcam image for a second opinion. Report only what you can "
    "see yourself. Do not identify or count people. If the image does not let you tell, answer "
    "'unknown'. Being wrong with confidence is worse than saying unknown."
)
# v0.6 (2026-11-26): the same written definitions as the first read (reader.FIELDS), asked
# independently: a different model, the image order reversed and no sight of the first read.
SHARED = ["fresh_snow", "snow_cover", "snowmaking", "visibility", "precip_now"]
HELP = {
    **{f: reader.FIELDS[f]["help"] for f in SHARED},
    "lifts_moving": "Are the lift chairs evidently running? Unknown unless obvious.",
    "base_busyness": "How busy does the base area look compared with an empty base? Never count people.",
    "stake_new_snow": "How much snow sits on the snow board or at the foot of the stake?",
}


def ensure(con) -> None:
    con.executescript(SCHEMA)
    # Resorts taken off before re-checks existed (2026-11-26) start their window when they were taken off.
    con.execute("insert or ignore into recheck select resort, changed from publish_state where publish=0 and changed is not null")


def _schema(fields: list[str], stake: bool) -> dict:
    props = {f: {"type": "object", "properties": {
        "value": {"type": "string", "enum": reader.FIELDS[f]["enum"]},
        "conf": {"type": "number", "minimum": 0, "maximum": 1}}, "required": ["value", "conf"]} for f in fields}
    if stake:
        props.update(reader.STAKE_PROPS)  # flat, as in the first read (v0.5)
    return {"type": "object", "properties": props, "required": list(props)}


def build_request(cam, frame: Image.Image, ref: Image.Image | None, model: str) -> dict:
    fields = [f for f in reader.ROLE_FIELDS[cam.role] if f in CHECK_FIELDS]
    content: list[dict] = []
    n = 1
    if ref is not None:  # reference first: a different order from the first read
        content += [{"type": "text", "text": f"Image {n} (comparison: a clear day at this camera):"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": reader._b64(ref)}}]
        n += 1
    content += [{"type": "text", "text": f"Image {n} (the image to check):"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": reader._b64(frame)}}]
    lines = [f"Camera at {cam.resort_name}. {reader.view_note(cam)}", f"Check Image {n}. For each item pick one option:"]
    for f in fields:
        lines.append(f"- {f}: {HELP[f]} Options: {', '.join(reader.FIELDS[f]['enum'])}.")
    if cam.role == "stake":
        lines.append("- stake_inches: snow depth on the stake ruler in inches (0 if bare, null if unreadable). "
                     "The ruler's 0 is at the board; read the number at the snow surface.")
    lines.append("Give a confidence from 0 to 1 for each. Use the record_check tool.")
    content.append({"type": "text", "text": "\n".join(lines)})
    return {"model": model, "max_tokens": 6000 if model == INITIAL_MODEL else 600,
            **reader.cached_prefix(VERIFY_SYSTEM, [{"name": "record_check", "description": "Record the second-opinion check.",
                                                    "input_schema": _schema(fields, cam.role == "stake")}]),
            "tool_choice": {"type": "tool", "name": "record_check"},
            "messages": [{"role": "user", "content": content}]}


def call(request: dict) -> dict:
    r = reader.call(request, kind="check")  # same transport: forced tool, auto fallback, empty-answer check
    return r.fields


def _val(field: str, f: dict | None):
    if not isinstance(f, dict) or f.get("value") in (None, "unknown"):
        return None
    v = f["value"]
    return SCALES.get(field, {}).get(v, v)


def spot_triage(first: dict, check: dict, published: set) -> tuple[bool, dict]:
    """Cheap spot check: does it need a Sonnet tie-break? (2026-11-26)

    Only a confident contradiction of a published field (or a false fresh-snow read, which can
    unpublish a resort) earns the tie-break. Otherwise disagreements are left unscored (None):
    an unsure checker or an unpublished field is no evidence either way, and only agreements
    count. Since 11-20, 55% of tie-breaks touched no published field and most were the cheap
    checker answering 'unknown' on snowmaking."""
    cmp_ = compare(first, check)
    if false_fresh(first, check):
        return True, cmp_
    for f, ok in cmp_.items():
        if f == "stake_inches":
            if ok is not None and ok > 1 and f in published:
                return True, cmp_
            continue
        b = check.get(f)
        confident = isinstance(b, dict) and (b.get("conf") or 0) >= MIN_CONF and _val(f, b) is not None
        if ok is False and confident and f in published:
            return True, cmp_
    scored = {f: (None if (ok is False or (f == "stake_inches" and ok is not None and ok > 1)) else ok)
              for f, ok in cmp_.items()}
    return False, scored


def answered(field: str, f) -> bool:
    """Did the checker give an answer for this field? 'unknown' is an answer (it counts against the read);
    a value outside the field's scale is a broken reply, not an answer (12-02: four Sonnet checks returned
    tool-call markup such as '<parameter name="value">patchy' in every field, scored as 18 misses)."""
    v = f.get("value") if isinstance(f, dict) else None
    if not isinstance(v, str):
        return True
    enum = reader.FIELDS.get(field, {}).get("enum")
    return not enum or v in enum or v in SCALES.get(field, {}).values()


def compare(first: dict, check: dict) -> dict:
    """Per field: True (agree), False (disagree) or None (first read published nothing, or the
    checker's reply for that field was broken)."""
    out = {}
    for f in CHECK_FIELDS:
        a = first.get(f)
        if not isinstance(a, dict) or a.get("conf", 0) < MIN_CONF or _val(f, a) is None:
            continue  # not published, so not judged
        if not answered(f, check.get(f)):
            out[f] = None
            continue
        out[f] = _val(f, a) == _val(f, check.get(f))
    a, b = first.get("stake_inches"), check.get("stake_inches")
    if isinstance(a, dict) and a.get("conf", 0) >= MIN_CONF and a.get("value") is not None:
        bv = (b or {}).get("value")
        out["stake_inches"] = None if bv is None else abs(float(a["value"]) - float(bv))
    return out


def false_fresh(first: dict, check: dict) -> bool:
    for f in ("fresh_snow", "stake_new_snow"):
        a = first.get(f)
        if isinstance(a, dict) and a.get("conf", 0) >= MIN_CONF and a.get("value") in SNOWY \
                and (check.get(f) or {}).get("value") == "none":
            return True
    return False


def window_start(con, resort: str) -> str | None:
    """When a resort was last taken off the pages: only checks after this count toward its record."""
    row = con.execute("select since from recheck where resort=?", (resort,)).fetchone()
    return row["since"] if row else None


def mark_unpublished(con, resort: str, when: str) -> None:
    con.execute("insert or replace into recheck(resort, since) values (?, ?)", (resort, when))


def checks_in_window(con, resort: str) -> int:
    since = window_start(con, resort)
    return con.execute("select count(*) from verifications where resort=? and phase='initial' and (? is null or ts > ?)",
                       (resort, since, since)).fetchone()[0]


# Early finish (2026-11-27): a published resort leaves the first-100 checks once every published
# field is clearly above the bar: one-sided 95% Wilson lower bound >= 85% on 40+ checks
# (about at most 2 misses in 40). Spot checks then take over, as after 100.
EARLY_MIN = 40
EARLY_LB = 0.85


def wilson_lb(k: int, n: int, z: float = 1.645) -> float:
    if n == 0:
        return 0.0
    p = k / n
    return (p + z * z / (2 * n) - z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)) / (1 + z * z / n)


def early_done(con, resort: str, fields: list | set) -> bool:
    fields = set(fields or [])
    if not fields or "stake_inches" in fields:
        return False
    ev = evaluate(con, resort, keep=fields)
    if ev["reads"] < EARLY_MIN:
        return False
    for f in fields:
        d = ev["detail"].get(f) or {}
        n, a = d.get("n", 0), d.get("agreement", 0)
        if n < EARLY_MIN or wilson_lb(round(a * n), n) < EARLY_LB:
            return False
    return True


# Second-opinion checks that nobody waits for go through the Message Batches API at half price
# (2026-11-27); results are collected by the next pass. Spot checks stay direct, because a
# disagreement there needs a tie-break on the same frame, which is gone after the pass.
PENDING = """
create table if not exists pending_checks (
  custom_id text primary key, batch_id text not null, reading_id integer not null, cam text not null,
  resort text not null, ts text not null, phase text not null, model text not null, created text not null
);
"""
BATCH_EXPIRE_H = 26


def pending_count(con, resort: str) -> int:
    con.executescript(PENDING)
    return con.execute("select count(*) from pending_checks where resort=? and phase='initial'", (resort,)).fetchone()[0]


def submit_batch(con, items: list[tuple]) -> str | None:
    """items: (row, cam, phase, request). One batch per pass; returns its id."""
    if not items:
        return None
    import anthropic
    con.executescript(PENDING)
    reqs = []
    for row, cam, phase, req in items:
        req = {**req, "tool_choice": {"type": "auto"}, "max_tokens": max(req.get("max_tokens", 600), 6000)} \
            if req["model"] == INITIAL_MODEL else req  # Sonnet refuses a forced tool call
        reqs.append({"custom_id": f"r{row['id']}-{phase}", "params": req})
    batch = anthropic.Anthropic().messages.batches.create(requests=reqs)
    for (row, cam, phase, req), r in zip(items, reqs):
        con.execute("insert or replace into pending_checks values (?,?,?,?,?,?,?,?,?)",
                    (r["custom_id"], batch.id, row["id"], cam.id, cam.resort_id, row["ts"], phase,
                     req["model"], now_iso()))
    con.commit()
    return batch.id


def collect_batches(con) -> list[tuple]:
    """Finished batch results: (pending row, check fields or None, error or None)."""
    import anthropic
    con.executescript(PENDING)
    client = anthropic.Anthropic()
    out = []
    for (bid,) in con.execute("select distinct batch_id from pending_checks").fetchall():
        b = client.messages.batches.retrieve(bid)
        rows = {r["custom_id"]: r for r in con.execute("select * from pending_checks where batch_id=?", (bid,))}
        if b.processing_status != "ended":
            oldest = min(r["created"] for r in rows.values())
            if datetime.fromisoformat(oldest) < datetime.now(timezone.utc) - timedelta(hours=BATCH_EXPIRE_H):
                con.execute("delete from pending_checks where batch_id=?", (bid,))
                out += [(r, None, "batch expired") for r in rows.values()]
            continue
        for res in client.messages.batches.results(bid):
            r = rows.pop(res.custom_id, None)
            if r is None:
                continue
            if res.result.type == "succeeded":
                try:
                    out.append((r, reader.parse(res.result.message, r["model"], "check-batch", discount=0.5).fields, None))
                except Exception as e:
                    out.append((r, None, f"{type(e).__name__}: {str(e)[:120]}"))
            else:
                out.append((r, None, res.result.type))
        out += [(r, None, "missing from results") for r in rows.values()]
        con.execute("delete from pending_checks where batch_id=?", (bid,))
    con.commit()
    return out


def initial_used_today(con) -> int:
    day = now_iso()[:10]
    con.executescript(PENDING)
    return (con.execute("select count(*) from verifications where phase='initial' and created>=?", (day,)).fetchone()[0]
            + con.execute("select count(*) from pending_checks where phase='initial' and created>=?", (day,)).fetchone()[0])


def pick(con, reg, since_iso: str, rng: random.Random) -> list[tuple]:
    """This run's reads to check: up to 4 per unpublished resort, about 10% for published ones,
    and 2 re-checks for a resort that was taken off or used all its checks without passing."""
    published_fields = {r["resort"]: json.loads(r["fields"] or "[]")
                        for r in con.execute("select resort, fields from publish_state where publish=1")}
    published = set(published_fields)
    rows = con.execute(
        "select r.id, r.cam, r.ts, r.fields, f.path from readings r join frames f on f.id=r.frame_id "
        "left join verifications v on v.reading_id=r.id where v.id is null and r.ts>=?", (since_iso,)).fetchall()
    by_resort: dict[str, list] = {}
    for row in rows:
        try:
            cam = reg.cam(row["cam"])
        except KeyError:
            continue
        by_resort.setdefault(cam.resort_id, []).append((row, cam))
    out, out_pub = [], []
    late_left = max(0, min(LATE_PER_PASS, LATE_PER_DAY - late_used_today(con)))
    blocks = cam_blocks(con) if late_left else {}
    spot_stage: dict[str, list] = {}
    rblocks: dict | None = None
    rejudge: set = set()
    for rid, items in by_resort.items():
        rng.shuffle(items)
        n = checks_in_window(con, rid) + pending_count(con, rid)
        if rid in published:
            done = n < SAMPLE_TARGET and early_done(con, rid, published_fields.get(rid, []))
            if n < SAMPLE_TARGET and not done:  # published early (or back early): checking on to 100, slower
                out_pub += [(row, cam, "initial") for row, cam in items[:PUBLISHED_INITIAL_PER_RUN]]
            else:
                spot_stage[rid] = items
        elif window_start(con, rid) is None and n < SAMPLE_TARGET:
            out += [(row, cam, "initial") for row, cam in items[:PER_RESORT_PER_RUN]]
        else:  # taken off, or all 100 used without passing: keep re-checking on fresh frames
            if rblocks is None:
                rejudge = set()
                rblocks = cam_blocks(con, rejudge)
            out += [(row, cam, "initial") for row, cam in recheck_picks(items, rblocks, rejudge)]
    left = max(0, INITIAL_PER_DAY - initial_used_today(con))
    rng.shuffle(out_pub)  # the published share is small now: spread it across resorts, not reading order
    out = (out + out_pub)[:left]  # resorts not yet on the pages first
    # Late top-ups first (snow fields before the rest, random order within), then ~10% spot checks.
    if late_left:
        cands = []
        for rid, items in spot_stage.items():
            if short := short_fields(con, rid, published_fields.get(rid, []), blocks):
                cands.append((not (short & (SNOW_FIELDS | {"stake_new_snow"})), rng.random(), rid, short))
        for _, _, rid, short in sorted(cands):
            if late_left <= 0:
                break
            items = spot_stage[rid]
            snowy_short = short & (SNOW_FIELDS | {"stake_new_snow"})
            useful = [(bool(snowy_short & got), it) for it in items
                      if (got := usable_on(json.loads(it[0]["fields"] or "{}"), short, blocks.get(it[1].id, set())))]
            hit = max(useful, key=lambda u: u[0])[1] if useful else None
            if hit:
                out.append((hit[0], hit[1], "late"))
                spot_stage[rid] = [it for it in items if it is not hit]
                late_left -= 1
    for rid, items in spot_stage.items():
        out += [(row, cam, "spot") for row, cam in items if rng.random() < SPOT_SHARE]
    return out


def storm_pick(con, reg, since_iso: str, exclude: set, rng: random.Random) -> list[tuple]:
    """Extra checks on snow days (owner 11-28/29): first reads from resorts the forecast calls snowy
    (snowcam/weather.py). Per snowy resort and pass: one random frame (phase "storm", the honest
    snow-day yardstick) and one frame where the student and Haiku disagree or the student is unsure
    (phase "storm-hard", the most useful labels for training). Capped per pass and per day; never
    counted for publishing. Looks back 4 h: student answers are written after this step each pass."""
    from . import weather
    con.executescript(PENDING)
    day = now_iso()[:10]
    used = (con.execute("select count(*) from verifications where phase like 'storm%' and created>=?", (day,)).fetchone()[0]
            + con.execute("select count(*) from pending_checks where phase like 'storm%' and created>=?", (day,)).fetchone()[0])
    budget = min(weather.STORM_PER_PASS, weather.STORM_PER_DAY - used)
    if budget <= 0:
        return []
    look = min(since_iso, (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat())
    pending = {r[0] for r in con.execute("select reading_id from pending_checks")}
    rows = con.execute(
        "select r.id, r.cam, r.ts, r.fields, f.path from readings r join frames f on f.id=r.frame_id "
        "left join verifications v on v.reading_id=r.id where v.id is null and r.ts>=? and r.model like 'claude-haiku%'",
        (look,)).fetchall()
    try:
        preds = {r[0]: (json.loads(r[1]), json.loads(r[2])) for r in
                 con.execute("select reading_id, fields, sure from student_preds where ts>=?", (look,))}
    except sqlite3.OperationalError:  # no shadow table yet
        preds = {}
    from .student import _lab
    def hardness(row) -> int:
        p = preds.get(row["id"])
        if not p:
            return 0
        sf, sure = p
        first = json.loads(row["fields"] or "{}")
        return sum((sf.get(f, {}).get("value") != _lab(first, f)) + (not sure.get(f, False)) for f in sf)
    by_resort: dict[str, list] = {}
    for row in rows:
        if row["id"] in exclude or row["id"] in pending:
            continue
        try:
            cam = reg.cam(row["cam"])
        except KeyError:
            continue
        by_resort.setdefault(cam.resort_id, []).append((row, cam))
    out = []
    for rid, items in sorted(by_resort.items()):
        if not weather.snowy(con, rid):
            continue
        rng.shuffle(items)
        rand = items[0]
        out.append((rand[0], rand[1], "storm"))
        rest = sorted(items[1:], key=lambda it: -hardness(it[0]))
        if rest and hardness(rest[0][0]) > 0:
            out.append((rest[0][0], rest[0][1], "storm-hard"))
    rng.shuffle(out)
    return out[:budget]


def rescore(con) -> int:
    """Re-score stored checks with the current compare rules (e.g. after a scale change).
    Both reads are kept, so this costs nothing and changes no reading."""
    n = 0
    for r in con.execute("select v.id, v.fields, v.tiebreak, r.fields first from verifications v "
                         "join readings r on r.id=v.reading_id").fetchall():
        first, check = json.loads(r["first"] or "{}"), json.loads(r["fields"] or "{}")
        res = json.loads(r["tiebreak"] or "{}")
        cmp_ = compare(first, check)
        if res.get("triaged"):  # no tie-break was run: disagreements stay unscored
            cmp_ = {f: (None if (ok is False or (f == "stake_inches" and ok is not None and ok > 1)) else ok)
                    for f, ok in cmp_.items()}
            new = dict(res, compare=cmp_, false_fresh=False)
        else:
            new = dict(res, compare=cmp_, false_fresh=false_fresh(first, check))
        if new != res:
            con.execute("update verifications set tiebreak=? where id=?", (json.dumps(new), r["id"]))
            n += 1
    return n


SNOW_FIELDS = {"snow_cover", "fresh_snow", "stake_inches"}

# A cam whose two readers keep disagreeing on a field (e.g. a lake view read for snow cover, or a
# trail that sits on the patchy/mostly line) stops counting for that field: it is not fused, not
# published and not scored. Computed from all checks, for every resort alike (2026-11-25).
BLOCK_MIN = 10
BLOCK_BELOW = 0.70
# The same rule on a cam's low-confidence reads alone (12-01, S1). Haiku's fresh_snow at the minimum
# publish confidence (0.6) agreed with the Sonnet check 84% on unblocked cams, against 98% at 0.7+;
# most misses are the checker unable to tell (12-01: 132 of 192 fresh_snow misses since 11-29). A
# global 0.7 floor would also drop cams whose 0.6 reads agree (Wildcat 98%, Cataloochee 100%), so it is
# judged per cam: when a cam's reads under LOW_BAND[f] fail the block rule, those reads are dropped
# (`<field>:low` in the block set; not published, not judged), and the full block is judged on that
# cam's confident reads once it has BLOCK_MIN of them.
LOW_BAND = {"fresh_snow": 0.7}
LOW = ":low"


def dropped(blocked: set, f: str, first_field) -> bool:
    """Is field f of a first read off the pages (and out of the score) for a cam with these blocks?"""
    if f in blocked:
        return True
    if f in LOW_BAND and f + LOW in blocked:
        conf = (first_field.get("conf") or 0) if isinstance(first_field, dict) else 0
        return conf < LOW_BAND[f]
    return False


def cam_blocks(con, rejudge: set | None = None) -> dict[str, set]:
    """Per cam, the fields it is blocked on. If `rejudge` is given, it is filled with the (cam, field)
    pairs of redefined fields (FIELD_DEFINED) that still have fewer than BLOCK_MIN current checks."""
    per: dict[tuple, list] = {}
    cur: dict[tuple, list] = {}
    high: dict[tuple, list] = {}
    # Initial and spot checks both count, so a cam that starts slipping after the first 100 is caught.
    # A redefined field (FIELD_DEFINED) is judged on current-definition checks alone once a cam has
    # BLOCK_MIN of them; until then the old record stands, so a block never lifts without new evidence.
    for r in con.execute("select v.cam, v.tiebreak, r.prompt_version pv, r.fields first from verifications v "
                         "left join readings r on r.id=v.reading_id where v.phase in ('initial', 'spot', 'late')"):
        pv = _pv(r["pv"])
        first = json.loads(r["first"] or "{}")
        for f, ok in json.loads(r["tiebreak"] or "{}").get("compare", {}).items():
            if ok is not None and f != "stake_inches":
                per.setdefault((r["cam"], f), []).append(bool(ok))
                if f in LOW_BAND:
                    a = first.get(f)
                    low = ((a.get("conf") or 0) if isinstance(a, dict) else 0) < LOW_BAND[f]
                    (per.setdefault((r["cam"], f + LOW), []) if low else high.setdefault((r["cam"], f), [])).append(bool(ok))
                if f in FIELD_DEFINED and (pv is None or pv >= FIELD_DEFINED[f]):
                    cur.setdefault((r["cam"], f), []).append(bool(ok))
    def fails(xs: list) -> bool:
        return len(xs) >= BLOCK_MIN and sum(xs) / len(xs) < BLOCK_BELOW

    out: dict[str, set] = {}
    for (cam, f), xs in per.items():
        if f.endswith(LOW):
            continue
        if rejudge is not None and f in FIELD_DEFINED and len(cur.get((cam, f), [])) < BLOCK_MIN:
            rejudge.add((cam, f))
        if f in FIELD_DEFINED and len(cur.get((cam, f), [])) >= BLOCK_MIN:
            xs = cur[(cam, f)]
        if f in LOW_BAND and fails(per.get((cam, f + LOW), [])):
            out.setdefault(cam, set()).add(f + LOW)
            if len(high.get((cam, f), [])) >= BLOCK_MIN:
                xs = high[(cam, f)]
        if fails(xs):
            out.setdefault(cam, set()).add(f)
    return out


def has_snow(fields) -> bool:
    return bool(SNOW_FIELDS & set(fields))


# When a field's definition changes in the shared reader/checker prompt, checks of reads made under the
# old definition say nothing about the values now published (2026-11-30, S1: v0.7 judges snow cover on
# the runs only; Keystone, Schweitzer and Jackson Hole were held off by checks of v0.6 cover reads).
# A resort that is not on the pages (new, or taken off) scores such a field only on reads made with
# the current definition, at the unchanged bar, and those checks must span MIN_DAYS days, like a new
# resort. Published resorts keep their record (dropping it could take a correct field off the pages);
# spot checks judge them as before.
FIELD_DEFINED = {"snow_cover": (0, 7)}


def _pv(version: str | None) -> tuple | None:
    """'v0.7' -> (0, 7); None when missing or unparsable (such checks are counted)."""
    try:
        return tuple(int(x) for x in (version or "").lstrip("v").split("."))
    except ValueError:
        return None


def evaluate(con, resort: str, keep: set | None = None, blocks: dict | None = None,
             current_defs: bool | None = None, late: bool = False) -> dict:
    """Pass/fail per field for a resort from its latest initial checks. A field already published
    (in keep) stays while it holds 85%; a new field needs 90%. Unless told otherwise, a resort with
    nothing published scores redefined fields (FIELD_DEFINED) only on current-definition reads."""
    keep = keep or set()
    current_defs = (not keep) if current_defs is None else current_defs
    blocks = cam_blocks(con) if blocks is None else blocks
    # The latest 100 initial checks; for a resort taken off the pages, only those made since.
    since = window_start(con, resort)
    rows = con.execute("select v.cam, v.ts, v.fields, v.tiebreak, r.prompt_version pv, r.fields first from verifications v "
                       "left join readings r on r.id=v.reading_id where v.resort=? and v.phase='initial' "
                       "and (? is null or v.ts > ?) order by v.id desc limit ?",
                       (resort, since, since, SAMPLE_TARGET)).fetchall()
    if late:  # top-up checks of a published resort's short fields (LATE_*), same model and bar
        rows += con.execute("select v.cam, v.ts, v.fields, v.tiebreak, r.prompt_version pv, r.fields first from verifications v "
                            "left join readings r on r.id=v.reading_id where v.resort=? and v.phase='late' "
                            "and (? is null or v.ts > ?) order by v.id desc", (resort, since, since)).fetchall()
    days = {r["ts"][:10] for r in rows}
    agree: dict[str, list] = {}
    stake: list[float] = []
    falsefresh = 0
    fdays: dict[str, set] = {}
    for r in rows:
        res = json.loads(r["tiebreak"] or "{}")
        blocked = blocks.get(r["cam"], set())
        first = json.loads(r["first"] or "{}")
        for f, ok in res.get("compare", {}).items():
            if dropped(blocked, f, first.get(f)):
                continue
            if current_defs and f in FIELD_DEFINED:
                pv = _pv(r["pv"])
                if pv is not None and pv < FIELD_DEFINED[f]:
                    continue
                if ok is not None:
                    fdays.setdefault(f, set()).add(r["ts"][:10])
            if f == "stake_inches":
                if ok is not None:
                    stake.append(ok)
            elif ok is not None:
                agree.setdefault(f, []).append(ok)
        falsefresh += bool(res.get("false_fresh")) and not dropped(blocked, "fresh_snow", first.get("fresh_snow"))
    fields_ok = []
    detail = {}
    for f, xs in agree.items():
        rate = sum(xs) / len(xs)
        detail[f] = {"n": len(xs), "agreement": round(rate, 3)}
        bar = DROP_AGREE if f in keep else PASS_AGREE
        spread = f not in fdays or len(fdays[f]) >= MIN_DAYS
        if len(xs) >= FIELD_MIN and rate >= bar and spread and not (f == "fresh_snow" and falsefresh):
            fields_ok.append(f)
    if stake:
        within1 = sum(d <= 1 for d in stake) / len(stake)
        detail["stake_inches"] = {"n": len(stake), "within_1in": round(within1, 3), "max_off": max(stake)}
        bar = DROP_AGREE if "stake_inches" in keep else PASS_AGREE
        if len(stake) >= FIELD_MIN and within1 >= bar and max(stake) <= 2:
            fields_ok.append("stake_inches")
    # The page is about snow: a resort needs a checked snow field, not only weather or crowds.
    ready = len(rows) >= PUBLISH_MIN_READS and len(days) >= MIN_DAYS and has_snow(fields_ok)
    allv = [x for xs in agree.values() for x in xs]
    return {"reads": len(rows), "days": len(days), "false_fresh": falsefresh, "fields_ok": sorted(fields_ok),
            "agreement": round(sum(allv) / len(allv), 3) if allv else None, "detail": detail, "ready": ready}


def late_fields(con, resort: str, fields: list | set, blocks: dict | None = None) -> list[str]:
    """Fields a published resort has earned since its field list was set (2026-11-30, family-tripwise
    DR1): the same initial checks re-scored with today's cam blocks, at the unchanged new-field bar
    (90% on 20+ checks, no false fresh snow). Before this, a field that missed while a bad cam still
    counted (Vail snowmaking 68% -> 98% once Eagle's Nest was blocked) stayed off for good."""
    have = set(fields or [])
    ev = evaluate(con, resort, keep=have, blocks=blocks, late=True)
    return sorted(set(ev["fields_ok"]) - have)


# Late top-up checks (2026-11-30, S1b / family-tripwise DR1). A published resort past its first 100
# checks gets only cheap spot checks, which never score an unpublished field fairly (their
# disagreements go unscored), so a field with too few initial checks (Vail stake_inches 10/20)
# could never join. Such a resort gets a few more checks of the initial kind: Sonnet, batched, and
# scored exactly like the initial checks, on reads whose first read gave a confident value for a
# short field. Only fields under FIELD_MIN checks are targeted, and targeting stops at FIELD_MIN
# whatever the result, so this is a fixed sample, not checking until a field passes. Recurring
# spend: at most LATE_PER_DAY batched Sonnet checks (~$0.004 each; 12-19: 30 -> 10 a day, ~$0.04, S0d step 4).
LATE_PER_DAY = 10
LATE_PER_PASS = 4


def recheck_picks(items: list, blocks: dict, rejudge: set, n: int = RECHECK_PER_RUN) -> list:
    """Up to n of a re-checked resort's (shuffled) reads that can score a snow field: unblocked
    snow fields first, then those whose cam block is still being re-judged."""
    ranked = []
    for row, cam in items:
        conf = confident_on(json.loads(row["fields"] or "{}"), SNOW_FIELDS)
        if not conf:
            continue
        first = json.loads(row["fields"] or "{}")
        blocked = blocks.get(cam.id, set())
        if any(not dropped(blocked, f, first.get(f)) for f in conf):
            ranked.append((0, row, cam))
        elif any((cam.id, f) in rejudge for f in conf):
            ranked.append((1, row, cam))
    ranked.sort(key=lambda t: t[0])  # stable: keeps the shuffled order within a rank
    return [(row, cam) for _, row, cam in ranked[:n]]


def short_fields(con, resort: str, fields: list | set, blocks: dict | None = None) -> set:
    """Unpublished fields of a published resort with some but fewer than FIELD_MIN scored checks."""
    have = set(fields or [])
    ev = evaluate(con, resort, keep=have, blocks=blocks, late=True)
    return {f for f, d in ev["detail"].items() if f not in have and d["n"] < FIELD_MIN}


def confident_on(first: dict, fields: set) -> set:
    """The fields a first read gave a confident value for, i.e. those a check of it would score."""
    out = set()
    for f in fields:
        a = first.get(f)
        if not isinstance(a, dict) or (a.get("conf") or 0) < MIN_CONF:
            continue
        if (f == "stake_inches" and a.get("value") is not None) or (f != "stake_inches" and _val(f, a) is not None):
            out.add(f)
    return out


def usable_on(first: dict, fields: set, blocked: set) -> set:
    """confident_on, less what this cam's blocks drop."""
    return {f for f in confident_on(first, fields) if not dropped(blocked, f, first.get(f))}


def late_used_today(con) -> int:
    con.executescript(PENDING)
    day = now_iso()[:10]
    return (con.execute("select count(*) from verifications where phase='late' and created>=?", (day,)).fetchone()[0]
            + con.execute("select count(*) from pending_checks where phase='late' and created>=?", (day,)).fetchone()[0])


def spot_ok(con, resort: str, fields: list[str]) -> tuple[bool, str]:
    """Keep publishing? Last 50 spot checks per published field, after tie-breaks.

    For a resort that came back, only checks since it was taken off (owner 11-26: judged only on those, at the same bar).
    12-19: the old ones still counted here, so the misses that took a resort off took it off again days after it had
    earned its way back (replay: Jackson Hole, Schweitzer; Vail would have been next)."""
    since = window_start(con, resort)
    rows = con.execute("select v.cam, v.tiebreak, r.fields first from verifications v left join readings r on r.id=v.reading_id "
                       "where v.resort=? and v.phase='spot' and (? is null or v.ts > ?) order by v.id desc limit ?",
                       (resort, since, since, DROP_WINDOW)).fetchall()
    blocks = cam_blocks(con)
    per: dict[str, list] = {}
    for r in rows:
        res = json.loads(r["tiebreak"] or "{}")
        blocked = blocks.get(r["cam"], set())
        first = json.loads(r["first"] or "{}")
        if res.get("false_fresh") and not dropped(blocked, "fresh_snow", first.get("fresh_snow")):
            return False, "false fresh-snow read in a spot check"
        for f, ok in res.get("compare", {}).items():
            if f in fields and ok is not None and f != "stake_inches" and not dropped(blocked, f, first.get(f)):
                per.setdefault(f, []).append(ok)
    for f, xs in per.items():
        if len(xs) >= 20 and sum(xs) / len(xs) < DROP_AGREE:
            return False, f"{f} agreement {sum(xs) / len(xs):.0%} over the last {len(xs)} checks"
    return True, ""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
