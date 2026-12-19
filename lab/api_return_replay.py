"""Dry run of the days after API credits return: replays saved passes through the real pipeline code with the API "on".
No model calls: the readers, checker and profiler are stubs that agree with the student and cost what they cost on 12-02/03.

Usage: python lab/api_return_replay.py <work dir> [start]   (no network, writes only under <work dir>/sim)
<work dir>: ref/ = the data branch's refs and last, art/<run>/frames = unpacked frames-<run> artifacts, s.db = the data branch's database.
Each pass runs reference-missing, describe-new, read, verify, check-publish, fuse and export-feed as collect.yml does. Forecasts are the
latest stored ones; night frames are left out. It answers: does any step crash, which cams lose their reference or profile and how often, and what a day costs.
"""
import contextlib, hashlib, io, json, shutil, sqlite3, sys, traceback
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, ".")
import cv2
import time_machine
from PIL import Image

from snowcam import cli, describe, gates, reader, store, student, verify

W = Path(sys.argv[1]).resolve()
START = sys.argv[2] if len(sys.argv) > 2 else "2026-12-16T13"
SIM = W / "sim"
VIEW_SHIFT = gates._view_shift
COST = {("read", "haiku"): 0.00048, ("read", "sonnet"): 0.0131, ("check", "haiku"): 0.0005,
        ("check-batch", "sonnet"): 0.0041, ("profile", "sonnet"): 0.006}


def spend(kind, model):
    reader.CALLS.append((datetime.now(timezone.utc).isoformat(timespec="seconds"), kind, model, 0, 0, 0, 0,
                         COST[kind, "haiku" if "haiku" in model else "sonnet"]))


def gate(job):
    cv2.setNumThreads(1)
    cam, path, when, hashes, edges, offline, ref = job
    im = Image.open(path).convert("RGB")
    r = rm = None
    if ref.exists():
        r = Image.open(ref).convert("RGB")
        mp = ref.with_name("metrics.json")
        rm = json.loads(mp.read_text()) if mp.exists() else gates.metrics(r)
    h = gates.phash(im)
    if r is not None:  # feature matching is the slow part: keep its answer per frame and reference, so a second run is quick
        memo = W / "memo" / (hashlib.md5(path.read_bytes() + ref.read_bytes()).hexdigest())
        if not memo.exists():
            memo.write_text(json.dumps(VIEW_SHIFT(im, r)))
        gates._view_shift = lambda a, b: json.loads(memo.read_text())
    res = gates.run_gates(cam, im, when, h, hashes, offline, r, rm, edges)
    return cam.id, path, when, h, im.size, res.status, res.to_dict()


class FakeStudent:
    """The answers the live student stored for these frames; a frame it never stored an answer for raises (Haiku reads it)."""
    backbones = ["stub"]

    def __init__(self, preds, version):
        self.preds, self.version, self.miss = preds, version, 0

    def read_path(self, cam, path):
        k = "/".join(str(path).split("/")[-3:])
        if k not in self.preds:
            self.miss += 1
            raise LookupError("no stored answer")
        f, s = self.preds[k]
        return json.loads(f), json.loads(s), []


def main():
    shutil.rmtree(SIM, ignore_errors=True)
    (W / "memo").mkdir(exist_ok=True)
    shutil.copytree(W / "ref", SIM)
    shutil.copy(W / "s.db", SIM / "snowcam.db")
    store.DATA, store.FRAMES, store.REFS, store.DB_PATH = SIM, SIM / "frames", SIM / "refs", SIM / "snowcam.db"
    student.EMB_DIR = SIM / "embs"
    con = store.connect()
    preds = {"/".join(p.split("/")[-3:]): (f, s) for p, f, s in con.execute(
        "select f.path, p.fields, p.sure from student_preds p join frames f on f.id=p.frame_id where p.ts>=? and f.path is not null", (START,))}
    dark = {"/".join(p.split("/")[-3:]) for p, sun in con.execute(
        "select path, json_extract(gates, '$.metrics.sun_elevation') from frames where ts>=? and path is not null", (START,)) if (sun or 0) < -6}
    version = con.execute("select version from student_preds order by id desc limit 1").fetchone()[0]
    for t in ("frames", "readings", "skips", "resort_state", "verifications", "fog_held", "student_preds", "calls"):
        con.execute(f"delete from {t} where ts>=?", (START,))
    con.execute("delete from api_state")
    con.commit()
    profiles = {r["cam"]: json.loads(r["profile"]) for r in con.execute("select * from cam_profiles")}
    fake = FakeStudent(preds, version)
    student._SOLO[:] = [fake]

    # stubs: everything that would call the API
    import os
    os.environ["ANTHROPIC_API_KEY"] = "stub"
    latest = {}
    stake = {"stake_inches": {"value": 0, "conf": 0.9}, "stake_new_snow": {"value": "no", "conf": 0.9}, "clock_time": {"value": None, "conf": 0.0}}
    reader.build_request = lambda cam, cur, label, ref, prev, model: {"model": model, "cam": cam}

    def read(req, kind="read"):
        spend("read", req["model"])
        cam = req["cam"]
        f = dict(stake) if cam.role == "stake" else dict(student.fallback_fields(*map(json.loads, latest[cam.id])) or {}) if cam.id in latest else {}
        return reader.Reading(fields=f, evidence="stub", model=req["model"], raw={})

    reader.call = read
    describe.build_request = lambda resort, im: {}

    def profile(req):
        spend("profile", describe.PROFILE_MODEL)
        return dict(usable=True, role="trail", name="stub", describe="stub", lit_at_night=False)

    describe.call = profile
    save = describe.save
    roles = {c.id: c.role for c in cli.load_registry().cams}
    describe.save = lambda con, cam, p, model: save(con, cam, profiles.get(cam) or dict(
        usable=True, role=roles[cam], name=cam, describe="stub", lit_at_night=False), model)
    verify.build_request = lambda cam, im, ref, model: {"model": model, "cam": cam}

    def submit(con, items):
        con.executescript(verify.PENDING)
        for row, cam, phase, req in items:
            con.execute("insert or replace into pending_checks values (?,?,?,?,?,?,?,?,?)",
                        (f"r{row['id']}-{phase}", "stub", row["id"], cam.id, cam.resort_id, row["ts"], phase, req["model"], verify.now_iso()))
        con.commit()
        return "stub" if items else None

    def collect(con):
        con.executescript(verify.PENDING)
        rows = con.execute("select * from pending_checks").fetchall()
        out = []
        for r in rows:
            spend("check-batch", r["model"])
            f = con.execute("select fields from readings where id=?", (r["reading_id"],)).fetchone()
            out.append((r, json.loads(f[0]) if f else None, None if f else "gone"))
        con.execute("delete from pending_checks")
        con.commit()
        return out

    def check(req):
        spend("check", req["model"])
        f = latest.get(req["cam"].id)
        return dict(student.fallback_fields(*map(json.loads, f)) or {}) if f else {}

    verify.submit_batch, verify.collect_batches, verify.call = submit, collect, check

    passes = []
    for d in (W / "art").iterdir():
        fr = [p for p in d.glob("frames/*/*/*.jpg") if "_b" not in p.name and "/".join(p.parts[-3:]) not in dark]
        ts = {p: datetime.strptime(p.parent.name + p.stem, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) for p in fr}
        if ts and min(ts.values()).isoformat() >= START:
            passes.append((max(ts.values()), d.name, ts))
    passes.sort(key=lambda x: x[0])
    events, crashes, log = [], Counter(), open(SIM / "log.txt", "w")
    fields_out = []
    with Pool() as pool:
        for end, run, ts in passes:
            now = end + timedelta(seconds=40)
            with time_machine.travel(now, tick=True):
                cli._CALM.clear(), cli._DRY.clear(), cli._SOLO_STATE.clear()
                con = store.connect()
                cams = {c.id: c for c in cli.load_registry().cams}
                describe.apply(reg := cli.load_registry(), con)
                cams = {c.id: c for c in reg.cams if c.usable}
                off = store.offline_hashes()
                jobs = [(cams[p.parts[-3]], p, t, store.recent_hashes(con, p.parts[-3]), store.recent_edges(con, p.parts[-3]), off,
                         store.reference_path(p.parts[-3])) for p, t in ts.items() if p.parts[-3] in cams]
                for cam, p, when, h, size, status, g in pool.imap_unordered(gate, jobs, chunksize=4):
                    store.insert_frame(con, cam, when, p, h, size, status, g)
                    k = "/".join(str(p).split("/")[-3:])
                    if k in preds:
                        latest[cam] = preds[k]
                con.close()
                feed = SIM / "feed.json"
                for step in (["reference-missing"], ["describe-new"], ["read", "--since-hours", "0.5"], ["verify"], ["check-publish"],
                             ["fuse"], ["report", "--out", str(SIM / "report.html")], ["stake-gate"], ["export-feed", "--out", str(feed)]):
                    buf = io.StringIO()
                    try:
                        with contextlib.redirect_stdout(buf):
                            cli.main(step)
                    except Exception:
                        crashes[step[0]] += 1
                        buf.write("CRASH " + traceback.format_exc())
                    text = buf.getvalue()
                    log.write(f"=== {now:%m-%d %H:%M} {step[0]}\n{text}")
                    for line in text.splitlines():
                        if any(k in line for k in ("reset", "UNPUBLISHED", "PUBLISHED", "CRASH", "API OFF")) or (step[0] == "describe-new" and "usable=" in line):
                            events.append((f"{now:%m-%d %H:%M}", step[0], line[:170]))
                d = json.loads(feed.read_text())["resorts"].values()
                pub = [r for r in d if r["publish"]]
                fields_out.append((f"{now:%m-%d %H:%M}", len(pub), sum(bool(r["fields"]) for r in pub), sum(len(r["fields"]) for r in pub)))
                log.flush()
    con = sqlite3.connect(SIM / "snowcam.db")
    print("crashes", dict(crashes), "| frames with no stored student answer", fake.miss)
    print("feed (time, published, with fields, fields):", *fields_out, sep="\n  ")
    for r in con.execute("select substr(ts,1,10), kind, model, count(*), round(sum(cost),2) from calls where ts>=? group by 1,2,3", (START,)):
        print(*r)
    resets = Counter(line.split()[0] for _, s, line in events if "reset" in line and s == "reference-missing")
    print("resets", sum(resets.values()), "at", len(resets), "cams; more than once:", {c: n for c, n in resets.items() if n > 1})
    per = defaultdict(Counter)
    for t, s, line in events:
        per[t[:5]]["profile" if s == "describe-new" else "reset" if s == "reference-missing" else line.split(":")[0][-30:]] += 1
    print({k: dict(v) for k, v in per.items()})
    json.dump(events, open(SIM / "events.json", "w"), indent=0)


if __name__ == "__main__":
    main()
