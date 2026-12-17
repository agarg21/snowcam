"""Pass 3 (12-11 17Z): the collector's bare seejh URLs have returned the same bytes since 03Z (a daylight
image all night), while the cam page requests them with ?v=<unix seconds>. Fetch each still bare and
with ?v=<now>, twice 5 min apart, and log hash, size, mean brightness and cache headers, to see whether
the bare URL is a stale cached copy. robots.txt is checked first; no other requests.

Usage: python3 probe.py probe_targets.json OUT_DIR
"""
import hashlib, io, json, sys, time, urllib.robotparser
from pathlib import Path

import requests
try:
    from PIL import Image, ImageStat
except ImportError:  # the lab-scan runner installs only requests
    Image = None

UA = "snowcam/0.1 (+https://familytripwise.com)"
t = json.load(open(sys.argv[1])); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = UA
rp = urllib.robotparser.RobotFileParser(); r = S.get(t["robots"], timeout=15)
rp.parse(r.text.splitlines() if r.status_code < 400 else [])
rows = []
for rnd in range(2):
    if rnd:
        time.sleep(300)
    for u in t["urls"]:
        for url in (u, f"{u}?v={int(time.time())}"):
            row = {"round": rnd, "url": url, "allowed": rp.can_fetch("snowcam", url)}
            if row["allowed"]:
                try:
                    g = S.get(url, timeout=25)
                    row.update(status=g.status_code, bytes=len(g.content), sha=hashlib.sha1(g.content).hexdigest()[:12],
                               headers={k: v for k, v in g.headers.items() if k.lower() in
                                        ("last-modified", "etag", "age", "cache-control", "x-cache", "cf-cache-status", "date", "expires")})
                    if Image:
                        im = Image.open(io.BytesIO(g.content)).convert("L")
                        row["mean"] = round(ImageStat.Stat(im).mean[0], 1)
                except Exception as e:
                    row["error"] = repr(e)[:200]
            rows.append(row); print(json.dumps(row))
json.dump(rows, open(out / "probe.json", "w"), indent=1)
