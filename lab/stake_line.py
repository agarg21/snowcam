"""Snow-line stake reader (S0b, 12-01): read stake_inches from where the ruler's texture stops.

Per cam, no learned embeddings. The board region (snowcam/stake_rois.yaml) is cut to grey, resized,
and turned into a vertical-gradient map (ruler ticks and digits are horizontal edges; snow is smooth).
Training frames Sonnet read as 0 in give the cam's clean reference: its median gradient map. The
ruler's columns are the reference's most textured window; ruler rows are those with reference
texture. For a frame, each ruler row's texture is divided by the reference's (both normalised by the
top ruler rows, which snow rarely reaches, to cancel lighting). The snow line is the height of the
run of "smooth" ruler rows from the bottom ruler row up. A per-cam isotonic fit maps that height to
Sonnet's inches on training days; tested on later days against "previous Sonnet read".

Usage: python -m lab.stake_line DATASET_DIR --cams FILE [--test-from 2026-11-27] [--thr 0.45]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from lab.stake_student import ROIS, load, report
from snowcam.stakeline import geometry, grad_map, height

def isotonic(xs, ys):
    from sklearn.isotonic import IsotonicRegression
    return IsotonicRegression(out_of_bounds="clip", y_min=0).fit(xs, ys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--cams", required=True)
    ap.add_argument("--test-from", action="append", default=[])
    ap.add_argument("--thr", type=float, default=0.45)
    a = ap.parse_args()
    rows = load(Path(a.dataset), set(Path(a.cams).read_text().split()))
    gms = [grad_map(r["path"], ROIS.get(r["cam"])) for r in rows]
    keep = [i for i, g in enumerate(gms) if g is not None]
    rows = [rows[i] for i in keep]
    gms = [gms[i] for i in keep]
    y = np.array([r["y"] for r in rows])
    print(f"{len(rows)} daylight labelled stake frames, {len({r['cam'] for r in rows})} cams")
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["cam"], rows[i]["ts"]))
    prev, last = {}, {}
    for i in order:
        prev[i] = last.get(rows[i]["cam"], 0.0)
        last[rows[i]["cam"]] = y[i]
    for tf in a.test_from or ["2026-11-27"]:
        tr = [i for i, r in enumerate(rows) if r["day"] < tf]
        by_cam = defaultdict(list)
        for i in tr:
            by_cam[rows[i]["cam"]].append(i)
        models, per_cam = {}, {}
        for cam, ix in by_cam.items():
            zeros = [i for i in ix if y[i] < 0.5]
            if len(zeros) < 3 or len(ix) < 8:
                continue
            ref = np.median(np.stack([gms[i] for i in zeros]), 0)
            geo = geometry(ref)
            hs = [height(gms[i], ref, geo, a.thr) for i in ix]
            models[cam] = (ref, geo, isotonic(hs, y[ix]))
        te = [i for i, r in enumerate(rows) if r["day"] >= tf and r["cam"] in models]
        pred = []
        for i in te:
            ref, geo, iso = models[rows[i]["cam"]]
            pred.append(float(iso.predict([height(gms[i], ref, geo, a.thr)])[0]))
        pred = np.array(pred)
        yt = y[te]
        print(f"\n## train before {tf}: {len(models)} cams modelled; test {tf}+ {len(te)} frames, {np.sum(yt >= 1)} with snow")
        report("baseline: always 0", np.zeros(len(te)), yt)
        report("baseline: previous Sonnet read", [prev[i] for i in te], yt)
        report(f"snow line (thr {a.thr})", pred, yt)
        for k, i in enumerate(te):
            per_cam.setdefault(rows[i]["cam"], []).append((abs(pred[k] - yt[k]), abs(prev[i] - yt[k])))
        for cam, v in sorted(per_cam.items()):
            v = np.array(v)
            print(f"    {cam:32s} n={len(v):3d} line MAE {v[:, 0].mean():4.2f}  prev MAE {v[:, 1].mean():4.2f}")
        gate(rows, gms, y, tf, a.thr)


def gate(rows, gms, y, tf, thr):
    """Change gate on line height: refs from days before tf; on tf+ skip a read when its line height is
    within d of the last read's (anchor); the first read of each local day is always read."""
    by_cam = defaultdict(list)
    for i, r in enumerate(rows):
        by_cam[r["cam"]].append(i)
    H = {}
    for cam, ix in by_cam.items():
        zeros = [i for i in ix if rows[i]["day"] < tf and y[i] < 0.5]
        if len(zeros) < 3:
            continue
        ref = np.median(np.stack([gms[i] for i in zeros]), 0)
        geo = geometry(ref)
        for i in ix:
            H[i] = height(gms[i], ref, geo, thr)
    snowing = {}
    for i, r in enumerate(rows):
        f = (json.loads(Path(r["path"]).with_suffix(".json").read_text()).get("teacher") or {}).get("fields") or {}
        pn = f.get("precip_now")
        snowing[i] = (pn.get("value") if isinstance(pn, dict) else pn) == "snow"
    print(f"  line gate on {tf}+ (first read of each day always read; never after a read that saw snow falling):")
    for d in (0.02, 0.04, 0.06):
        n = sk = wrong = gain = 0
        for cam, ix in by_cam.items():
            anchor = day = None
            for i in sorted((i for i in ix if i in H and rows[i]["day"] >= tf), key=lambda i: rows[i]["ts"]):
                n += 1
                if anchor is None or rows[i]["day"] != day or abs(H[i] - H[anchor]) >= d or snowing[anchor]:
                    anchor, day = i, rows[i]["day"]
                    continue
                sk += 1
                dy = y[i] - y[anchor]
                wrong += abs(dy) >= 1
                gain += dy >= 1
        print(f"    d={d}: {n} reads, {sk} skipped ({sk / max(1, n):.0%}), {wrong} of those 1 in+ off "
              f"({wrong / max(1, sk):.1%}), {gain} missed gains")


if __name__ == "__main__":
    main()
