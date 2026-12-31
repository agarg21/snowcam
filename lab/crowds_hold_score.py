"""Score the crowds hold (student.crowds_unsteady, 12-23) on blind eye labels it was not built on.

Usage: python lab/crowds_hold_score.py <snowcam.db> <labels.json> [<labels.json> ...]
For each labelled frame: the student's crowds read at that cam and time, whether the hold applied
(a sure read that changes class from the cam's previous sure read within 2.5 h; sweeping cams exempt, as live), and which value
the eye agrees with. Eye 'qn'/'nb' count as right for either side; 'x' is skipped. No network, $0.
"""
import json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from datetime import datetime, timedelta
from snowcam import student
from snowcam.fusion import BUSY3, MIN_CONF
from snowcam.config import load_registry

EYE = {"q": {"quiet"}, "n": {"normal"}, "b": {"busy"}, "qn": {"quiet", "normal"}, "nb": {"normal", "busy"}}


def main(db, *files):
    con = sqlite3.connect(db)
    reg = load_registry()
    pans = {c.id for rid in reg.resorts for c in reg.by_resort(rid) if c.pans}  # exempt in cli.py
    out = {"held": [0, 0, 0, 0], "steady": [0, 0], "rows": []}  # held: n, read right, prev right, neither
    for f in files:
        for fr in json.load(open(f))["frames"]:
            eye = EYE.get(fr.get("eye"))
            if not eye:
                continue
            row = con.execute("select fields, model from readings where cam=? and ts=? order by id desc limit 1",
                              (fr["cam"], fr["ts"])).fetchone()
            if not row or not str(row[1]).startswith("student"):
                continue
            b = (json.loads(row[0] or "{}") or {}).get("base_busyness")
            if not isinstance(b, dict) or (b.get("conf") or 0) < MIN_CONF or b.get("value") not in BUSY3:
                continue
            v = BUSY3[b["value"]]
            if fr["cam"] not in pans and student.crowds_unsteady(con, fr["cam"], fr["ts"], b):
                t = datetime.fromisoformat(fr["ts"])
                p = con.execute("select fields from readings where cam=? and ts<? and ts>=? order by ts desc limit 1",
                                (fr["cam"], fr["ts"], (t - timedelta(hours=student.STEADY_H)).isoformat())).fetchone()
                pv = BUSY3[json.loads(p[0])["base_busyness"]["value"]]
                out["held"][0] += 1
                out["held"][1] += v in eye
                out["held"][2] += pv in eye
                out["held"][3] += v not in eye and pv not in eye
                out["rows"].append((fr["cam"], fr["ts"][:16], b["value"], pv, fr["eye"]))
            else:
                out["steady"][0] += 1
                out["steady"][1] += v in eye
    h, s = out["held"], out["steady"]
    print(f"sure student reads labelled: {h[0] + s[0]}")
    print(f"steady (shown): right {s[1]} of {s[0]}")
    print(f"held (changed class): {h[0]}; held read right {h[1]}, previous value right {h[2]}, neither {h[3]}")
    for r in out["rows"]:
        print("  ", *r)


if __name__ == "__main__":
    main(*sys.argv[1:])
