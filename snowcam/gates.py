"""Cheap image checks that run on every frame before any model call.

Each check returns pass / degraded / fail. Any fail means the frame publishes as
"No read" with a reason and never reaches the vision model.

Visibility follows the idea behind MIT Lincoln Lab's VEIA: compare edge strength in
the current frame with the same cam's clear-day reference. Until a cam has a
reference, absolute thresholds are used and the result is at most "degraded".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import cv2
import imagehash
import numpy as np
from astral import Observer
from astral.sun import elevation
from PIL import Image

from .config import Cam

WORK_W = 640

# Thresholds are first guesses; tune them on the labeled set.
SUN_DARK_DEG = -6.0          # below civil twilight
IR_SAT_MAX = 6.0             # mean HSV saturation below this = infrared/greyscale mode
MIN_BRIGHTNESS = 18.0        # mean V (0-255) below this = too dark even if lit
STALE_HASH_DIST = 2          # perceptual-hash distance counted as "same image"
STALE_RUN = 3                # identical frames in a row (daylight) = frozen cam
# 12-17: the hash is blind to small changes, so a live cam on an overcast slope or a snow stake looked "frozen" (clock ticking,
# chairs and skiers moving). A frozen cam repeats its frame exactly: of 456 daylight frames held as stale 12-14..12-17 with both images
# kept, 178 were byte-identical to the one before with the same edge value; the other 278 all differed, and all 63 looked at were live.
STALE_EDGE_TOL = 0.001       # relative edge difference up to which a frame with the same hash is the same image
ABS_LOW_CONTRAST = 18.0      # grey std-dev with no reference
ABS_LOW_EDGES = 6.0          # mean Sobel magnitude with no reference
REF_EDGE_FAIL = 0.35         # edge ratio vs clear-day reference
REF_EDGE_DEGRADED = 0.60
# 12-15: the mean-edge ratio also falls when bare ground in a pre-snow reference turns to smooth snow (Stevens Pass
# jupiter, Bromley, Mount Snow summit), so clear views were held as fog. Fog, a wet lens or a whiteout wipes strong
# edges out of most of the frame; a clear snowy view keeps them all over. A frame between REF_EDGE_FLOOR and REF_EDGE_FAIL
# with strong edges in at least CLEAR_TILES of its 12x8 tiles is let through as degraded, so it is read but never becomes
# a reference. The floor keeps real fog behind a near object held (Schweitzer's lift tower, 12-14: ratio 0.15-0.18).
REF_EDGE_FLOOR = 0.22
STRONG_EDGE = 100.0          # 97th percentile Sobel magnitude in a tile
CLEAR_TILES = 0.40
# 12-21: deep snow smooths a snow stake's frame down to a tenth of its bare-ground reference, so the gate held the stakes just when
# they mattered (Stevens Pass since 11-26, with up to a foot and a half on the board; White Pass at 16 in.). A stake stands close to
# the lens: its printed marks stay sharp in fog and snow. Of 70 held stake frames viewed, the 60 with a clear lens (5 cams, ruler in
# view on 58) have strong edges in 5 or more of the 96 tiles; White Pass's snowed-over lens has none (10 frames, the only blocked
# lens in the set). Such a frame is degraded: read, never a reference.
STAKE_TILES = 0.04
MOVED_FRAC = 0.06            # view shift (RANSAC fit) as a fraction of width
MOVED_MIN_INLIERS = 12       # fewer agreeing features than this: can't tell (degraded)
# 12-18: 8,870 daylight frames of 12-16..12-18 matched again (lab/moved_gate_replay.py). The shift was measured at the frame's top left corner,
# where a small roll or zoom about the middle adds up: steady views with a 4 degree roll or a 10% zoom were held all day (Alta and Mt Bachelor stakes,
# Sandia tram, Mt Hood Meadows stake). It is now measured at the centre. And "zoomed" was mostly a failed fit: many features agreeing on one point
# (scale near 0), or under 20 of them in a corner; at 12 of the 14 cams (not Jay Peak and one Canaan Valley cam, really re-aimed) such a frame was the reference's own view.
MOVED_SCALES = (0.5, 2.0)    # a fitted zoom outside this is a collapsed fit: can't tell
ZOOM_MIN_INLIERS = 20        # agreeing features needed to call a zoom change
# 12-19: a logo or weather panel burned into a corner sits still however the cam turns, and its sharp letters win the match: Cannon's summit cam
# and Mt Bachelor's Cloudchaser cam were re-aimed and still passed, matched on the logo alone. An overlay repeats pixel for pixel; scenery
# does not (light, snow). So matches in a corner where that happens are left out, unless the whole scene repeats (a frozen or very steady cam).
OVERLAY_SAME = 8.0           # mean grey difference of the 11x11 patches around a match, same spot: the same picture
OVERLAY_MIN = 8              # such matches in one corner that make it an overlay
OVERLAY_W, OVERLAY_H = 0.25, 0.30  # corner size, share of the frame
OVERLAY_ELSEWHERE = 0.25     # more of them than this outside the corners: the scene itself repeats


@dataclass
class Check:
    status: str  # pass | degraded | fail
    value: float | str | None = None
    note: str = ""


@dataclass
class GateResult:
    status: str
    checks: dict[str, Check] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)

    @property
    def reasons(self) -> list[str]:
        return [f"{k}: {c.note}" for k, c in self.checks.items() if c.status != "pass" and c.note]

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "checks": {k: {"status": c.status, "value": c.value, "note": c.note} for k, c in self.checks.items()},
            "metrics": self.metrics,
        }


def _work(im: Image.Image) -> np.ndarray:
    w, h = im.size
    scale = WORK_W / w
    small = im.resize((WORK_W, max(1, int(h * scale))))
    return cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2BGR)


def metrics(im: Image.Image) -> dict[str, float]:
    bgr = _work(im)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    return {
        "saturation": float(hsv[..., 1].mean()),
        "brightness": float(hsv[..., 2].mean()),
        "contrast": float(gray.std()),
        "sharpness": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        "edges": float(np.sqrt(gx**2 + gy**2).mean()),
    }


def strong_tiles(im: Image.Image) -> float:
    """Share of a 12x8 grid's tiles that hold strong edges (the top and bottom 6%, where captions sit, left out)."""
    gray = cv2.cvtColor(_work(im), cv2.COLOR_BGR2GRAY)
    h = gray.shape[0]
    gray = gray[int(h * 0.06):int(h * 0.94)]
    mag = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    tiles = [t for row in np.array_split(mag, 8) for t in np.array_split(row, 12, axis=1)]
    return float(np.mean([np.percentile(t, 97) > STRONG_EDGE if t.size else False for t in tiles]))


def phash(im: Image.Image) -> str:
    return str(imagehash.phash(im))


def sun_elevation(cam: Cam, when: datetime) -> float:
    return float(elevation(Observer(latitude=cam.lat, longitude=cam.lon), when))


# 12-05: Alyeska (61 N) never got a profile or reference: in December its sun peaks near 6-7 deg, under
# the fixed 10/15 deg "clear daylight" floors, so it was never read. Floors now cap at the day's peak.
LOW_SUN_MIN = 3.0
LOW_SUN_MARGIN = 2.0


def sun_peak(cam: Cam, when: datetime) -> float:
    """Highest sun elevation within 12 h either side of `when` (15-min steps)."""
    from datetime import timedelta
    return max(sun_elevation(cam, when + timedelta(minutes=15 * k)) for k in range(-48, 49))


def daylight_floor(cam: Cam, when: datetime, want: float) -> float:
    """`want` deg, or the day's sun peak less a margin where the sun never climbs that high (not below 3 deg)."""
    return max(LOW_SUN_MIN, min(want, sun_peak(cam, when) - LOW_SUN_MARGIN))


def _outside_overlays(a: np.ndarray, b: np.ndarray, src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Which matches to keep: all but those in a corner that holds a burned-in logo or panel."""
    h, w = a.shape
    keep = np.ones(len(src), bool)
    if a.shape != b.shape:
        return keep
    same = np.zeros(len(src), bool)
    for i in np.flatnonzero(np.abs(src - dst).max(axis=1) <= 1.5):
        x, y = np.rint(src[i]).astype(int)
        win = np.s_[max(0, y - 5):y + 6, max(0, x - 5):x + 6]
        same[i] = np.abs(a[win].astype(np.float32) - b[win].astype(np.float32)).mean() < OVERLAY_SAME
    if same.sum() < OVERLAY_MIN:
        return keep

    def corner(p: np.ndarray) -> np.ndarray:  # 0 = not in a corner, else 1-4
        left, right = p[:, 0] < w * OVERLAY_W, p[:, 0] > w * (1 - OVERLAY_W)
        top, low = p[:, 1] < h * OVERLAY_H, p[:, 1] > h * (1 - OVERLAY_H)
        return np.select([left & top, right & top, left & low, right & low], [1, 2, 3, 4], 0)

    cs, cd = corner(src), corner(dst)
    if (same & (cs == 0)).sum() > OVERLAY_ELSEWHERE * same.sum():
        return keep
    for c in (1, 2, 3, 4):
        if (same & (cs == c)).sum() >= OVERLAY_MIN:
            keep &= (cs != c) & (cd != c)
    return keep


def _view_shift(im: Image.Image, ref: Image.Image) -> float | None:
    """How far the view has moved from the reference, as a fraction of frame width.

    Matches ORB features with a ratio test, then fits a similarity transform with RANSAC so
    that wrong matches (new snow, low sun, people) cannot drag the estimate. The shift is the
    one at the frame's centre. Returns None when too few features agree to tell or the fit
    collapsed. A zoom change of more than 15% counts as moved. Burned-in corner logos don't count.
    """
    a = cv2.cvtColor(_work(im), cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(_work(ref), cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(1500)
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 30 or len(kb) < 30:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.8 * p[1].distance]
    if len(good) < MOVED_MIN_INLIERS:
        return None
    src = np.float32([ka[m.queryIdx].pt for m in good])
    dst = np.float32([kb[m.trainIdx].pt for m in good])
    keep = _outside_overlays(a, b, src, dst)
    src, dst = src[keep], dst[keep]
    if len(src) < MOVED_MIN_INLIERS:
        return None
    M, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0)
    if M is None or inliers is None or int(inliers.sum()) < MOVED_MIN_INLIERS:
        return None
    scale = float(np.hypot(M[0, 0], M[1, 0]))
    if not MOVED_SCALES[0] <= scale <= MOVED_SCALES[1]:
        return None
    if abs(scale - 1) > 0.15:
        return 1.0 if int(inliers.sum()) >= ZOOM_MIN_INLIERS else None
    h, w = a.shape
    cx, cy = M @ np.array([w / 2, h / 2, 1.0])
    return float(np.hypot(cx - w / 2, cy - h / 2) / w)


def run_gates(
    cam: Cam,
    im: Image.Image,
    when: datetime,
    frame_hash: str,
    recent_hashes: list[str],
    offline_hashes: list[str],
    reference: Image.Image | None = None,
    reference_metrics: dict[str, float] | None = None,
    recent_edges: list[float | None] | None = None,  # edge value per recent hash; None = unknown, the hash decides
) -> GateResult:
    m = metrics(im)
    elev = sun_elevation(cam, when)
    m["sun_elevation"] = elev
    checks: dict[str, Check] = {}
    h = imagehash.hex_to_hash(frame_hash)

    # 1. Offline placeholder
    hit = any(h - imagehash.hex_to_hash(x) <= STALE_HASH_DIST for x in offline_hashes)
    checks["offline"] = Check("fail" if hit else "pass", None, "matches a known offline placeholder" if hit else "")

    # 2. Darkness (sun position first, then the pixels)
    ir = m["saturation"] < IR_SAT_MAX
    if elev < SUN_DARK_DEG and not cam.night_ok:
        checks["dark"] = Check("fail", round(elev, 1), f"sun {elev:.0f} deg below horizon" + (", infrared mode" if ir else ""))
    elif m["brightness"] < MIN_BRIGHTNESS:
        checks["dark"] = Check("fail", round(m["brightness"], 1), "frame too dark")
    elif ir and elev >= SUN_DARK_DEG:
        checks["dark"] = Check("degraded", round(elev, 1), "greyscale/infrared frame in twilight")
    else:
        checks["dark"] = Check("pass", round(elev, 1))
    daylight = elev >= SUN_DARK_DEG

    # 3. Stale (only meaningful in daylight; night scenes barely change)
    run = 0
    for i, x in enumerate(recent_hashes):
        e = recent_edges[i] if recent_edges else None
        same = e is None or abs(m["edges"] - e) <= STALE_EDGE_TOL * max(e, 1.0)
        if same and h - imagehash.hex_to_hash(x) <= STALE_HASH_DIST:
            run += 1
        else:
            break
    stale = daylight and run >= STALE_RUN - 1
    checks["stale"] = Check("fail" if stale else "pass", run, f"identical to previous {run} frames" if stale else "")

    # 4. Visibility / blocked lens
    if reference_metrics:
        ratio = m["edges"] / max(reference_metrics.get("edges", 1e-6), 1e-6)
        m["edge_ratio"] = ratio
        stake = cam.role == "stake"
        tiles = strong_tiles(im) if (0 if stake else REF_EDGE_FLOOR) <= ratio < REF_EDGE_FAIL else 0.0
        if tiles >= (STAKE_TILES if stake else CLEAR_TILES):
            checks["visibility"] = Check("degraded", round(ratio, 2),
                                         f"smoother than the clear-day reference, but strong edges in {tiles:.0%} of the view")
        elif ratio < REF_EDGE_FAIL:
            checks["visibility"] = Check("fail", round(ratio, 2), "fog, whiteout or blocked lens (edges far below clear-day reference)")
        elif ratio < REF_EDGE_DEGRADED:
            checks["visibility"] = Check("degraded", round(ratio, 2), "reduced visibility vs clear-day reference")
        else:
            checks["visibility"] = Check("pass", round(ratio, 2))
    else:
        # 12-22: held, not degraded. A cam with no clear-day reference was read on such frames, so Saddleback's new trail cam (a
        # snow-crusted lens since it was added, never a clear frame, so never a reference) published "fog up top" on a dry, clear
        # day. Of 353 daylight frames 12-01..12-22 this low, the 348 at cams with a reference were held as fog or a blocked lens
        # 346 times; now the same frame is treated the same way with or without one (a witness against "clear", never read).
        low = m["contrast"] < ABS_LOW_CONTRAST and m["edges"] < ABS_LOW_EDGES
        checks["visibility"] = Check("fail" if low else "pass", round(m["edges"], 1),
                                     "fog, whiteout or blocked lens (low contrast and edges; no reference yet)" if low else "")

    # 5. View moved
    if reference is not None:
        shift = _view_shift(im, reference)
        if cam.pans:  # every view is a normal view of a panning cam; keep the shift for the record
            checks["moved"] = Check("pass", None if shift is None else round(shift, 3))
        elif shift is None:
            checks["moved"] = Check("degraded", None, "could not match features to reference")
        elif shift > MOVED_FRAC:
            checks["moved"] = Check("fail", round(shift, 3), "view differs from reference (moved or different preset)")
        else:
            checks["moved"] = Check("pass", round(shift, 3))

    statuses = [c.status for c in checks.values()]
    overall = "fail" if "fail" in statuses else "degraded" if "degraded" in statuses else "pass"
    return GateResult(overall, checks, {k: round(v, 3) for k, v in m.items()})
