"""Student v4 (queue S0d step 2): retrain the student with the Sonnet labels in the database (random,
late, spot and snow-day "storm" checks), which the day archives don't carry for 11-27+ (checks are
batched and land after the archive is written), and compare it with v3 and Haiku on held-out days.

Data: archive embeddings (lab/student_embs_from_archive.py) + archive JSON (cam, day, Haiku read) +
`verifications` from snowcam.db, joined by reading_id. Recipe as v3 (lab/student_train.py): per field one
logistic regression on [embedding, embedding - cam mean]; snow cover and snowmaking read DINOv2, the
rest CLIP; snow cover trains on Sonnet labels only; "sure" threshold from the last two training days.
Snow-day checks get --storm-weight (they are the hard cases v3 missed: visibility, falling snow).

Test (days >= --test-from): each reader against Sonnet on the same frames, split into random checks
(initial + late) and snow-day checks; v3 = its logged shadow answer (student_preds) for the same reading.

Result 12-03 (all 11-15..12-01 days, 9125 Sonnet labels incl. 396 snow-day, storm weight 2): no gain over v3.
Held out 12-01+ (random / snow-day): cover 97/98 vs v3 98/100, snowmaking 96/95 vs 98/95, visibility 89/83 vs 88/82,
fresh-snow snow cases 10/17 vs v3 12 vs Haiku 13; 12-02+: visibility 92/82 vs 88/71, others equal. The linear probe on
frozen embeddings has saturated; more labels of the same kind do not close the snow-day gap. Not exported.
Old-day embeddings: snowcam-lab branch emb-old (tgz), so a rerun needs no embedding.

Usage: python -m lab.student_v4 DB --data DS_NEW --data DS_OLD --clip EMB_NEW/clip --clip EMB_OLD/clip
         --dino EMB_NEW/dino --dino EMB_OLD/dino --test-from 2026-12-02 [--export models/student-v4.npz --version v4-2026-12-03]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from lab.student_train import FIELDS, SCALE, SONNET_ONLY

ENC = {"clip": "open_clip_ViT-B-32-quickgelu_openai", "dino": "timm_vit_small_patch14_reg4_dinov2.lvd142m"}
SPEC = {"clip": "open_clip:ViT-B-32-quickgelu:openai", "dino": "timm:vit_small_patch14_reg4_dinov2.lvd142m"}
USE = {"snow_cover": "dino", "snowmaking": "dino"}  # others: clip (v3 choice)
RANDOM = ("initial", "late")
STORM = ("storm", "storm-hard")


def lab(fields, f):
    v = (fields or {}).get(f)
    if not isinstance(v, dict) or (v.get("conf") or 0) < 0.6:
        return None
    return SCALE[f].get(v.get("value"))


def load_emb(dirs: list[Path]):
    """key -> vector, from chunk-*.npz in each dir (later dirs fill keys the earlier lack)."""
    out = {}
    for d in dirs:
        for c in sorted(d.glob("chunk-*.npz")):
            z = np.load(c, allow_pickle=True)
            for k, e in zip(z["key"].tolist(), z["emb"]):
                out.setdefault(k, e.astype(np.float32))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--data", action="append", required=True, help="DATASET_DIR (archive JSON); repeat")
    ap.add_argument("--clip", action="append", required=True, help="CLIP chunk dir; repeat")
    ap.add_argument("--dino", action="append", required=True, help="DINOv2 chunk dir; repeat")
    ap.add_argument("--version", default="v4")
    ap.add_argument("--test-from", default="2026-12-02")
    ap.add_argument("--target", type=float, default=0.95)
    ap.add_argument("--storm-weight", type=float, default=2.0)
    ap.add_argument("--export")
    ap.add_argument("--out")
    a = ap.parse_args()
    embs = {"clip": load_emb([Path(d) for d in a.clip]), "dino": load_emb([Path(d) for d in a.dino])}
    keys = sorted(embs["clip"])  # every frame has CLIP; DINOv2 may cover only labelled old frames
    con = sqlite3.connect(a.db); con.row_factory = sqlite3.Row
    ver = defaultdict(list)
    for v in con.execute("select reading_id, phase, fields from verifications where model like 'claude-sonnet%'"):
        ver[v["reading_id"]].append((v["phase"], json.loads(v["fields"] or "{}")))
    v3 = {}
    for p in con.execute("select reading_id, fields, sure from student_preds where version like 'v3%'"):
        v3[p["reading_id"]] = (json.loads(p["fields"]), json.loads(p["sure"]))
    rows = []
    for k in keys:
        src = next(Path(d) / f"{k}.json" for d in a.data if (Path(d) / f"{k}.json").exists())
        j = json.loads(src.read_text())
        if j.get("role") == "stake":
            continue
        rid = j.get("reading_id")
        t = j.get("teacher") or {}
        student_read = str(t.get("model") or "").startswith("student-")
        vs = list(ver.get(rid, []))
        chk = j.get("check") or {}  # pre-11-27 archives carry their initial check inline
        if "sonnet" in (chk.get("model") or "") and not vs:
            vs = [(chk.get("phase") or "spot", chk.get("fields") or {})]
        rows.append({"key": k, "cam": j["cam"], "day": j["time_local"][:10], "rid": rid,
                     "first": {} if student_read else t.get("fields") or {},
                     "rand": next((f for ph, f in vs if ph in RANDOM), None),
                     "storm": next((f for ph, f in vs if ph in STORM), None),
                     "any": next((f for ph, f in vs if ph in STORM), None) or (vs[0][1] if vs else None)})
    train = [r for r in rows if r["day"] < a.test_from]
    test = [r for r in rows if r["day"] >= a.test_from]
    days = sorted({r["day"] for r in train})
    val_days = set(days[-2:])
    n_lab = sum(r["any"] is not None for r in train)
    n_storm = sum(r["storm"] is not None for r in train)
    print(f"train {len(train)} frames {days[0]}..{days[-1]} ({n_lab} with Sonnet, {n_storm} snow-day); test {len(test)} from {a.test_from}")
    def means(rs, n):
        by = defaultdict(list)
        for r in rs:
            if r["key"] in embs[n]:
                by[r["cam"]].append(embs[n][r["key"]])
        return {c: np.mean(v, 0) for c, v in by.items()}, np.mean([embs[n][r["key"]] for r in rs if r["key"] in embs[n]], 0)

    cam_mean = {n: means(train, n) for n in ENC}

    def X(rs, n, cm=None):
        cm, g = cm or cam_mean[n]
        return np.stack([np.concatenate([embs[n][r["key"]], embs[n][r["key"]] - cm.get(r["cam"], g)]) for r in rs])

    has = lambda r, n: r["key"] in embs[n]

    def tl(r, f):
        y = lab(r["any"], f)
        return y if (y is not None or f in SONNET_ONLY) else lab(r["first"], f)

    def w(rs):
        return np.array([a.storm_weight if r["storm"] is not None else 1.0 for r in rs])

    out, heads = {}, {}
    print("field        set     n  | v4     v3     Haiku | v4 sure (share)  v3 sure (share) | snow cases v4/v3/Haiku")
    for f in FIELDS:
        n = USE.get(f, "clip")
        tr = [r for r in train if tl(r, f) is not None and has(r, n)]
        if len({tl(r, f) for r in tr}) < 2:
            continue
        fit = [r for r in tr if r["day"] not in val_days]; val = [r for r in tr if r["day"] in val_days]
        m0 = LogisticRegression(max_iter=3000).fit(X(fit, n), [tl(r, f) for r in fit], sample_weight=w(fit))
        pv = m0.predict_proba(X(val, n)); conf = pv.max(1); ok = m0.classes_[pv.argmax(1)] == np.array([tl(r, f) for r in val])
        thr = next((float(t) for t in np.arange(0.5, 0.995, 0.01) if (conf >= t).sum() >= 20 and ok[conf >= t].mean() >= a.target), 0.99)
        m = LogisticRegression(max_iter=3000).fit(X(tr, n), [tl(r, f) for r in tr], sample_weight=w(tr))
        heads[f] = (n, m, thr)
        test_f = [r for r in test if has(r, n)]
        P = m.predict_proba(X(test_f, n)) if test_f else np.zeros((0, 2))
        pred, pc = m.classes_[P.argmax(1)] if len(P) else [], P.max(1) if len(P) else []
        out[f] = {"train_labels": len(tr), "threshold": round(thr, 2)}
        for name, gk in (("random", "rand"), ("storm", "storm")):
            s4 = s3 = h = nn = g4 = g4n = g3 = g3n = pos = p4 = p3 = ph = 0
            for p, c, r in zip(pred, pc, test_f):
                gold = lab(r[gk], f); hv = lab(r["first"], f); v3r = v3.get(r["rid"])
                v3v = SCALE[f].get((v3r[0].get(f) or {}).get("value"), (v3r[0].get(f) or {}).get("value")) if v3r else None
                if gold is None or hv is None or v3v is None:
                    continue
                nn += 1; s4 += p == gold; s3 += v3v == gold; h += hv == gold
                if c >= thr: g4n += 1; g4 += p == gold
                if v3r[1].get(f): g3n += 1; g3 += v3v == gold
                if f in ("fresh_snow", "precip_now") and gold != "none":
                    pos += 1; p4 += p == gold; p3 += v3v == gold; ph += hv == gold
            if nn:
                snow = f"{p4}/{p3}/{ph} of {pos}" if f in ("fresh_snow", "precip_now") else ""
                print(f"{f:12s} {name:6s} {nn:4d}  | {s4/nn:5.0%}  {s3/nn:5.0%}  {h/nn:5.0%} | "
                      f"{g4}/{g4n} ({g4n/nn:.0%})  {g3}/{g3n} ({g3n/nn:.0%}) | {snow}")
                out[f][name] = {"n": nn, "v4": s4, "v3": s3, "haiku": h, "v4_sure": [g4, g4n], "v3_sure": [g3, g3n], "snow": [p4, p3, ph, pos]}
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=1))
    if a.export:
        # production model: heads refit on every labelled day, thresholds as above (lab/student_export.py format)
        cams = sorted({r["cam"] for r in rows})
        names = list(ENC)
        save = {"version": np.array(a.version), "encoders": np.array(names), "cams": np.array(cams)}
        full_means = {}
        for i, n in enumerate(names):
            cm, g = means(rows, n)
            full_means[n] = (cm, g)
            save[f"enc{i}_backbone"] = np.array(SPEC[n])
            save[f"enc{i}_cam_means"] = np.stack([cm.get(c, g) for c in cams]).astype(np.float32)
            save[f"enc{i}_global_mean"] = g.astype(np.float32)
        fields = []
        for f, (n, _, thr) in heads.items():
            tr = [r for r in rows if tl(r, f) is not None and has(r, n)]
            m = LogisticRegression(max_iter=3000).fit(X(tr, n, full_means[n]), [tl(r, f) for r in tr], sample_weight=w(tr))
            save[f"{f}_encoder"] = np.array(names.index(n))
            save[f"{f}_coef"] = m.coef_.astype(np.float32)
            save[f"{f}_intercept"] = m.intercept_.astype(np.float32)
            save[f"{f}_classes"] = np.array(m.classes_)
            save[f"{f}_threshold"] = np.array(thr)
            fields.append(f)
            print(f"export {f}: {n}, {len(tr)} labels, sure at p >= {thr:.2f}")
        save["fields"] = np.array(fields)
        Path(a.export).parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(a.export, **save)
        print(f"wrote {a.export} ({Path(a.export).stat().st_size / 1e6:.2f} MB), {len(cams)} cams")


if __name__ == "__main__":
    main()
