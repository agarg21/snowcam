"""Can a small model read the snow stakes instead of Sonnet? (owner 12-01)

Labels: Sonnet's stake_inches on archived stake frames (full size). Each frame's board region
(snowcam/stake_rois.yaml; whole frame when a cam has none) is embedded with the student's frozen
encoders (CLIP B/32 + DINOv2-small), whole and as 4 horizontal bands top to bottom so the snow
line's height is visible to a linear model, plus the difference from the cam's mean. Models: ridge
regression on inches and a zero / not-zero classifier. Baselines: always 0, the cam's previous
labelled value (persistence), the cam's median. Split by day.

Usage: python -m lab.stake_student DATASET_DIR --cams FILE [--test-from 2026-11-27] [--cache EMB.npz]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from snowcam.student import load_backbone

ROIS = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "snowcam" / "stake_rois.yaml"))
BACKBONES = ["open_clip:ViT-B-32-quickgelu:openai", "timm:vit_small_patch14_reg4_dinov2.lvd142m"]


def inches(v):
    if isinstance(v, dict):
        v = v.get("value")
    if v is None:
        return None
    m = re.search(r"\d+(\.\d+)?", str(v))
    return float(m.group(0)) if m else None


def crops(path: Path, cam: str):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    r = ROIS.get(cam)
    if r:
        x0, y0, x1, y1 = r if isinstance(r, list) else (r.get("roi") or r.get("box"))
        im = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    w, h = im.size
    bands = [im.crop((0, k * h // 4, w, (k + 1) * h // 4)) for k in range(4)]
    return [im] + bands


def load(root: Path, cams: set):
    rows = []
    for cam in sorted(cams):
        for j in sorted(root.glob(f"*/{cam}/*.json")):
            d = json.loads(j.read_text())
            v = inches((d["teacher"]["fields"] or {}).get("stake_inches"))
            jpg = j.with_suffix(".jpg")
            if v is None or not jpg.exists() or v > 60:
                continue
            rows.append({"cam": cam, "key": str(j.relative_to(root))[:-5], "ts": d["time_utc"] if "time_utc" in d else d["time_local"],
                         "day": d["time_local"][:10], "y": v, "path": jpg})
    return rows


def embed(rows, cache: Path | None):
    if cache and cache.exists():
        z = np.load(cache, allow_pickle=True)
        have = dict(zip(z["keys"], z["emb"]))
        if all(r["key"] in have for r in rows):
            return np.stack([have[r["key"]] for r in rows])
    import torch
    encs = [load_backbone(b) for b in BACKBONES]
    out = []
    with torch.no_grad():
        for k, r in enumerate(rows):
            cs = crops(r["path"], r["cam"])
            vec = []
            for encode, prep in encs:
                e = encode(torch.stack([prep(c) for c in cs]))
                e = (e / e.norm(dim=-1, keepdim=True)).numpy().astype(np.float32)
                vec.append(e.reshape(-1))
            out.append(np.concatenate(vec))
            if k % 100 == 0:
                print(f"embedded {k}/{len(rows)}", flush=True)
    E = np.stack(out)
    if cache:
        np.savez(cache, keys=np.array([r["key"] for r in rows]), emb=E)
    return E


def report(name, pred, y):
    pred, y = np.asarray(pred, float), np.asarray(y, float)
    nz = y >= 1
    zacc = np.mean((pred < 0.5) == (y < 0.5))
    print(f"  {name:34s} MAE {np.mean(np.abs(pred - y)):4.2f} in | within 1 in {np.mean(np.abs(pred - y) <= 1):4.0%} | "
          f"zero vs snow right {zacc:4.0%} | on snow frames (n={nz.sum()}) MAE {np.mean(np.abs(pred[nz] - y[nz])) if nz.any() else float('nan'):4.2f}")


def main():
    from sklearn.linear_model import LogisticRegression, Ridge
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--cams", required=True)
    ap.add_argument("--test-from", action="append", default=[])
    ap.add_argument("--cache")
    a = ap.parse_args()
    rows = load(Path(a.dataset), set(Path(a.cams).read_text().split()))
    E = embed(rows, Path(a.cache) if a.cache else None)
    y = np.array([r["y"] for r in rows])
    print(f"{len(rows)} labelled stake frames, {len({r['cam'] for r in rows})} cams; "
          f"{np.mean(y < 0.5):.0%} zero, max {y.max():.0f} in")
    for tf in a.test_from or ["2026-11-27"]:
        tr = [i for i, r in enumerate(rows) if r["day"] < tf]
        te = [i for i, r in enumerate(rows) if r["day"] >= tf and r["cam"] in {rows[j]["cam"] for j in tr}]
        by_cam = defaultdict(list)
        for i in tr:
            by_cam[rows[i]["cam"]].append(i)
        cm = {c: E[ix].mean(0) for c, ix in by_cam.items()}
        z = np.zeros(E.shape[1], dtype=E.dtype)
        X = np.stack([np.concatenate([E[i], E[i] - cm[rows[i]["cam"]] if rows[i]["cam"] in cm else z])
                      for i in range(len(rows))])
        print(f"\n## train before {tf} ({len(tr)}), test {tf}+ ({len(te)} frames, {np.sum(y[te] >= 1)} with snow)")
        yt = y[te]
        report("baseline: always 0", np.zeros(len(te)), yt)
        med = {c: np.median(y[ix]) for c, ix in by_cam.items()}
        report("baseline: cam median", [med[rows[i]["cam"]] for i in te], yt)
        order = sorted(range(len(rows)), key=lambda i: (rows[i]["cam"], rows[i]["ts"]))
        prev, last = {}, {}
        for i in order:
            prev[i] = last.get(rows[i]["cam"], 0.0)
            last[rows[i]["cam"]] = y[i]
        report("baseline: previous Sonnet read", [prev[i] for i in te], yt)
        for alpha in (1.0, 10.0):
            rg = Ridge(alpha=alpha).fit(X[tr], y[tr])
            report(f"ridge a={alpha}", np.clip(rg.predict(X[te]), 0, None), yt)
        clf = LogisticRegression(max_iter=4000, C=1.0, class_weight="balanced").fit(X[tr], (y[tr] >= 0.5).astype(int))
        pz = clf.predict_proba(X[te])[:, 1]
        snow_tr = [i for i in tr if y[i] >= 0.5]
        rg = Ridge(alpha=10.0).fit(X[snow_tr], y[snow_tr])
        two = np.where(pz >= 0.5, np.clip(rg.predict(X[te]), 0.5, None), 0.0)
        report("zero gate + ridge on snow frames", two, yt)
        for q in (0.8, 0.9):
            sure = (pz >= q) | (pz <= 1 - q)
            print(f"    sure at {q}: {sure.mean():.0%} of frames; on those MAE {np.mean(np.abs(two[sure] - yt[sure])):.2f}, "
                  f"zero vs snow right {np.mean((two[sure] < 0.5) == (yt[sure] < 0.5)):.0%}")


if __name__ == "__main__":
    main()
