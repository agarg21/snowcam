from snowcam import ytscan


def test_page_ids_finds_embeds_thumbs_and_links_once():
    html = ('<iframe src="https://www.youtube.com/embed/suRZp_SIOfk?autoplay=1"></iframe>'
            '<img src="https://i.ytimg.com/vi/ArDIIhAHwWE/maxresdefault_live.jpg">'
            '<a href="https://youtu.be/suRZp_SIOfk">x</a> youtube.com/iframe_api')
    assert ytscan.page_ids(html) == ["suRZp_SIOfk", "ArDIIhAHwWE"]


def test_compare_gone_and_new_ignore_known_retired_ids():
    out = ytscan.compare({"donner-old": "ArDIIhAHwWE"}, ["suRZp_SIOfk", "retiredAAAA"], {"ArDIIhAHwWE", "retiredAAAA"})
    assert out == {"gone": ["donner-old"], "new": ["suRZp_SIOfk"]}


def test_compare_page_without_ids_calls_nothing_gone():
    out = ytscan.compare({"a": "ArDIIhAHwWE"}, [])
    assert out["gone"] == [] and out["new"] == []


def _frozen_db(reg_cam="d", now=None):
    import json, sqlite3
    from datetime import timedelta
    con = sqlite3.connect(":memory:")
    con.execute("create table frames (cam text, ts text, gates text)")
    for h in range(1, 16):  # 3 frozen daylight frames among 12 night ones, where the stale gate says pass
        day = h in (2, 3, 4)
        g = {"checks": {"dark": {"status": "pass" if day else "fail"}, "stale": {"status": "fail" if day else "pass"}}}
        con.execute("insert into frames values (?,?,?)", (reg_cam, (now - timedelta(hours=h)).isoformat(), json.dumps(g)))
    return con


def _reg(follow=True):
    from types import SimpleNamespace as N
    u = "https://i.ytimg.com/vi/{}/maxresdefault_live.jpg".format
    cam = N(id="d", resort_id="r", usable=True, follow=follow, url=u("mkJEeiPqZfY"), stream=None, cam_page="https://x.test/cams")
    old = N(id="o", resort_id="r", usable=False, follow=False, url=u("suRZp_SIOfk"), stream=None, cam_page="https://x.test/cams")
    return N(cams=[cam, old])


def _follow(monkeypatch, html, follow=True):
    from datetime import datetime, timezone
    from types import SimpleNamespace as N
    now = datetime(2026, 12, 19, 17, tzinfo=timezone.utc)
    hits = []
    monkeypatch.setattr(ytscan, "robots_ok", lambda u, ua: (True, ""))
    monkeypatch.setattr(ytscan.requests, "get", lambda u, **k: hits.append(u) or N(status_code=200, text=html))
    con, reg = _frozen_db(now=now), _reg(follow)
    lines = ytscan.follow(reg, con, "ua", now)
    ytscan.follow(reg, con, "ua", now)  # a second pass within 12 h leaves the page alone
    return lines, hits, reg.cams[0].url, con


def test_follow_moves_a_frozen_cam_to_the_one_new_stream_on_its_page(monkeypatch):
    lines, hits, url, con = _follow(monkeypatch, "youtube.com/embed/lvnuU2RQT5Y youtu.be/suRZp_SIOfk")
    assert "lvnuU2RQT5Y" in url and len(hits) == 1 and "mkJEeiPqZfY -> lvnuU2RQT5Y" in lines[0]
    fresh = _reg()
    ytscan.apply_follow(fresh, con)  # the next pass starts from the stored ID
    assert "lvnuU2RQT5Y" in fresh.cams[0].url


def test_follow_stays_put_when_unclear_or_not_asked(monkeypatch):
    for html in ("youtube.com/embed/lvnuU2RQT5Y youtu.be/oWaG8txpW1c", "youtube.com/embed/mkJEeiPqZfY youtu.be/oWaG8txpW1c", "no ids"):
        lines, hits, url, _ = _follow(monkeypatch, html)
        assert "mkJEeiPqZfY" in url and len(hits) == 1 and "not moved" in lines[0]
    lines, hits, url, _ = _follow(monkeypatch, "youtube.com/embed/lvnuU2RQT5Y", follow=False)
    assert not lines and not hits and "mkJEeiPqZfY" in url


def test_stale_ignores_dark_frames():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 19, 17, tzinfo=timezone.utc)
    con = _frozen_db(now=now)
    assert [c.id for c in ytscan.stale_yt_cams(_reg(), con, now, last=3)] == ["d"]
    assert ytscan.stale_yt_cams(_reg(), con, now, last=4) == []


def test_gatsby_page_ids_come_from_its_page_data(monkeypatch):
    from types import SimpleNamespace as N
    pages = {"https://www.rideboreal.com/explore/webcams/snowstake-cam/": '<meta name="generator" content="Gatsby 5.16.1"/>',
             "https://www.rideboreal.com/page-data/explore/webcams/snowstake-cam/page-data.json":
                 '{"webcamGuid":"https://www.youtube.com/watch?v=pL_O2jkZxos"}'}
    monkeypatch.setattr(ytscan, "robots_ok", lambda u, ua: (True, ""))
    monkeypatch.setattr(ytscan.requests, "get", lambda u, **k: N(status_code=200, text=pages[u]))
    assert ytscan.page_data_url("https://x.test/") == "https://x.test/page-data/index/page-data.json"
    assert ytscan.fetch_ids("https://www.rideboreal.com/explore/webcams/snowstake-cam/", "ua") == (["pL_O2jkZxos"], None)


def test_wix_page_ids_come_from_its_siteassets_files(monkeypatch):
    from types import SimpleNamespace as N
    a = "https://siteassets.parastorage.com/pages/pages/thunderbolt?a=1&registryLibraries=2"
    b = "https://siteassets.parastorage.com/pages/pages/thunderbolt?a=3"
    pages = {"https://www.bearvalley.com/webcam": f'<div data-player-name="YouTube"></div>"{a.replace("&", "&amp;")}" "{b}" "{a}"',
             a: '{"videoUrl":"https://www.youtube.com/live/IjopOQByGiY"}',
             b: '{"videoUrl":"https://www.youtube.com/watch?v=gB2fWpBXbBw","x":"https://www.youtube.com/live/IjopOQByGiY"}'}
    seen = []
    monkeypatch.setattr(ytscan, "robots_ok", lambda u, ua: (True, ""))
    monkeypatch.setattr(ytscan.requests, "get", lambda u, **k: seen.append(u) or N(status_code=200, text=pages[u]))
    assert ytscan.wix_data_urls(pages["https://www.bearvalley.com/webcam"]) == [a, b]
    assert ytscan.fetch_ids("https://www.bearvalley.com/webcam", "ua") == (["IjopOQByGiY", "gB2fWpBXbBw"], None)
    assert seen.count(a) == 1


def test_follow_reads_the_cams_own_page_and_skips_ignored_promos(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace as N
    now = datetime(2026, 12, 19, 17, tzinfo=timezone.utc)
    hits = []
    monkeypatch.setattr(ytscan, "robots_ok", lambda u, ua: (True, ""))
    html = {"https://x.test/base": "youtube.com/embed/lvnuU2RQT5Y youtube.com/embed/2nfHWYFy0O4",
            "https://x.test/stake": "youtube.com/embed/oWaG8txpW1c"}
    monkeypatch.setattr(ytscan.requests, "get", lambda u, **k: hits.append(u) or N(status_code=200, text=html[u]))
    reg = _reg()
    reg.cams[0].cam_page = "https://x.test/base"
    reg.cams[1].cam_page = "https://x.test/stake"
    reg.resorts = {"r": {"yt_ignore": ["2nfHWYFy0O4"]}}
    lines = ytscan.follow(reg, _frozen_db(now=now), "ua", now)
    assert hits == ["https://x.test/base"] and "mkJEeiPqZfY -> lvnuU2RQT5Y" in lines[0]
