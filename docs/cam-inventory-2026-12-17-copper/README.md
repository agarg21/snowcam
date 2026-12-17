# Copper Mountain cam re-scan (2026-12-17 01Z, playbook 4/5)

`copper-copper-mountain-terrain-park` (hdrelay poster, ID from November) has answered 404 since 2026-12-09 14-15Z while
Copper's other four posters work: has the cam a new ID on the official page? Same scripts as the 12-11 scan: robots.txt
check, render, two fetches 5 min apart. Results go to the private agarg21/snowcam-lab release
`scan-cam-inventory-2026-12-17-copper`. No model calls.

Scan 1 (49948581661, robots allow): the page still embeds the same terrain-park ID, so the 404 is on the resort's side. It also
shows a sixth cam that was never registered, `img.hdrelay.com/frames/671bcfb507697ecebbaffc13/default/last.jpg`; pass 2 (lab-scan,
probe.py) checks whether it answers and changes. The view has to be looked at in daylight before it is added.
