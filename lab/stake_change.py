"""Stake change gate (S0b, 12-01): skip the Sonnet stake read when the board looks the same as the
frame Sonnet last read, and carry that value forward.

Labels: Sonnet's stake_inches on archived stake frames (only read frames are archived). For each cam
in time order, the anchor is the last frame the gate sent to Sonnet. A frame is compared with its
anchor over the cam's board region (snowcam/stake_rois.yaml), as normalised cross-correlation of grey
levels and edges (stakegate.vec): over the whole region ("global") and per horizontal band, taking
the worst band ("band-min"), since a snow line moving by an inch changes one or two bands only.
Score >= tau: skip, predict the anchor's value. Below: call Sonnet, the frame becomes the anchor.

Errors that matter: a skipped frame whose Sonnet value differs from the carried value by 1 in or
more ("wrong"), above all when the snow grew ("missed snow"). Option --keep-morning: the first read
of each local day always calls Sonnet (daily truth).

Usage: python -m lab.stake_change DATASET_DIR --cams FILE [--bands 12] [--keep-morning]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from lab.stake_student import ROIS, inches

SIZE = (48, 96)


def norm(a):
    return (a - a.mean()) / (a.std() + 1e-6)


def feats(path: Path, roi, bands: int):
    im = Image.open(path).convert("L")
    w, h = im.size
    x0, y0, x1, y1 = roi
    c = im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).resize(SIZE, Image.BILINEAR)
    g = np.asarray(c, dtype=np.float32)
    e = np.asarray(c.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    whole = np.concatenate([norm(g).ravel(), norm(e).ravel()]) / np.sqrt(2 * g.size)
    hb = SIZE[1] // bands
    parts = []
    for k in range(bands):
        gb, eb = g[k * hb:(k + 1) * hb], e[k * hb:(k + 1) * hb]
        parts.append(np.concatenate([norm(gb).ravel(), norm(eb).ravel()]) / np.sqrt(2 * gb.size))
    return whole, np.stack(parts)


def load(root: Path, cams: set, bands: int):
    by_cam = defaultdict(list)
    for cam in sorted(cams):
        roi = ROIS.get(cam)
        if not roi:
            continue
        for j in sorted(root.glob(f"*/{cam}/*.json")):
            d = json.loads(j.read_text())
            fl = (d.get("teacher") or {}).get("fields") or {}
            v = inches(fl.get("stake_inches"))
            jpg = j.with_suffix(".jpg")
            if v is None or v > 60 or not jpg.exists():
                continue
            w, b = feats(jpg, roi, bands)
            st = fl.get("stake_inches")
            conf = st.get("conf") if isinstance(st, dict) else None
            by_cam[cam].append({"conf": conf, "pv": (d.get("teacher") or {}).get("prompt_version"), "ts": d["time_utc"], "day": d["time_local"][:10], "hour": int(d["time_local"][11:13]),
                                "y": v, "w": w, "b": b})
    for rows in by_cam.values():
        rows.sort(key=lambda r: r["ts"])
    return by_cam


def simulate(by_cam, kind: str, tau: float, keep_morning: bool):
    n = skipped = wrong = missed = real = 0
    first_day = 0
    worst = []
    for cam, rows in by_cam.items():
        anchor = None
        days = set()
        for i, r in enumerate(rows):
            n += 1
            new_day = r["day"] not in days
            days.add(r["day"])
            if anchor is not None and not (keep_morning and new_day):
                s = float(anchor["w"] @ r["w"]) if kind == "global" else float(np.min(np.sum(anchor["b"] * r["b"], axis=1)))
                if s >= tau:
                    skipped += 1
                    d = r["y"] - anchor["y"]
                    if abs(d) >= 1:
                        wrong += 1
                        worst.append((round(s, 3), cam, r["ts"], anchor["y"], r["y"]))
                    if d >= 1:
                        missed += 1
                        # real if Sonnet's next read still shows the gain (not one noisy read)
                        nxt = rows[i + 1]["y"] if i + 1 < len(rows) else r["y"]
                        real += nxt - anchor["y"] >= 1
                    continue
            first_day += new_day
            anchor = r
    return n, skipped, wrong, missed, real, sorted(worst, reverse=True)[:5]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--cams", required=True)
    ap.add_argument("--bands", type=int, default=12)
    ap.add_argument("--keep-morning", action="store_true")
    a = ap.parse_args()
    by_cam = load(Path(a.dataset), set(Path(a.cams).read_text().split()), a.bands)
    tot = sum(len(v) for v in by_cam.values())
    # Sonnet's own noise: near-identical consecutive boards (global >= 0.97) read 1 in+ apart
    nn = [(abs(r1["y"] - r0["y"]) >= 1) for rows in by_cam.values() for r0, r1 in zip(rows, rows[1:])
          if float(r0["w"] @ r1["w"]) >= 0.97]
    print(f"Sonnet self-disagreement on near-identical boards (score >= 0.97): {sum(nn)}/{len(nn)} read 1 in+ apart")
    pairs = [(r0, r1) for rows in by_cam.values() for r0, r1 in zip(rows, rows[1:])]
    same = sum(abs(r1["y"] - r0["y"]) < 1 for r0, r1 in pairs)
    print(f"{tot} labelled stake frames on {len(by_cam)} cams with a board region; consecutive reads within 1 in: "
          f"{same}/{len(pairs)} ({same / max(1, len(pairs)):.0%}) = the most a change gate could skip")
    for kind in ("global", "band-min"):
        for tau in (0.70, 0.80, 0.85, 0.90, 0.93, 0.95):
            n, sk, wr, mi, re_, worst = simulate(by_cam, kind, tau, a.keep_morning)
            print(f"{kind:8s} tau {tau:.2f}: skip {sk}/{n} ({sk / n:.0%}); wrong by 1 in+ {wr} ({wr / max(1, sk):.1%} of skips), "
                  f"missed new snow {mi} (still there next read: {re_})" + (f"; worst {worst[:3]}" if wr else ""))


if __name__ == "__main__":
    main()
