import numpy as np, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, '/home/claude/snowcam')
from lab.stake_profile import load, profile, report
from sklearn.isotonic import IsotonicRegression
rows = load(Path('/home/claude/ds/frames'), set(open('/tmp/stakecams.txt').read().split()))
P = np.stack([profile(r["path"], r["cam"]) for r in rows]); y = np.array([r["y"] for r in rows])
def height(p, ref, db, dt):
    # bands from the bottom whose look changed toward snow: brighter and flatter than the clean board, or white
    snowy = ((p[:, 0] - ref[:, 0] > db) & (p[:, 1] - ref[:, 1] < dt)) | ((p[:, 4] > 0.6) & (ref[:, 4] < 0.4))
    return int(np.cumprod(snowy[::-1]).sum())
for tf in ('2026-11-27', '2026-11-23'):
    tr = [i for i, r in enumerate(rows) if r["day"] < tf]; te = [i for i, r in enumerate(rows) if r["day"] >= tf]
    refs = {}
    for cam in {r["cam"] for r in rows}:
        z = [i for i in tr if rows[i]["cam"] == cam and y[i] < 0.5]
        refs[cam] = np.median(P[z], 0) if z else None
    order = sorted(range(len(rows)), key=lambda i: (rows[i]["cam"], rows[i]["ts"])); prev, last = {}, {}
    for i in order: prev[i] = last.get(rows[i]["cam"], 0.0); last[rows[i]["cam"]] = y[i]
    print(f"\n## test {tf}+ ({len(te)})"); report("previous Sonnet read", [prev[i] for i in te], y[te])
    for db, dt in ((0.05, 0.0), (0.08, -0.01), (0.12, -0.02)):
        H = np.array([height(P[i], refs[rows[i]["cam"]], db, dt) if refs[rows[i]["cam"]] is not None else 0 for i in range(len(rows))])
        pred = np.zeros(len(te))
        for cam in {rows[i]["cam"] for i in te}:
            ti = [i for i in tr if rows[i]["cam"] == cam]
            if len(ti) < 8: continue
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0).fit(H[ti], y[ti])
            for k, i in enumerate(te):
                if rows[i]["cam"] == cam: pred[k] = iso.predict([H[i]])[0]
        report(f"snow line per cam db={db} dt={dt}", pred, y[te])
        corr = np.corrcoef(H[tr], y[tr])[0, 1]; print(f"     corr(height, inches) on train {corr:.2f}")
