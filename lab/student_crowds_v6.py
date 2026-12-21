"""Crowds head for student v6 (queue S1, 12-21): v5's own crowd scores plus a small correction learned from the blind eye labels
(12-17 and 12-21). v5 leaves crowds blank on about 3 in 10 midday passes of a busy weekend; its weak calls are too often wrong to show.

Correction: class scores = a * v5 scores + W x + b, W held near zero (ridge), "between" labels count half for each side.
Embeddings come from the daily archives (.emb.npz beside each frame). No model calls.
Usage: python -m lab.student_crowds_v6 DAYS_DIR(dd.zip) MODEL.npz EYE.json [EYE2.json ..]
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

CL = ["busy", "normal", "quiet"]
SOFT = {"q": (0, 0, 1), "n": (0, 1, 0), "b": (1, 0, 0), "qn": (0, .5, .5), "nb": (.5, .5, 0)}


def load(days: Path, model: Path, eyes: list[str]):
    z = np.load(model, allow_pickle=True)
    assert [str(c) for c in z["base_busyness_classes"]] == CL
    idx = {str(c): i for i, c in enumerate(z["cams"])}
    zips, rows, lost = {}, [], 0
    for k, e in enumerate(eyes):
        for f in json.load(open(e))["frames"]:
            if f["eye"] not in SOFT:
                continue
            t = datetime.fromisoformat(f["ts"])
            zp = zips.setdefault(t.day, zipfile.ZipFile(days / f"{t:%d}.zip"))
            if not hasattr(zp, "names"):
                zp.names = {tuple(n.split("/")[-2:]): n for n in zp.namelist() if n.endswith(".emb.npz")}
            n = zp.names.get((f["cam"], f"{t:%Y-%m-%dT%H%M%S}Z.emb.npz"))
            if not n:
                lost += 1
                continue
            m = np.load(io.BytesIO(zp.read(n)), allow_pickle=True)
            x = []
            for i in (0, 1):
                v = m[f"enc{i}"].astype(np.float32)
                mean = z[f"enc{i}_cam_means"][idx[f["cam"]]] if f["cam"] in idx else z[f"enc{i}_global_mean"]
                x += [v, v - mean]
            x = np.concatenate(x)
            rows.append(dict(f, set=k, x=x, v5=z["base_busyness_coef"] @ x + z["base_busyness_intercept"], y=np.array(SOFT[f["eye"]], float)))
    print(len(rows), "labelled frames with embeddings,", lost, "without")
    return rows


def softmax(s):
    p = np.exp(s - s.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def fit(rows, lam: float, use_x: bool = True):
    from scipy.optimize import minimize
    X, V, Y = (np.stack([r[k] for r in rows]) for k in ("x", "v5", "y"))
    # ridge on W is the same as working in the span of the training frames
    U, s, Vt = np.linalg.svd(X - X.mean(0), full_matrices=False)
    Z, mu = U * s, X.mean(0)
    k = Z.shape[1] if use_x else 0
    w = 1 / Y.sum(0)[Y.argmax(1)]
    w /= w.mean()

    def f(t):
        a, b, W = t[0], t[1:4], t[4:].reshape(k, 3)
        P = softmax(a * V + b + (Z @ W if k else 0))
        G = w[:, None] * (P - Y) / len(Y)
        loss = -(w[:, None] * Y * np.log(P + 1e-12)).sum() / len(Y) + lam * (W ** 2).sum() + 1e-3 * (b ** 2).sum()
        return loss, np.concatenate([[(G * V).sum()], G.sum(0) + 2e-3 * b, (Z.T @ G + 2 * lam * W).ravel() if k else []])
    r = minimize(f, np.concatenate([[.5], np.zeros(3 + 3 * k)]), jac=True, method="L-BFGS-B", options={"maxiter": 500})
    a, b, W = r.x[0], r.x[1:4], Vt.T @ r.x[4:].reshape(k, 3) if k else np.zeros((X.shape[1], 3))
    return lambda q: softmax(a * np.stack([r["v5"] for r in q]) + b + (np.stack([r["x"] for r in q]) - mu) @ W)


def score(name, rows, P, floors):
    """Shown = the top class is over its floor. A clear label must match; a "between" label is right with either side."""
    out = []
    for c, cl in enumerate(CL):
        sh = [r for r, p in zip(rows, P) if p.argmax() == c and p[c] >= floors[c]]
        clear = [r for r in sh if r["y"].max() == 1]
        out.append(f"{cl} {sum(r['y'][c] == 1 for r in clear)}/{len(clear)} (+{sum(r['y'][c] == .5 for r in sh)} of {len(sh) - len(clear)} between)")
    n = sum(p.max() >= floors[p.argmax()] for p in P)
    print(f"{name:34s} shown {n}/{len(rows)}  " + "  ".join(out))


if __name__ == "__main__":
    rows = load(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
    V5F = (.9, .7, .7)
    v5 = lambda q: softmax(np.stack([r["v5"] for r in q]))
    last = max(r["set"] for r in rows)
    tr, te = [r for r in rows if r["set"] < last], [r for r in rows if r["set"] == last]
    cams = sorted({r["cam"] for r in rows})
    fold = {c: i % 8 for i, c in enumerate(np.random.default_rng(0).permutation(cams))}
    for what, q in (("last label set", te), ("all, cams held out", rows)):
        print("\n" + what, len(q))
        score("v5 as shown", q, v5(q), V5F)
        for lam in (None, .3, .1, .03, .01, .003):
            if q is te:
                P = fit(tr, lam or 1, lam is not None)(q)
            else:
                P = np.zeros((len(q), 3))
                for k in range(8):
                    i = [j for j, r in enumerate(q) if fold[r["cam"]] == k]
                    P[i] = fit([r for r in q if fold[r["cam"]] != k], lam or 1, lam is not None)([q[j] for j in i])
            for fl in ((.6, .6, .6), (.7, .7, .7)):
                score(f"lam {lam} floor {fl[0]}", q, P, fl)
