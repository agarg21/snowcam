"""Snow-stake inches without an API (owner 12-05: "let's train a stake model").

A stake is a measurement: snow covers a ruler on a board that does not move. For each frame, take a
vertical profile of the ruler strip (the cam's board region from snowcam/stake_rois.yaml, widened to
the full frame height below its top): per row band, mean brightness, texture (std), saturation and
vertical edge strength. Subtract the cam's clean-board profile (median of its frames Sonnet read as
0 in, from training days only), so each cam is compared with itself. Snow shows as bright, flat
bands covering the markings from the bottom up. A gradient-boosted model maps the difference profile
(plus the cam's own scale features) to inches.

Labels: Sonnet stake_inches on archived stake frames. Baselines: always 0, the previous Sonnet read.
Split by day. Usage: python -m lab.stake_profile DATASET --cams FILE [--test-from 2026-11-27 ...]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageFilter

ROIS = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "snowcam" / "stake_rois.yaml"))
BANDS = 48


def inches(v):
    if isinstance(v, dict):
        v = v.get("value")
    m = re.search(r"\d+(\.\d+)?", str(v)) if v is not None else None
    return float(m.group(0)) if m else None


def strip(path: Path, cam: str) -> Image.Image:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    x0, y0, x1, y1 = ROIS.get(cam, [0.35, 0.3, 0.65, 0.95])
    return im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(min(1.0, y1 + 0.08) * h)))


def profile(path: Path, cam: str) -> np.ndarray:
    """BANDS x 5 features, top to bottom: brightness, texture, saturation, vertical edges, whiteness."""
    s = strip(path, cam).resize((48, BANDS * 4))
    rgb = np.asarray(s, dtype=np.float32) / 255.0
    gray = rgb.mean(2)
    sat = rgb.max(2) - rgb.min(2)
    edges = np.abs(np.diff(np.asarray(s.convert("L").filter(ImageFilter.FIND_EDGES), dtype=np.float32) / 255.0, axis=1))
    white = ((gray > 0.72) & (sat < 0.12)).astype(np.float32)
    rows = lambda a: a.reshape(BANDS, -1, a.shape[-1] if a.ndim == 3 else a.shape[1]).mean(axis=(1, 2) if a.ndim == 3 else 1) \
        if False else np.array([a[i * 4:(i + 1) * 4].mean() for i in range(BANDS)])
    tex = np.array([gray[i * 4:(i + 1) * 4].std() for i in range(BANDS)])
    return np.stack([rows(gray), tex, rows(sat), rows(edges), rows(white)], 1)


def load(root: Path, cams: set):
    rows = []
    for cam in sorted(cams):
        for j in sorted(root.glob(f"*/{cam}/*.json")):
            d = json.loads(j.read_text())
            v = inches((d["teacher"]["fields"] or {}).get("stake_inches"))
            jpg = j.with_suffix(".jpg")
            if v is None or v > 40 or not jpg.exists():
                continue
            rows.append({"cam": cam, "ts": d.get("time_utc") or d["time_local"], "day": d["time_local"][:10], "y": v, "path": jpg})
    return rows


def features(P: np.ndarray, ref: np.ndarray) -> np.ndarray:
    d = P - ref
    white_from_bottom = np.cumprod(P[::-1, 4] > 0.5)  # contiguous white bands from the bottom up
    return np.concatenate([d.ravel(), P[:, 4], [white_from_bottom.sum(), (d[:, 1] < -0.02)[::-1].cumprod().sum(),
                                                 d[:, 0].mean(), d[:, 3].mean()]])


def report(name, pred, y):
    pred, y = np.asarray(pred, float), np.asarray(y, float)
    snow = y >= 1
    print(f"  {name:30s} MAE {np.mean(np.abs(pred - y)):4.2f} in | within 1 in {np.mean(np.abs(pred - y) <= 1):4.0%} | "
          f"0 vs snow right {np.mean((pred < 0.5) == (y < 0.5)):4.0%} | snow frames (n={snow.sum()}) MAE "
          f"{np.mean(np.abs(pred[snow] - y[snow])) if snow.any() else float('nan'):4.2f}")


def main():
    from sklearn.ensemble import HistGradientBoostingRegressor
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--cams", required=True)
    ap.add_argument("--test-from", action="append", default=[])
    a = ap.parse_args()
    rows = load(Path(a.dataset), set(Path(a.cams).read_text().split()))
    P = np.stack([profile(r["path"], r["cam"]) for r in rows])
    y = np.array([r["y"] for r in rows])
    print(f"{len(rows)} labelled frames, {len({r['cam'] for r in rows})} cams, {np.mean(y >= 1):.0%} with 1 in or more")
    for tf in a.test_from or ["2026-11-27"]:
        tr = [i for i, r in enumerate(rows) if r["day"] < tf]
        te = [i for i, r in enumerate(rows) if r["day"] >= tf]
        refs = {}
        for cam in {r["cam"] for r in rows}:
            z = [i for i in tr if rows[i]["cam"] == cam and y[i] < 0.5]
            refs[cam] = np.median(P[z], 0) if z else np.median(P[[i for i in tr if rows[i]["cam"] == cam] or [0]], 0)
        X = np.stack([features(P[i], refs[rows[i]["cam"]]) for i in range(len(rows))])
        print(f"\n## train before {tf} ({len(tr)}), test {tf}+ ({len(te)}, {np.sum(y[te] >= 1)} with snow)")
        yt = y[te]
        report("baseline: always 0", np.zeros(len(te)), yt)
        order = sorted(range(len(rows)), key=lambda i: (rows[i]["cam"], rows[i]["ts"]))
        prev, last = {}, {}
        for i in order:
            prev[i] = last.get(rows[i]["cam"], 0.0)
            last[rows[i]["cam"]] = y[i]
        report("baseline: previous Sonnet read", [prev[i] for i in te], yt)
        for depth in (3, 6):
            m = HistGradientBoostingRegressor(max_depth=depth, max_iter=300, learning_rate=0.05, l2_regularization=1.0,
                                              random_state=0).fit(X[tr], y[tr])
            pred = np.clip(m.predict(X[te]), 0, None)
            report(f"profile GBM depth {depth}", pred, yt)
            report(f"profile GBM depth {depth}, rounded", np.round(pred * 2) / 2, yt)
        by_cam = defaultdict(list)
        for k, i in enumerate(te):
            by_cam[rows[i]["cam"]].append((abs(pred[k] - y[i]), abs(prev[i] - y[i])))
        worst = sorted(by_cam.items(), key=lambda kv: -np.mean([e for e, _ in kv[1]]))[:6]
        print("  worst cams (model MAE vs previous-read MAE): " + ", ".join(
            f"{c} {np.mean([e for e, _ in v]):.1f}/{np.mean([p for _, p in v]):.1f}" for c, v in worst))


if __name__ == "__main__":
    main()
