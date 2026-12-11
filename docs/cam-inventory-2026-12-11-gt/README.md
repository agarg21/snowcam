# Grand Targhee cam re-scan (2026-12-11 01Z, health #1 playbook 4)

Grand Targhee's only registered cam (YouTube fQiA_DZT0cE, Dreamcatcher) has served one image since
2026-12-09 16:19Z. Its official cam page now also lists five seejh.com stills (Stick Of Truth, Summit,
Habitat / Colter, Teton Valley View, Plaza) that the 11-26 scan did not see. Same scripts as the 12-06
scans: robots.txt check, render, two fetches 5 min apart. Results go to the private agarg21/snowcam-lab
release `scan-cam-inventory-2026-12-11-gt`. No model calls.

Pass 1 (48688050954): the render saw only the YouTube still (frozen: same bytes 5 min apart); the seejh stills are lazy
`img[data-src]` in tabs. This folder's render.js also collects `img[data-src]` and matches seejh (pass 2).
