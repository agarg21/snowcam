# Cam inventory re-scan (2026-12-22, QUEUE S6)

Same method and scripts as `../cam-inventory-2026-11-27` (symlinked): robots.txt with our own agent,
headless render of each resort's cam page, two fetches of each still candidate 5 min apart.
Targets: every resort of the 11-15..12-06 scans not in `registry.yaml`, less the 15 that refused us
(robots.txt or a server refusal) or are registered under another name. Resorts change cam vendors as the
season opens, so a re-scan can find stills that were player-only in late November. Results go to the
private agarg21/snowcam-lab release `scan-cam-inventory-2026-12-22`. Nothing is added to the registry
from this scan without its own entry in QUEUE S6.
