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
