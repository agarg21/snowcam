"""API-off replay (12-04): what would the feed have shown on a past day if the student had been the only reader?

Replays a day's archived embeddings (snowcam-lab day release, *.emb.npz beside each read frame) through the
student model, turns each prediction into the reading API-off mode stores (student.fallback_fields; stake
reads paused), then rebuilds the feed hour by hour from the real database and from the replayed one and
compares published fields per resort. Needs no torch and makes no model calls.

  python lab/apioff_replay.py --db /tmp/s.db --zips /tmp/arc --day 2026-12-03
"""
from __future__ import annotations

import argparse
import glob
import io
import json
import shutil
import sqlite3
import sys
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from snowcam import cli, feed, student  # noqa: E402
from snowcam.config import load_registry  # noqa: E402


class NumpyStudent(student.Student):
    """Student.predict without loading the encoders (the embeddings are archived)."""

    def __init__(self, path=student.MODEL):
        z = np.load(path, allow_pickle=True)
        self.version = str(z["version"])
        self.fields = [str(f) for f in z["fields"]]
        cams = [str(c) for c in z["cams"]]
        n = len(z["encoders"])
        self.backbones = [str(z[f"enc{i}_backbone"]) for i in range(n)]
        self.means = [(dict(zip(cams, z[f"enc{i}_cam_means"])), z[f"enc{i}_global_mean"]) for i in range(n)]
        enc_of = {f: int(z[f"{f}_encoder"]) for f in self.fields}
        self.heads = {f: (enc_of[f], z[f"{f}_coef"], z[f"{f}_intercept"], [str(c) for c in z[f"{f}_classes"]],
                          float(z[f"{f}_threshold"])) for f in self.fields}


def replay_readings(zips: list[str], s: NumpyStudent) -> dict[int, tuple[str, str, str, dict | None]]:
    """reading_id -> (cam, role, ts, fallback fields or None)."""
    out = {}
    for zp in zips:
        z = zipfile.ZipFile(zp)
        names = set(z.namelist())
        for n in names:
            if not n.endswith(".json"):
                continue
            meta = json.loads(z.read(n))
            rid = meta.get("reading_id")
            emb = n[:-5] + ".emb.npz"
            if rid is None or emb not in names:
                continue
            e = np.load(io.BytesIO(z.read(emb)), allow_pickle=True)
            if [str(b) for b in e["backbones"]] != s.backbones:
                continue
            fields, sure = s.predict(meta["cam"], [e["enc0"], e["enc1"]])
            if meta.get("role") != "base":
                fields = {f: v for f, v in fields.items() if f != "base_busyness"}
            out[int(rid)] = (meta["cam"], meta.get("role"), meta["time_utc"], student.fallback_fields(fields, sure))
    return out


def build_sim_db(src: str, dst: str, day: str, rep: dict) -> Counter:
    shutil.copy(src, dst)
    con = sqlite3.connect(dst)
    lo, hi = f"{day}T00:00", (datetime.fromisoformat(day) + timedelta(days=1, hours=8)).strftime("%Y-%m-%dT%H:%M")
    rows = con.execute("select id, cam, model from readings where ts>=? and ts<?", (lo, hi)).fetchall()
    st = Counter()
    for rid, cam, model in rows:
        r = rep.get(rid)
        if r is None:
            con.execute("delete from readings where id=?", (rid,))
            st["dropped (no embedding: stake or not archived)"] += 1
        elif r[3] is None:
            con.execute("delete from readings where id=?", (rid,))
            st["student unsure on every field"] += 1
        else:
            con.execute("update readings set fields=?, model=? where id=?", (json.dumps(r[3]), "student-v5-replay", rid))
            st["replayed"] += 1
    con.commit()
    con.close()
    return st


def feed_at(db: str, reg, t: datetime) -> dict:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    iso = t.isoformat()
    for tbl in ("readings", "frames", "skips"):  # only what existed at time t
        con.execute(f"create temp view {tbl} as select * from main.{tbl} where ts<=?".replace("?", f"'{iso}'"))
    real_now = cli.now_utc
    cli.now_utc = lambda: t
    try:
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            cli.fuse_all(reg, con)
        return feed.build(reg, con, now=t)
    finally:
        cli.now_utc = real_now
        con.rollback()
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--zips", required=True)
    ap.add_argument("--day", required=True)
    ap.add_argument("--hours", default="14,16,18,20,22")
    a = ap.parse_args()
    reg = load_registry()
    s = NumpyStudent()
    rep = replay_readings(sorted(glob.glob(f"{a.zips}/*.zip")), s)
    print(f"student {s.version}: {len(rep)} archived reads replayed; "
          f"{sum(r[3] is not None for r in rep.values())} give at least one sure field")
    per_field = Counter(f for r in rep.values() if r[3] for f in r[3])
    print("sure fields stored:", dict(per_field))
    sim = a.db + ".apioff"
    print("sim db:", dict(build_sim_db(a.db, sim, a.day, rep)))
    tot = Counter()
    for h in a.hours.split(","):
        t = datetime.fromisoformat(f"{a.day}T{int(h):02d}:20:00+00:00")
        real, off = feed_at(a.db, reg, t), feed_at(sim, reg, t)
        pub = [k for k, v in real["resorts"].items() if v["publish"]]
        rf = {k: set(real["resorts"][k].get("fields") or {}) for k in pub}
        of = {k: set(off["resorts"][k].get("fields") or {}) for k in pub}
        rl = sum(bool(real["resorts"][k].get("line")) and real["resorts"][k]["status"] != "No read" for k in pub)
        ol = sum(bool(off["resorts"][k].get("line")) and off["resorts"][k]["status"] != "No read" for k in pub)
        lost = Counter(f for k in pub for f in rf[k] - of[k])
        gained = Counter(f for k in pub for f in of[k] - rf[k])
        same = sum(real["resorts"][k]["fields"][f]["value"] == off["resorts"][k]["fields"][f]["value"]
                   for k in pub for f in rf[k] & of[k])
        both = sum(len(rf[k] & of[k]) for k in pub)
        print(f"{t:%H:%MZ} published {len(pub)}: with a conditions line real {rl} / api-off {ol}; "
              f"fields real {sum(map(len, rf.values()))} / api-off {sum(map(len, of.values()))}; "
              f"same value {same}/{both}; lost {dict(lost)}; gained {dict(gained)}")
        tot.update(real=sum(map(len, rf.values())), off=sum(map(len, of.values())), same=same, both=both)
    print("total:", dict(tot))


if __name__ == "__main__":
    main()
