"""What do Haiku calls buy on trail/summit frames where the student is sure of everything but visibility? (12-19, no model calls)

Usage: python lab/visibility_calls.py <snowcam.db>
Haiku reads 11-27..12-04 with a student answer (v3, scored out of sample) and a Sonnet check of the first-100, late or storm kind,
at calm resorts or in hours with no forecast snow near. Both readers scored by verify.compare, the live rule.
"""
import json, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime
sys.path.insert(0, ".")
import time_machine
from snowcam import cli, describe, student, verify, weather

con = sqlite3.connect(sys.argv[1]); con.row_factory = sqlite3.Row
reg = cli.load_registry(); describe.apply(reg, con)
role = {c.id: (c.role, c.resort_id) for c in reg.cams}
n, acc, both = Counter(), defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0, 0])
for r in con.execute("select r.*, p.fields pf, p.sure ps, v.phase, v.fields vf, v.model vm from readings r join student_preds p on p.reading_id=r.id "
                     "left join verifications v on v.reading_id=r.id where r.model like 'claude-haiku%' and p.version like 'v3%'").fetchall():
    ro, rs = role.get(r["cam"], (None, None))
    if ro not in ("trail", "summit"):
        continue
    t = datetime.fromisoformat(r["ts"])
    with time_machine.travel(t, tick=False):
        where = "calm" if weather.snowy(con, rs) is False else "dry hour" if weather.snow_near(con, rs, t) is False else None
    if not where:
        continue
    pf, ps, h = json.loads(r["pf"]), json.loads(r["ps"]), json.loads(r["fields"])
    if student.solo_fields(pf, ps):
        n[where, "student alone today"] += 1
        continue
    rest = {f: v for f, v in pf.items() if f != "visibility"}
    s = student.solo_fields(rest, ps)
    if ps.get("visibility") and pf["visibility"]["value"] != "poor" or s is None:
        n[where, "another field unsure"] += 1
        continue
    lean = pf["visibility"]["value"]  # what the student leans to on the field it is not sure of
    where = f"{where}, leans {lean}"
    n[where, "only visibility missing"] += 1
    if not r["vf"] or "sonnet" not in (r["vm"] or "") or r["phase"] == "spot":
        continue
    g, ph = json.loads(r["vf"]), "storm" if r["phase"].startswith("storm") else "random"
    cs, ch = verify.compare(s, g), verify.compare(h, g)
    for who, c in (("student", cs), ("haiku", ch)):
        for f, ok in c.items():
            if isinstance(ok, bool) and f in student.SOLO_VALUE:
                acc[ph, where, f, who][0] += ok
                acc[ph, where, f, who][1] += 1
    for f in cs:
        if isinstance(cs[f], bool) and isinstance(ch.get(f), bool):
            b = both[ph, where, f]; b[0] += cs[f]; b[1] += ch[f]; b[2] += 1
for k, v in sorted(n.items()):
    print(v, *k)
print("\nkind    where                  field        student        haiku          same frames (student right, haiku right, n)")
for ph, w, f in sorted({k[:3] for k in acc}):
    (a, b), (c, d) = acc[ph, w, f, "student"], acc[ph, w, f, "haiku"]
    print(f"{ph:7s} {w:22s} {f:12s} {f'{a}/{b} {a/b:.1%}' if b else '-':14s} {f'{c}/{d} {c/d:.1%}' if d else '-':14s} {both.get((ph, w, f), '')}")
