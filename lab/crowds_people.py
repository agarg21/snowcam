"""Crowds from counting people (queue S1, 12-21): YOLOX-s (Apache 2.0, CPU, about 1 s a frame) on the frame and its four overlapping
quarters, its counts read together with the student v5's own crowd scores by a small logistic model. No model calls.

  python -m lab.crowds_people count DAYS_DIR YOLOX.onnx OUT.json EYE.json [EYE2.json ..]
  python -m lab.crowds_people fit   DAYS_DIR V5.npz COUNTS.json CANDIDATE.json EYE.json [EYE2.json ..]
  python -m lab.crowds_people test  DAYS_DIR V5.npz COUNTS.json CANDIDATE.json NEW_EYE.json

DAYS_DIR holds the lab's daily archives as dd.zip. YOLOX.onnx: github.com/Megvii-BaseDetection/YOLOX releases 0.1.1rc0, yolox_s.onnx.
The candidate was frozen on 12-21 on the eye labels of 12-17 and 12-21, to be judged on frames of 12-26..12-28 it has never seen."""
from __future__ import annotations

import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np

from lab.student_crowds_v6 import load, score, softmax

FLOOR = (.7, .7, .7)
V5_FLOOR = (.9, .7, .7)


def detector(model: str):
    import cv2
    import onnxruntime as ort
    se = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    name = se.get_inputs()[0].name
    grid, stride = [], []
    for s in (8, 16, 32):
        n = 640 // s
        y, x = np.mgrid[:n, :n]
        grid.append(np.stack([x, y], -1).reshape(-1, 2))
        stride.append(np.full((n * n, 1), s))
    grid, stride = np.concatenate(grid), np.concatenate(stride)

    def one(im):
        h, w = im.shape[:2]
        r = 640 / max(h, w)
        q = cv2.resize(im, (round(w * r), round(h * r)), interpolation=cv2.INTER_CUBIC)
        pad = np.full((640, 640, 3), 114, np.uint8)
        pad[:q.shape[0], :q.shape[1]] = q
        o = se.run(None, {name: pad.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        xy, wh, conf = (o[:, :2] + grid) * stride, np.exp(o[:, 2:4]) * stride, o[:, 4] * o[:, 5]  # class 0 = person
        k = conf > .05
        return np.concatenate([xy - wh / 2, wh], 1)[k] / r, conf[k]

    def people(im):
        """(confidence of each person found, height of each as a share of the frame)"""
        h, w = im.shape[:2]
        b, c = one(im)
        B, C = [b], [c]
        for y in (0, .45):
            for x in (0, .45):
                x0, y0 = int(x * w), int(y * h)
                b, c = one(im[y0:y0 + int(.55 * h), x0:x0 + int(.55 * w)])
                B.append(b + [x0, y0, 0, 0])
                C.append(c)
        B, C = np.concatenate(B), np.concatenate(C)
        k = np.array(cv2.dnn.NMSBoxes(B.tolist(), C.tolist(), .05, .5)).reshape(-1).astype(int) if len(B) else np.array([], int)
        return C[k], B[k][:, 3] / h
    return people


def count(days: Path, model: str, out: str, eyes: list[str]) -> None:
    import cv2
    people, zips, rows = detector(model), {}, []
    for e in eyes:
        for f in json.load(open(e))["frames"]:
            t = datetime.fromisoformat(f["ts"])
            if t.day not in zips:
                z = zipfile.ZipFile(days / f"{t:%d}.zip")
                zips[t.day] = z, {tuple(n.split("/")[-2:]): n for n in z.namelist() if n.endswith(".jpg")}
            z, names = zips[t.day]
            if n := names.get((f["cam"], f"{t:%Y-%m-%dT%H%M%S}Z.jpg")):
                c, h = people(cv2.imdecode(np.frombuffer(z.read(n), np.uint8), 1))
                rows.append({"cam": f["cam"], "ts": f["ts"], "c": np.round(c.astype(float), 3).tolist(), "hgt": np.round(h.astype(float), 3).tolist()})
    json.dump(rows, open(out, "w"))
    print(len(rows), "frames counted")


def features(p: dict, v5) -> np.ndarray:
    c, h = np.array(p["c"]), np.array(p["hgt"])
    n = [(c >= t).sum() for t in (.1, .3, .5)] + [c.sum(), ((c >= .2) & (h < .06)).sum(), ((c >= .2) & (h >= .12)).sum()]
    return np.concatenate([np.log1p(np.array(n, float)), (v5 - v5.mean()) / 2])


def rows_with_counts(days, v5, counts, eyes):
    P = {(p["cam"], p["ts"]): p for p in json.load(open(counts))}
    rows = [r for r in load(days, v5, eyes) if (r["cam"], r["ts"]) in P]
    for r in rows:
        r["f"] = features(P[r["cam"], r["ts"]], r["v5"])
    return rows


def fit(rows) -> dict:
    from sklearn.linear_model import LogisticRegression
    A = np.stack([r["f"] for r in rows])
    mu, sd = A.mean(0), A.std(0)
    XYW = [((r["f"] - mu) / sd, k, r["y"][k]) for r in rows for k in range(3) if r["y"][k] > 0]  # "between" counts half for each side
    X, Y, W = zip(*XYW)
    m = LogisticRegression(C=3, max_iter=3000).fit(X, Y, sample_weight=W)
    return {"mu": mu.tolist(), "sd": sd.tolist(), "coef": m.coef_.tolist(), "b": m.intercept_.tolist()}


def predict(m: dict, rows) -> np.ndarray:
    return softmax((np.stack([r["f"] for r in rows]) - m["mu"]) / m["sd"] @ np.array(m["coef"]).T + m["b"])


if __name__ == "__main__":
    what, days = sys.argv[1], Path(sys.argv[2])
    if what == "count":
        count(days, sys.argv[3], sys.argv[4], sys.argv[5:])
    else:
        v5, counts, cand, eyes = Path(sys.argv[3]), sys.argv[4], sys.argv[5], sys.argv[6:]
        rows = rows_with_counts(days, v5, counts, eyes)
        if what == "fit":
            json.dump(fit(rows), open(cand, "w"))
            cams = sorted({r["cam"] for r in rows})
            P = np.zeros((len(rows), 3))
            for seed in range(5):
                fold = {c: i % 8 for i, c in enumerate(np.random.default_rng(seed).permutation(cams))}
                for k in range(8):
                    i = [j for j, r in enumerate(rows) if fold[r["cam"]] == k]
                    P[i] += predict(fit([r for r in rows if fold[r["cam"]] != k]), [rows[j] for j in i]) / 5
        else:
            P = predict(json.load(open(cand)), rows)
        score("v5 as shown", rows, softmax(np.stack([r["v5"] for r in rows])), V5_FLOOR)
        score("people + v5" + (", cams held out" if what == "fit" else ""), rows, P, FLOOR)
