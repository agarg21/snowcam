"""Is a reader's "no new snow" right on days NOAA's analysis has a little snow (under 1 in.)? (12-19, no model calls)

Usage: python lab/no_new_snow_conf.py <snowcam.db with snow_obs backfilled over 11-28..12-04>
Student v3 (out of sample) and Haiku against Sonnet's checks, by inches, confidence and half of the period. An analysis is used from
2.5 h after its end. "can't tell" is left out of the share and shown apart.
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
sys.path.insert(0, ".")
from snowcam import cli, verify, weather

con = sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
role = {c.id: (c.role, c.resort_id) for c in cli.load_registry().cams}
inch = lambda x: "0 none" if x < .05 else "1 under 0.25" if x < .25 else "2 under 0.5" if x < .5 else "3 under 1" if x < 1 else "4 1 in.+"
CT = "can't tell"
C, D = defaultdict(Counter), defaultdict(set)
for r in con.execute("select r.cam, r.ts, r.fields, v.fields vf, p.fields pf, p.sure ps from verifications v join readings r on r.id=v.reading_id "
                     "left join student_preds p on p.reading_id=r.id and p.version like 'v3%' where r.ts>='2026-11-28' and "
                     "r.model like 'claude-haiku%' and v.model like '%sonnet%' and v.phase!='spot'").fetchall():
    ro, rs = role.get(r["cam"], (None, None))
    t = datetime.fromisoformat(r["ts"])
    if ro not in ("trail", "summit", "base") or not (o := weather.observed(con, rs, t - timedelta(hours=2.5))):
        continue
    g = (json.loads(r["vf"]).get("fresh_snow") or {}).get("value")
    g = "none" if g == "none" else CT if g in (None, "unknown") else "new"
    h, p = json.loads(r["fields"]).get("fresh_snow") or {}, json.loads(r["pf"] or "{}").get("fresh_snow") or {}
    reads = [("haiku", h)] if (h.get("conf") or 0) >= verify.MIN_CONF else []
    if p and json.loads(r["ps"])["fresh_snow"]:
        reads.append(("student", p))
    for who, x in reads:
        if x.get("value") == "none":
            cut = 0.95 if who == "student" else 0.75
            k = (who, inch(o[0]), f"conf {'under' if x['conf'] < cut else 'at least'} {cut}", "to 11-30" if r["ts"] < "2026-12-01" else "from 12-01")
            C[k][g] += 1; D[k].add((rs, t.date()))
for k, c in sorted(C.items()):
    n = c["new"] + c["none"]
    print(f"{' | '.join(k):62s} new {c['new']:4d} of {n:4d} {c['new'] / max(n, 1):5.0%}  can't tell {c[CT]:4d}  {len(D[k])} resort-days")
