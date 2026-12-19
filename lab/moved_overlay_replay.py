"""Replay the moved gate on saved daylight frames with the corner-overlay rule off and on; prints the cams whose verdict changes.

Usage: python lab/moved_overlay_replay.py <work dir>  (ref/ = the data branch, art/<run>/ = unpacked frames-<run> artifacts, w/ = output; snowcam.db at /tmp/s.db)
12-19 also tried: masking the top and bottom 6% changes 1 of 11,590 frames, because ORB already ignores the outer 31 px; 10% loses 56 good fits.
"""
import glob, json, os, sqlite3, sys
sys.path.insert(0, '.')
from collections import Counter, defaultdict
from multiprocessing import Pool
import cv2, numpy as np
from PIL import Image
from snowcam import gates
S = sys.argv[1]
cv2.setNumThreads(1)
RULE = gates._outside_overlays

def verdict(v): return 'none' if v is None else 'moved' if v > gates.MOVED_FRAC else 'pass'

def one(x):
    cam, rows = x; out = []
    try: ref = Image.open(f'{S}/ref/refs/{cam}/clear.jpg').convert('RGB')
    except Exception: return out
    mp = f'{S}/ref/refs/{cam}/metrics.json'; set_at = json.load(open(mp)).get('set_at', '') if os.path.exists(mp) else ''
    for fid, ts, fails, p in rows:
        if set_at and ts < set_at: continue
        im = Image.open(p).convert('RGB')
        gates._outside_overlays = lambda a, b, s, d: np.ones(len(s), bool)
        old = gates._view_shift(im, ref)
        gates._outside_overlays = RULE
        new = gates._view_shift(im, ref)
        out.append(dict(cam=cam, id=fid, ts=ts, fails=fails, p=p, old=old, new=new, change=f'{verdict(old)}>{verdict(new)}', refit=old != new))
    return out

if __name__ == '__main__':
    con = sqlite3.connect('/tmp/s.db')
    local = {'/'.join(p.split('/')[-3:]): p for p in glob.glob(f'{S}/art/*/frames/*/*/*.jpg')}
    by = defaultdict(list)
    for i, cam, ts, g, p in con.execute("select id,cam,ts,gates,path from frames where ts>='2026-12-16T12' and path is not null"):
        k = '/'.join(p.split('/')[-3:]); g = json.loads(g or '{}'); ch = g.get('checks', {})
        if k in local and ch.get('moved') and g['metrics'].get('sun_elevation', -9) >= 3:
            by[cam].append((i, ts, [a for a, v in ch.items() if v['status'] == 'fail'], local[k]))
    with Pool() as po: res = [r for x in po.imap_unordered(one, by.items()) for r in x]
    json.dump(res, open(f'{S}/w/overlay_gate.json', 'w'))
    print(len(res), 'frames', Counter(r['change'] for r in res))
    g = defaultdict(Counter)
    for r in res:
        if r['refit']: g[r['cam']][r['change']] += 1
    for c, n in sorted(g.items(), key=lambda x: -sum(x[1].values())): print(c, dict(n), 'of', sum(r['cam'] == c for r in res))
