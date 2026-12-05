"""S0f pilot: snow-stake inches from a calibrated ruler, no API (owner 12-05: "let's train a stake model").

Each pilot cam's ruler was calibrated by eye once from a clean daylight frame (snowcam/stake_calib.yaml):
the ruler's x range and the pixel rows of the lowest and highest numbered marks, at 1280x720. Per frame:

1. Align: find the shift (within +-SEARCH px) that best matches the frame's upper ruler (marks that snow
   rarely reaches) to the clean reference. If the best match is weak, the cam moved or the view is
   blocked (fog, snow on the lens): no estimate.
2. Per inch band from the bottom, compare the frame with the reference: a band is covered when its
   markings are gone (NCC with the reference band low) and it is no darker than the clean band.
3. Depth = the number of contiguous covered bands from the bottom (each band is one inch).

Scored against Sonnet's stake_inches on every labelled archived frame of the pilot cams, next to the
"repeat the previous Sonnet read" baseline. Ship only at 85%+ within 1 in and never worse than the
previous read on snow frames (QUEUE S0f).

Usage: python -m lab.stake_ruler DATASET_DIR [--dump]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

CALIB = yaml.safe_load(open(Path(__file__).resolve().parents[1] / "snowcam" / "stake_calib.yaml"))
SEARCH = 90


def inches(v):
    from lab.stake_profile import inches as _in
    return _in(v)


def gray(path: Path) -> np.ndarray:
    im = Image.open(path).convert("L")
    if im.size != (1280, 720):
        im = im.resize((1280, 720), Image.BILINEAR)
    return np.asarray(im, dtype=np.float32)


def ncc(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


class Ruler:
    def __init__(self, cam: str, ref: np.ndarray):
        c = CALIB[cam]
        self.x0, self.x1 = c["x"]
        (m_lo, y_lo), (m_hi, y_hi) = c["marks"]
        self.ppi = (y_lo - y_hi) / (m_hi - m_lo)  # pixels per inch
        self.y0 = y_lo + m_lo * self.ppi  # row of 0 in
        self.top = m_hi
        self.ref = ref
        self.anchor = c.get("anchor", [m_hi - 8, m_hi])  # inch range used for alignment
        self.head = c.get("head", 2.5)  # inches above the top mark included in the alignment template
        self.pad = c.get("pad", 40)
        self.header_only = c.get("header_only", False)
        self.scales = np.arange(*c.get("scales", [0.80, 1.21, 0.02]))  # px either side of the ruler included in the alignment template

    def rows(self, k: int):
        """Rows of the band from k-1 to k inches (k=1 is the lowest)."""
        return int(round(self.y0 - k * self.ppi)), int(round(self.y0 - (k - 1) * self.ppi))

    def align(self, g: np.ndarray):
        """Best scale and shift of the frame's upper ruler vs the reference (cams zoom and re-aim a little).
        Returns (score, warped frame in reference coordinates)."""
        import cv2
        # The marks repeat every inch, so the template also takes the ruler's top end and the board around it
        # (unique); otherwise the best match can land a whole number of inches off.
        a, b = self.anchor
        r0 = max(0, int(self.rows(b)[0] - self.ppi * self.head))
        _, r1 = self.rows(a + 1)
        if self.header_only:  # the head alone: no repeating marks at all
            r1 = int(self.rows(b)[1])
        pad = self.pad
        x0, x1 = self.x0 - pad, self.x1 + pad
        tmpl = self.ref[r0:r1, x0:x1]
        best = (-1.0, 1.0, 0, 0)
        for s in self.scales:
            gs = cv2.resize(g, None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA)
            ya, yb = max(0, r0 - SEARCH), min(gs.shape[0], r1 + SEARCH)
            xa, xb = max(0, x0 - SEARCH), min(gs.shape[1], x1 + SEARCH)
            win = gs[ya:yb, xa:xb]
            if win.shape[0] < tmpl.shape[0] or win.shape[1] < tmpl.shape[1]:
                continue
            res = cv2.matchTemplate(win, tmpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx > best[0]:
                best = (float(mx), float(s), xa + loc[0] - x0, ya + loc[1] - r0)
        score, s, dx, dy = best
        gs = cv2.resize(g, None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA)
        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        warped = cv2.warpAffine(gs, M, (1280, 720), borderMode=cv2.BORDER_REPLICATE)
        return score, s, dx, dy, warped

    def bands(self, w: np.ndarray, n: int | None = None):
        out = []
        for k in range(1, (n or self.top) + 1):
            r0, r1 = self.rows(k)
            f = w[r0:r1, self.x0:self.x1]
            ref = self.ref[r0:r1, self.x0:self.x1]
            out.append((ncc(f, ref), float(f.std() / max(ref.std(), 1e-3)), float(f.mean() - ref.mean())))
        return out


def depth(bands, ncc_t: float, tex_t: float) -> float:
    d = 0
    for s, tex, dmean in bands:
        if s < ncc_t and tex < tex_t and dmean > -25:
            d += 1
        else:
            break
    return float(d)


def load(root: Path, cam: str):
    rows = []
    for j in sorted(root.glob(f"*/{cam}/*.json")):
        d = json.loads(j.read_text())
        v = inches((d["teacher"]["fields"] or {}).get("stake_inches"))
        jpg = j.with_suffix(".jpg")
        if v is None or v > 40 or not jpg.exists():
            continue
        rows.append({"cam": cam, "ts": d.get("time_utc") or d["time_local"], "day": d["time_local"][:10], "y": v, "path": jpg})
    return sorted(rows, key=lambda r: r["ts"])


def summary(name, pred, y, skip=None):
    pred, y = np.asarray(pred, float), np.asarray(y, float)
    ok = ~np.isnan(pred)
    snow = (y >= 1) & ok
    print(f"  {name:34s} n {ok.sum():3d}/{len(y):3d} | within 1 in {np.mean(np.abs(pred[ok] - y[ok]) <= 1):4.0%} | "
          f"MAE {np.mean(np.abs(pred[ok] - y[ok])):4.2f} | snow frames n={snow.sum()} within 1 in "
          f"{np.mean(np.abs(pred[snow] - y[snow]) <= 1) if snow.any() else float('nan'):4.0%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args()
    root = Path(a.dataset)
    grid = [(n, t) for n in (0.3, 0.4, 0.5, 0.6) for t in (0.5, 0.65, 0.8)]
    allres = {g: ([], []) for g in grid}
    allprev = ([], [])
    for cam, c in CALIB.items():
        rows = load(root, cam)
        ref = gray(root / c["reference"])
        R = Ruler(cam, ref)
        feats, keep = [], []
        for r in rows:
            g = gray(r["path"])
            s, sc, dx, dy, w = R.align(g)
            feats.append((s, f"{sc:.2f}", f"{dx},{dy}", R.bands(w) if s >= c.get("min_align", 0.5) else None))
        prev, last = [], 0.0
        for r in rows:
            prev.append(last)
            last = r["y"]
        y = [r["y"] for r in rows]
        print(f"\n## {cam}: {len(rows)} labelled frames, {sum(v >= 1 for v in y)} with 1 in+, "
              f"{sum(f[3] is None for f in feats)} not aligned (moved/blocked)")
        summary("previous Sonnet read", prev, y)
        allprev[0].extend(prev); allprev[1].extend(y)
        for g in grid:
            p = [depth(f[3], *g) if f[3] is not None else np.nan for f in feats]
            summary(f"ruler ncc<{g[0]} tex<{g[1]}", p, y)
            allres[g][0].extend(p); allres[g][1].extend(y)
        if a.dump:
            for r, f in zip(rows, feats):
                print(f"   {r['ts'][:16]} y={r['y']:4.1f} align={f[0]:.2f} x{f[1]} ({f[2]}) "
                      + ("" if f[3] is None else " ".join(f"{s:.2f}/{t:.2f}" for s, t, _ in f[3][:8])))
    print("\n## all pilot cams")
    summary("previous Sonnet read", *allprev)
    for g in grid:
        summary(f"ruler ncc<{g[0]} tex<{g[1]}", *allres[g])


if __name__ == "__main__":
    main()
