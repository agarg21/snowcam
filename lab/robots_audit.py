"""Does any host we read close its door in robots.txt? One request per host, no frames, no model calls.

python -m lab.robots_audit   (part of the weekly review, QUEUE S7; first run 12-21: 35 hosts, none closed)
Known: Alta's image bucket answers 403 for robots.txt, its reply for any file that is not there ("AccessDenied"); its images are open.

Written after api.weather.gov turned out to say "Disallow: /" (data request SC5): cam hosts were checked when added, data hosts never."""
from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlparse

from snowcam import weather
from snowcam.config import load_registry
from snowcam.ytscan import robots_ok


def urls(reg) -> dict[str, set[str]]:
    out = defaultdict(set)
    for cam in reg.cams:
        for u in (cam.source_url, cam.cam_page if cam.follow else None) if cam.usable else ():
            if u and u.startswith("http"):
                out[urlparse(u).netloc].add(u)
    for u in (weather.PAGE_URL, weather.ND_URL, weather.OBS_URL.split("{")[0] + "x.tif"):
        out[urlparse(u).netloc].add(u)
    return out


if __name__ == "__main__":
    reg = load_registry()
    hosts = urls(reg)
    ua = reg.defaults.get("user_agent", weather.UA)
    for host, us in sorted(hosts.items()):
        # one URL per folder is enough: rules are written per path
        bad = {why for u in {u.rsplit("/", 1)[0]: u for u in us}.values() for ok, why in [robots_ok(u, ua)] if not ok}
        if bad:
            print(f"{host}: {len(us)} addresses, {', '.join(sorted(bad))}")
    print(f"{len(hosts)} hosts asked")
