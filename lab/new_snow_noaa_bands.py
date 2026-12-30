"""Student "new snow" reads that no rule held, by confidence band and NOAA 24 h analysis (none <0.05 in., trace, 1 in.+), per
resort-day (12-30 17Z, no model calls). Usage: python lab/new_snow_noaa_bands.py <snowcam.db> <since ISO> [-v] [-r]
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime
sys.path.insert(0, ".")
from snowcam import config, weather
con = sqlite3.connect(sys.argv[1])
cam_res = {c.id: c.resort_id for c in config.load_registry().cams}
def obs(rid, ts, after):
    q = ("select valid, inches from snow_obs where resort=? and valid>=? order by valid limit 1" if after else
         "select valid, inches from snow_obs where resort=? and valid<? order by valid desc limit 1")
    return con.execute(q, (rid, ts)).fetchone()
B=defaultdict(list)
for cam, ts, f in con.execute("select cam, ts, fields from readings where ts>=? and model like 'student%'", (sys.argv[2],)):
    x = (json.loads(f or "{}").get("fresh_snow") or {})
    if x.get("value") not in weather.NEW_SNOW or cam not in cam_res or x.get("held"): continue
    c=x.get("conf") or 0
    rid=cam_res[cam]; t=datetime.fromisoformat(ts).astimezone(weather.timezone.utc).isoformat()
    a,b=obs(rid,t,True),obs(rid,t,False)
    if not a or not b: continue
    top=max(a[1],b[1])
    band="<0.9" if c<0.9 else ">=0.9"
    nb="none" if top<0.05 else "trace" if top<1 else "1+"
    B[band,nb].append((rid,ts[:10],cam,ts))
for k in sorted(B): print(k, len(B[k]), "reads", len({(r,d) for r,d,_,_ in B[k]}), "resort-days")
if "-v" in sys.argv:
  days=Counter((r,d) for r,d,_,_ in B["<0.9","none"])
  for k,v in sorted(days.items()): print(k,v)
if "-r" in sys.argv:
  for r,d,cam,ts in B["<0.9","none"]:
    fc=weather.snow_past(con,r,datetime.fromisoformat(ts),24)
    print(r,cam,ts[:16],fc and round(fc[0],1),fc and fc[1] is not None and round(fc[1],1))
