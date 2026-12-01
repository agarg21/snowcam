"""Snow-line height on a snow stake (S0b, 12-01), used by the stake gate in shadow mode.

The board region (stake_rois.yaml) is cut to grey and turned into a vertical-gradient map (ruler
ticks and digits are horizontal edges; snow is smooth). A cam's clean reference is the median map of
its daylight frames Sonnet read as 0 in. The ruler's columns are the reference's most textured
window; ruler rows are those with reference texture. Each ruler row's texture is divided by the
reference's (both normalised by the top ruler rows, to cancel lighting), and the snow line is the run
of smooth ruler rows from the bottom ruler row up, as a fraction of the ruler (0 = bare).

Lab (lab/stake_line.py, 808 archived Sonnet stake reads, 20 cams, refs from days before 11-24, gate
tested 11-24 to 11-30, first read of each day always read): skipping a read when the line height is
within 0.02 of the previous Sonnet read's skips 47% of reads with 6.8% of skips 1 in+ off (all cams)
and 48% / 5.3% on the 9 cams where the line tracks Sonnet (rho >= 0.75); the board-match change gate
skipped 30% at 9.2%. Shadow only.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = (64, 128)  # w, h


def grad_map(path: str | Path, roi) -> np.ndarray | None:
    """Vertical-gradient map of the board region; None at night (too dark to see ticks)."""
    im = Image.open(path).convert("L")
    w, h = im.size
    if not roi:
        return None
    x0, y0, x1, y1 = roi
    g = np.asarray(im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).resize(SIZE, Image.BILINEAR),
                   dtype=np.float32)
    if g.mean() < 35:  # night
        return None
    return np.abs(np.diff(g, axis=0))  # (h-1, w): horizontal edges


def geometry(ref: np.ndarray, win: int = 12):
    col = ref.mean(0)
    s = np.convolve(col, np.ones(win) / win, mode="valid")
    c0 = int(np.argmax(s))
    rows = ref[:, c0:c0 + win].mean(1)
    rows_s = np.convolve(rows, np.ones(5) / 5, mode="same")
    ruler = rows_s > 0.5 * np.median(rows_s[: len(rows_s) // 2])
    idx = np.where(ruler)[0]
    bottom = int(idx.max()) if len(idx) else len(rows) - 1
    top = int(idx.min()) if len(idx) else 0
    return c0, win, top, bottom


THR = 0.45
LINE_DELTA = 0.02  # lab 12-01: skip threshold on line height vs the previous read


def height(gm: np.ndarray, ref: np.ndarray, geo, thr: float = THR) -> float:
    c0, win, top, bottom = geo
    e = gm[:, c0:c0 + win].mean(1)
    r = ref[:, c0:c0 + win].mean(1)
    band = max(4, (bottom - top) // 6)
    norm_e = e[top:top + band].mean() + 1e-3
    norm_r = r[top:top + band].mean() + 1e-3
    ratio = (np.convolve(e, np.ones(3) / 3, mode="same") / norm_e) / (np.convolve(r, np.ones(3) / 3, mode="same") / norm_r + 1e-3)
    k = 0
    miss = 0
    for row in range(bottom, top, -1):
        if ratio[row] < thr:
            k = bottom - row + 1
            miss = 0
        else:
            miss += 1
            if miss > 2:
                break
    return k / max(1, bottom - top)
