"""Student v5 lab (owner 12-04: "see what all can we improve for our model"). The student is now the
only reader while API credits are out, so: (1) retrain the five fields on all labelled days
(Nov 15 - Dec 3, about twice v3's data) and compare with the production v3 heads on the same test
frames; (2) a new head for base-area crowds (base_busyness, published as quiet/normal/busy), which
the student could not read. Lifts running, lift lines and surface look have under 5% non-"unknown"
labels: not trainable.

Yardsticks on the test days: random Sonnet checks (phase initial) and snow-day checks (phase storm),
with Haiku's first read on the same frames for comparison.

Usage: python -m lab.student_v5 DATASET_DIR --clip DIR [DIR..] --dino DIR [DIR..] [--test-from 2026-12-01]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from lab.student_train import FIELDS, lab, train_label

V3_ENC = {"snow_cover": 1, "snowmaking": 1}  # 0 = CLIP, 1 = DINOv2 (v3's per-field choice)
THR_FLOOR = 0.70  # the student is the only reader while the API is off: never "sure" below this
BUSY = {"empty": "quiet", "light": "quiet", "quiet": "quiet", "normal": "normal", "busy": "busy", "packed": "busy"}


def load_all(dataset: Path, dirs: list[Path]):
    E, K = [], []
    seen = set()
    for d in dirs:
        for c in sorted(d.glob("chunk-*.npz")):
            z = np.load(c, allow_pickle=True)
            for k, e in zip(z["key"].tolist(), z["emb"]):
                if k not in seen:
                    seen.add(k); K.append(k); E.append(e.astype(np.float32))
    return dict(zip(K, E))


def db_labels(db: str) -> dict:
    """{(cam, frame stem): (first-read fields, check phase, Sonnet fields)} from the pipeline database,
    which has checks the archive missed (a pass archives before its batch checks come back)."""
    import sqlite3
    from datetime import datetime
    con = sqlite3.connect(db)
    out = {}
    for cam, fts, model, rf, ph, vm, vf in con.execute(
            "select r.cam, f.ts, r.model, r.fields, v.phase, v.model, v.fields from readings r join frames f on f.id=r.frame_id "
            "left join verifications v on v.reading_id=r.id"):
        stem = datetime.fromisoformat(fts).strftime("%Y-%m-%dT%H%M%SZ")
        first = {} if not str(model).startswith("claude-haiku") else json.loads(rf or "{}")
        son = vm and "sonnet" in vm
        prev = out.get((cam, stem))
        if prev and prev[2] and not son:
            continue
        out[(cam, stem)] = (first, ph if son else None, json.loads(vf or "{}") if son else None)
    return out


DB: dict = {}


def rows_for(dataset: Path, keys):
    rows = []
    for k in keys:
        p = dataset / f"{k}.json"
        if not p.exists():
            continue
        j = json.loads(p.read_text())
        if j.get("role") == "stake":
            continue
        chk = j.get("check") or {}
        son = "sonnet" in (chk.get("model") or "")
        t = j.get("teacher") or {}
        first = {} if str(t.get("model") or "").startswith("student-") else (t.get("fields") or {})
        phase, sf = (chk.get("phase"), chk.get("fields")) if son else (None, None)
        d = DB.get((j["cam"], k.rsplit("/", 1)[-1]))
        if d:
            first = d[0] or first
            if d[2] is not None:
                phase, sf = d[1], d[2]
        rows.append({"key": k, "cam": j["cam"], "day": j["time_local"][:10], "first": first, "phase": phase,
                     "sonnet": sf if phase in ("initial", "storm") else None, "sonnet_any": sf})
    return rows


def busy_lab(fields, conf_min=0.0):
    v = (fields or {}).get("base_busyness")
    if isinstance(v, dict):
        if (v.get("conf") or 0) < conf_min:
            return None
        v = v.get("value")
    return BUSY.get(str(v)) if v is not None else None


def feats(rows, embs, cm_by_enc):
    out = []
    for enc in (0, 1):
        E = np.stack([embs[enc][r["key"]] for r in rows])
        cm = cm_by_enc[enc]
        z = np.zeros(E.shape[1], dtype=np.float32)
        D = np.stack([E[i] - cm.get(r["cam"], z) if r["cam"] in cm else z for i, r in enumerate(rows)])
        out.append(np.concatenate([E, D], 1))
    return out  # [clip features, dino features]


def threshold(model, X, y, target=0.95):
    p = model.predict_proba(X)
    conf, pred = p.max(1), model.classes_[p.argmax(1)]
    ok = pred == np.array(y)
    for t in np.arange(0.5, 0.995, 0.01):
        m = conf >= t
        if m.sum() >= 20 and ok[m].mean() >= target:
            return float(t)
    return 0.99


def v3_predict(z, f, X_clip, X_dino, rows):
    """Production v3 heads, with v3's own cam means, on these frames: (pred, sure)."""
    if f"{f}_coef" not in z:
        return None
    enc = int(z[f"{f}_encoder"])
    cams = [str(c) for c in z["cams"]]
    means = dict(zip(cams, z[f"enc{enc}_cam_means"]))
    glob = z[f"enc{enc}_global_mean"]
    Xb = X_clip if enc == 0 else X_dino
    n = Xb.shape[1] // 2
    E = Xb[:, :n]
    X = np.concatenate([E, E - np.stack([means.get(r["cam"], glob) for r in rows])], 1)
    s = X @ z[f"{f}_coef"].T + z[f"{f}_intercept"]
    classes = [str(c) for c in z[f"{f}_classes"]]
    if len(classes) == 2:
        p1 = 1 / (1 + np.exp(-s[:, 0])); P = np.stack([1 - p1, p1], 1)
    else:
        P = np.exp(s - s.max(1, keepdims=True)); P /= P.sum(1, keepdims=True)
    return np.array(classes)[P.argmax(1)], P.max(1) >= float(z[f"{f}_threshold"])


def score(name, pred, sure, gold, first):
    n = len(gold)
    if not n:
        return f"{name}: no frames"
    acc = np.mean(pred == gold)
    sc = sure.mean() if sure is not None else float("nan")
    sacc = np.mean(pred[sure] == gold[sure]) if sure is not None and sure.any() else float("nan")
    hk = np.mean(first == gold) if first is not None else float("nan")
    return f"{name:10s} all {acc:5.1%} | sure on {sc:4.0%} at {sacc:5.1%} | Haiku {hk:5.1%} (n={n})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--clip", nargs="+", required=True)
    ap.add_argument("--dino", nargs="+", required=True)
    ap.add_argument("--test-from", default="2026-12-01")
    ap.add_argument("--v3", default="models/student-v3.npz")
    ap.add_argument("--db", help="pipeline database for labels the archive missed")
    ap.add_argument("--export", help="write the v5 model file trained on every day (both encoders, plus crowds)")
    a = ap.parse_args()
    if a.db:
        DB.update(db_labels(a.db))
        print(f"{len(DB)} readings from the database")
    ds = Path(a.dataset)
    embs = [load_all(ds, [Path(d) for d in a.clip]), load_all(ds, [Path(d) for d in a.dino])]
    keys = sorted(set(embs[0]) & set(embs[1]))
    rows = rows_for(ds, keys)
    if a.export:
        export(rows, embs, a.export, "v5-2026-12-04")
        return
    tr = [r for r in rows if r["day"] < a.test_from]
    te = [r for r in rows if r["day"] >= a.test_from]
    print(f"{len(rows)} frames with both encoders; train {len(tr)} (to {a.test_from}), test {len(te)}; "
          f"test Sonnet checks: random {sum(r['phase'] == 'initial' for r in te)}, storm {sum(r['phase'] == 'storm' for r in te)}")
    by_cam = [defaultdict(list), defaultdict(list)]
    for r in tr:
        for enc in (0, 1):
            by_cam[enc][r["cam"]].append(embs[enc][r["key"]])
    cm = [{c: np.mean(v, 0) for c, v in by_cam[enc].items()} for enc in (0, 1)]
    Xtr = feats(tr, embs, cm)
    Xte = feats(te, embs, cm)
    z = np.load(a.v3, allow_pickle=True)
    days = sorted({r["day"] for r in tr})
    val_days = set(days[-2:])
    for f in FIELDS:
        print(f"\n## {f}")
        idx = [i for i, r in enumerate(tr) if train_label(r, f) is not None]
        y = [train_label(tr[i], f) for i in idx]
        fit = [k for k, i in enumerate(idx) if tr[i]["day"] not in val_days]
        val = [k for k, i in enumerate(idx) if tr[i]["day"] in val_days]
        for enc_name, enc in (("v5", V3_ENC.get(f, 0)), ("v5-both", None)):
            Xf = Xtr[enc][idx] if enc is not None else np.concatenate([Xtr[0][idx], Xtr[1][idx]], 1)
            Xt = Xte[enc] if enc is not None else np.concatenate([Xte[0], Xte[1]], 1)
            m0 = LogisticRegression(max_iter=3000).fit(Xf[fit], [y[k] for k in fit])
            thr = threshold(m0, Xf[val], [y[k] for k in val])
            m = LogisticRegression(max_iter=3000).fit(Xf, y)
            P = m.predict_proba(Xt)
            pred, sure = m.classes_[P.argmax(1)], P.max(1) >= thr
            for phase in ("initial", "storm"):
                g = [i for i, r in enumerate(te) if r["phase"] == phase and lab(r["sonnet"], f) is not None]
                if not g:
                    continue
                gold = np.array([lab(te[i]["sonnet"], f) for i in g])
                first = np.array([lab(te[i]["first"], f) or "-" for i in g])
                print("  " + score(f"{enc_name} {phase[:5]}", pred[g], sure[g], gold, first))
        v3 = v3_predict(z, f, Xte[0], Xte[1], te)
        if v3:
            pred, sure = v3
            for phase in ("initial", "storm"):
                g = [i for i, r in enumerate(te) if r["phase"] == phase and lab(r["sonnet"], f) is not None]
                if g:
                    gold = np.array([lab(te[i]["sonnet"], f) for i in g])
                    first = np.array([lab(te[i]["first"], f) or "-" for i in g])
                    print("  " + score(f"v3 {phase[:5]}", pred[g], sure[g], gold, first))
    # base-area crowds
    print("\n## base_busyness (new; quiet = empty/light, normal, busy = busy/packed)")
    lab_b = lambda r: busy_lab(r["sonnet_any"]) or busy_lab(r["first"], 0.7)
    idx = [i for i, r in enumerate(tr) if lab_b(r) is not None]
    y = [lab_b(tr[i]) for i in idx]
    print(f"  train labels: { {c: y.count(c) for c in set(y)} }")
    for enc_name, enc in (("clip", 0), ("dino", 1), ("both", None)):
        Xf = Xtr[enc][idx] if enc is not None else np.concatenate([Xtr[0][idx], Xtr[1][idx]], 1)
        Xt = Xte[enc] if enc is not None else np.concatenate([Xte[0], Xte[1]], 1)
        fit = [k for k, i in enumerate(idx) if tr[i]["day"] not in val_days]
        val = [k for k, i in enumerate(idx) if tr[i]["day"] in val_days]
        for cw in (None, "balanced"):
            m0 = LogisticRegression(max_iter=3000, class_weight=cw).fit(Xf[fit], [y[k] for k in fit])
            thr = threshold(m0, Xf[val], [y[k] for k in val], 0.9)
            m = LogisticRegression(max_iter=3000, class_weight=cw).fit(Xf, y)
            P = m.predict_proba(Xt)
            pred, sure = m.classes_[P.argmax(1)], P.max(1) >= thr
            g = [i for i, r in enumerate(te) if busy_lab(te[i]["sonnet_any"]) is not None]
            gold = np.array([busy_lab(te[i]["sonnet_any"]) for i in g])
            first = np.array([busy_lab(te[i]["first"]) or "-" for i in g])
            print("  " + score(f"{enc_name}{'-bal' if cw else ''}", pred[g], sure[g], gold, first)
                  + f" | busy+normal frames {np.sum(gold != 'quiet')}: student {np.mean(pred[g][gold != 'quiet'] == gold[gold != 'quiet']) if np.any(gold != 'quiet') else float('nan'):.0%}"
                  + f", Haiku {np.mean(first[gold != 'quiet'] == gold[gold != 'quiet']) if np.any(gold != 'quiet') else float('nan'):.0%}")


def export(rows, embs, out: str, version: str):
    """Train on every day: each field on both encoders side by side (encoder -1), crowds balanced.
    Confidence thresholds from the last two days held out (heads fit on the rest), as in student_export."""
    by_cam = [defaultdict(list), defaultdict(list)]
    for r in rows:
        for enc in (0, 1):
            by_cam[enc][r["cam"]].append(embs[enc][r["key"]])
    cams = sorted(by_cam[0])
    cm = [{c: np.mean(by_cam[enc][c], 0) for c in cams} for enc in (0, 1)]
    X = np.concatenate(feats(rows, embs, cm), 1)
    days = sorted({r["day"] for r in rows})
    val_days = set(days[-2:])
    save = {"version": np.array(version), "encoders": np.array(["clip", "dino"]), "cams": np.array(cams)}
    specs = ["open_clip:ViT-B-32-quickgelu:openai", "timm:vit_small_patch14_reg4_dinov2.lvd142m"]
    for enc in (0, 1):
        save[f"enc{enc}_backbone"] = np.array(specs[enc])
        save[f"enc{enc}_cam_means"] = np.stack([cm[enc][c] for c in cams]).astype(np.float32)
        save[f"enc{enc}_global_mean"] = np.mean([embs[enc][r["key"]] for r in rows], 0).astype(np.float32)
    heads = {f: (lambda r, f=f: train_label(r, f), None, 0.95) for f in FIELDS}
    heads["base_busyness"] = (lambda r: busy_lab(r["sonnet_any"]) or busy_lab(r["first"], 0.7), "balanced", 0.90)
    fields = []
    for f, (lab_f, cw, target) in heads.items():
        idx = [i for i, r in enumerate(rows) if lab_f(r) is not None]
        y = [lab_f(rows[i]) for i in idx]
        fit = [k for k, i in enumerate(idx) if rows[i]["day"] not in val_days]
        val = [k for k, i in enumerate(idx) if rows[i]["day"] in val_days]
        m0 = LogisticRegression(max_iter=3000, class_weight=cw).fit(X[idx][fit], [y[k] for k in fit])
        thr = max(threshold(m0, X[idx][val], [y[k] for k in val], target), THR_FLOOR)
        m = LogisticRegression(max_iter=3000, class_weight=cw).fit(X[idx], y)
        save[f"{f}_encoder"] = np.array(-1)
        save[f"{f}_coef"] = m.coef_.astype(np.float32)
        save[f"{f}_intercept"] = m.intercept_.astype(np.float32)
        save[f"{f}_classes"] = np.array(m.classes_)
        save[f"{f}_threshold"] = np.array(thr)
        fields.append(f)
        print(f"export {f}: {len(idx)} labels {sorted(set(y))}, sure at p >= {thr:.2f}")
    save["fields"] = np.array(fields)
    np.savez_compressed(out, **save)
    print(f"wrote {out} ({Path(out).stat().st_size / 1e6:.1f} MB), {len(cams)} cams")


if __name__ == "__main__":
    main()
