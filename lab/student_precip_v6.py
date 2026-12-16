"""Falling-snow head refit for student v6 (queue S1(b), 12-16): v5 calls fog and low cloud "snowing". Adds the blind
eye labels, forecast-dry frames v5 leaned "snowing" on as "none", and the Nov 15-26 archive to the confident labels, then
compares with v5's own head on eye labels from later days (no head saw them) and on Sonnet checks of held-out days.

Embeddings are read from the archive's .emb.npz files and, for Nov 15-26, from p*.npz (keys; a = CLIP, b = DINOv2).
Usage: python -m lab.student_precip_v6 DATASET_DIR OLD_EMB_DIR DB EYE.json [EYE2.json ..] --v5 models/student-v5.npz
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from lab import student_v5
from lab.student_train import lab, train_label

F = "precip_now"
EYE_TRAIN_TO = "2026-12-10"  # --eye-to overrides


def load_embs(ds: Path, old: Path) -> dict:
    out = {}
    for p in sorted(old.glob("p?.npz")):
        z = np.load(p)
        for k, a, b in zip(z["key"].tolist(), z["a"], z["b"]):
            out[k] = np.concatenate([a, b]).astype(np.float16)
    for p in ds.rglob("*.emb.npz"):
        z = np.load(p, allow_pickle=True)
        if [str(s).split(":")[0] for s in z["backbones"]] == ["open_clip", "timm"]:
            out[str(p.relative_to(ds))[:-len(".emb.npz")]] = np.concatenate([z["enc0"], z["enc1"]]).astype(np.float16)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("old"); ap.add_argument("db"); ap.add_argument("eye", nargs="+")
    ap.add_argument("--v5", default="models/student-v5.npz")
    ap.add_argument("--eye-to", default=EYE_TRAIN_TO, help="last day of eye labels used to fit; later days are the test")
    a = ap.parse_args()
    globals()["EYE_TRAIN_TO"] = a.eye_to
    ds = Path(a.dataset)
    E = load_embs(ds, Path(a.old))
    print(len(E), "frames with both encoders")
    student_v5.DB.update(student_v5.db_labels(a.db))
    rows = student_v5.rows_for(ds, sorted(E))
    eye = {}
    for p in a.eye:
        d = json.loads(Path(p).read_text())
        eye.update({x["frame"]: x["value"] for x in (d["labels"] if isinstance(d, dict) else d)})
    con = sqlite3.connect(a.db)
    pop = {(r, h[:13]): p for r, h, p in con.execute("select resort, hour, pop from weather_hours")}
    dry = set()
    for cam, ts, f in con.execute("select p.cam, p.ts, p.fields from student_preds p join readings r on r.id=p.reading_id "
                                  "where r.model like 'student-%'"):
        v = json.loads(f).get(F) or {}
        if v.get("value") == "snow":
            t = datetime.fromisoformat(ts)
            dry.add((cam, t.strftime("%Y-%m-%dT%H%M%SZ"), t))
    dry_keys = set()
    res = {r["key"].split("/")[1]: r["key"].split("/")[0] for r in rows}
    for cam, stem, t in dry:
        rid = res.get(cam)
        ps = [pop.get((rid, (t + timedelta(hours=k)).isoformat()[:13])) for k in range(-2, 3)]
        if rid and all(p is not None and p <= 10 for p in ps):
            dry_keys.add(f"{rid}/{cam}/{stem}")
    z5 = np.load(a.v5, allow_pickle=True)
    n0 = z5["enc0_global_mean"].shape[0]
    cams5 = [str(c) for c in z5["cams"]]
    mean5 = {c: np.concatenate([x, y]) for c, x, y in zip(cams5, z5["enc0_cam_means"], z5["enc1_cam_means"])}
    glob5 = np.concatenate([z5["enc0_global_mean"], z5["enc1_global_mean"]])

    def X(keys):  # v5's layout and cam means, so only the head differs
        e = np.stack([E[k] for k in keys]).astype(np.float32)
        d = e - np.stack([mean5.get(k.split("/")[1], glob5) for k in keys])
        return np.concatenate([e[:, :n0], d[:, :n0], e[:, n0:], d[:, n0:]], 1)

    classes5 = [str(c) for c in z5[f"{F}_classes"]]

    def p5(Xm):
        s = Xm @ z5[f"{F}_coef"].T + z5[f"{F}_intercept"]
        P = np.exp(s - s.max(1, keepdims=True)); P /= P.sum(1, keepdims=True)
        return P[:, classes5.index("snow")]

    def psnow(m, Xm):
        return m.predict_proba(Xm)[:, list(m.classes_).index("snow")]

    def rep(name, p, y):
        y = np.array(y) == "snow"
        cells = []
        for rec in (0.5, 0.7, 0.8):  # false "snowing" at the cut-off that keeps this share of real snow
            t = np.sort(p[y])[::-1][int(np.ceil(rec * y.sum())) - 1]
            cells.append(f"{int(((p >= t) & ~y).sum())} false at {rec:.0%}")
        hi = p >= 0.9
        return f"  {name:34s} AUC {roc_auc_score(y, p):.3f} | " + ", ".join(cells) + f" | at 0.90: {int((hi & y).sum())}/{int((hi & ~y).sum())}"

    by = {r["key"]: r for r in rows}
    eye_te = [k for k, v in eye.items() if v and k in E and k.split("/")[2][:10] > EYE_TRAIN_TO]
    eye_tr = [k for k, v in eye.items() if v and k in E and k.split("/")[2][:10] <= EYE_TRAIN_TO]
    print(f"eye labels: train {len(eye_tr)}, test {len(eye_te)} ({sum(eye[k] == 'snow' for k in eye_te)} snow); dry leans {len(dry_keys)}")

    def trainset(to, w_eye, w_dry, old=True, since="0"):
        k1 = [r["key"] for r in rows if r["day"] <= to and train_label(r, F) is not None and (old or r["day"] >= "2026-11-27")
              and r["key"] not in eye]
        y = [train_label(by[k], F) for k in k1]; w = [1.0] * len(k1)
        if w_eye:
            k1 += eye_tr; y += [eye[k] for k in eye_tr]; w += [w_eye] * len(eye_tr)
        if w_dry:
            kd = [k for k in sorted(dry_keys) if k in E and k not in eye and k.split("/")[2][:10] <= EYE_TRAIN_TO]
            k1 += kd; y += ["none"] * len(kd); w += [w_dry] * len(kd)
        return k1, y, w

    Xe = X(eye_te); ye = [eye[k] for k in eye_te]
    print("\n## eye labels after", EYE_TRAIN_TO, "(v5 picked these frames, so v5 is at a disadvantage here)")
    print(rep("v5", p5(Xe), ye))
    fits = {}
    for name, to, we, wd, old in (("labels 11-27+, no eye", "2026-12-03", 0, 0, False), ("labels 11-15+, no eye", "2026-12-03", 0, 0, True),
                                  ("11-27+, eye x5, dry", "2026-12-03", 5, 1, False), ("11-15+, eye x5, dry", "2026-12-03", 5, 1, True),
                                  ("11-15+, eye x20, dry", "2026-12-03", 20, 1, True), ("11-15+, eye x5", "2026-12-03", 5, 0, True)):
        for C in (1.0, 0.1):
            k, y, w = trainset(to, we, wd, old)
            m = LogisticRegression(max_iter=2000, C=C).fit(X(k), y, sample_weight=w)
            fits[(name, C)] = p = psnow(m, Xe)
            print(rep(f"{name} C={C} ({len(k)})", p, ye), flush=True)
            for mix in (0.5,):
                print(rep("    averaged with v5", mix * p + (1 - mix) * p5(Xe), ye), flush=True)

    print("\n## Sonnet checks 12-01..12-03, heads fit to 11-30 (random + storm)")
    te = [r["key"] for r in rows if "2026-12-01" <= r["day"] <= "2026-12-03" and r["phase"] in ("initial", "storm") and lab(r["sonnet"], F)]
    yt = [lab(by[k]["sonnet"], F) for k in te]
    Xt = X(te)
    print(f"{len(te)} frames, {yt.count('snow')} snow; v5 itself saw these days (in-sample)")
    print(rep("v5 (in-sample)", p5(Xt), yt))
    for name, we, wd, old in (("11-27+", 0, 0, False), ("11-15+", 0, 0, True), ("11-15+, eye x5, dry", 5, 1, True)):
        k, y, w = trainset("2026-11-30", we, wd, old)
        m = LogisticRegression(max_iter=2000).fit(X(k), y, sample_weight=w)
        print(rep(f"{name} ({len(k)})", psnow(m, Xt), yt), flush=True)


if __name__ == "__main__":
    main()
