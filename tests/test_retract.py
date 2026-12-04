import json
from datetime import datetime, timezone

from snowcam import retract


def f(v, c=0.8):
    return {"value": v, "conf": c}


def test_tied_on_public_grade():
    rds = [("trail", {"snow_cover": f("full")}), ("trail", {"snow_cover": f("patchy")}),
           ("summit", {"snow_cover": f("unknown", 0.9)})]
    assert retract.tied(rds, "snow_cover") == {"good", "thin"}
    rds.append(("trail", {"snow_cover": f("bare")}))
    assert retract.tied(rds, "snow_cover") == set()
    assert retract.tied([("trail", {"snow_cover": f("full", 0.5)}), ("trail", {"snow_cover": f("bare")})], "snow_cover") == set()


def test_load_keeps_last_week(tmp_path, monkeypatch):
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"retracted": {"vail": {"2026-12-02T15:20:52+00:00": ["snow_cover"],
                                                    "2026-11-20T15:00:00+00:00": ["visibility"]}}}))
    monkeypatch.setattr(retract, "PATH", p)
    got = retract.load(datetime(2026, 12, 4, tzinfo=timezone.utc))
    assert got == {"vail": {"2026-12-02T15:20:52+00:00": ["snow_cover"]}}
    assert retract.load(datetime(2026, 12, 20, tzinfo=timezone.utc)) == {}
    monkeypatch.setattr(retract, "PATH", tmp_path / "missing.json")
    assert retract.load() == {}
