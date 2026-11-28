from datetime import datetime, timedelta, timezone

from snowcam import store, weather


class Reg:
    resorts = {"alta": {"name": "Alta", "lat": 40.59, "lon": -111.64}}


def test_refresh_summary_and_snowy(tmp_path, monkeypatch):
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    t = lambda h: (now + timedelta(hours=h)).isoformat()
    grid = {"properties": {
        "snowfallAmount": {"values": [{"validTime": f"{t(-6)}/PT6H", "value": 30.0},   # 3 cm in the past 6 h
                                      {"validTime": f"{t(0)}/PT12H", "value": 0.0}]},
        "quantitativePrecipitation": {"values": [{"validTime": f"{t(0)}/PT12H", "value": 2.4}]},
        "probabilityOfPrecipitation": {"values": [{"validTime": f"{t(0)}/PT1H", "value": 40}]},
        "temperature": {"values": []}}}
    calls = []

    def fake_get(url):
        calls.append(url)
        if "/points/" in url:
            return {"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/SLC/1,2"}}
        return grid

    monkeypatch.setattr(weather, "_get", fake_get)
    import sqlite3
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(Reg(), con, now)
    s = weather.summary(con, "alta", now)
    assert s["snow_past24_cm"] == 3.0 and s["snow_next24_cm"] == 0.0 and s["precip_next24_mm"] == 2.4
    assert weather.snowy(con, "alta", now) is True
    assert weather.snowy(con, "nowhere", now) is None
    n = len(calls)
    weather.refresh(Reg(), con, now + timedelta(hours=1))  # fresh: no refetch within 3 h
    assert len(calls) == n
    weather.refresh(Reg(), con, now + timedelta(hours=4))  # grid url cached: one call, not two
    assert len(calls) == n + 1
    assert weather.snowy(con, "alta", now + timedelta(hours=30)) is False


def test_duration_parsing():
    assert weather._dur_hours("PT6H") == 6 and weather._dur_hours("P1DT6H") == 30 and weather._dur_hours("P1D") == 24


def test_forecast_block_in_inches_and_never_stale(tmp_path, monkeypatch):
    import sqlite3
    now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
    t = lambda h: (now + timedelta(hours=h)).isoformat()
    grid = {"properties": {
        "snowfallAmount": {"values": [{"validTime": f"{t(0)}/PT24H", "value": 254.0},      # 10 in next 24 h
                                      {"validTime": f"{t(24)}/PT48H", "value": 127.0}]},   # 5 in after
        "quantitativePrecipitation": {"values": [{"validTime": f"{t(0)}/PT72H", "value": 30.0}]},
        "probabilityOfPrecipitation": {"values": [{"validTime": f"{t(0)}/PT24H", "value": 90}]},
        "temperature": {"values": []}}}
    monkeypatch.setattr(weather, "_get", lambda url: {"properties": {"forecastGridData": "g"}} if "/points/" in url else grid)
    con = sqlite3.connect(tmp_path / "s.db")
    weather.refresh(Reg(), con, now)
    fc = weather.forecast(con, "alta", Reg.resorts["alta"], now)
    assert fc["snow_next24_in"] == 10.0 and fc["snow_next72_in"] == 15.0 and fc["precip_chance_next24_pct"] == 90
    assert "MapClick.php?lat=40.5900&lon=-111.6400" in fc["source_url"]
    assert weather.forecast(con, "alta", Reg.resorts["alta"], now + timedelta(hours=13)) is None  # stale
