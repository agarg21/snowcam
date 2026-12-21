from lab.map_points import elevations, flag


def test_infobox_elevations_and_flags():
    page = ("<tr><th>Top<span> </span>elevation</th><td>10,378&nbsp;ft (3,163 m)</td></tr>"
            "<tr><th>Base elevation</th><td><span>8,678</span> feet</td></tr><tr><th>Vertical</th><td>1,700 ft</td></tr>")
    assert elevations(page) == (8678, 10378)
    assert flag(7717, 8678, 10378) == "961 ft below the base"
    assert flag(9478, 8678, 10378) is None
    assert flag(8600, 8678, 10378) is None
    assert flag(10500, 8678, 10378) == "122 ft above the top"
    assert flag(500, None, None) is None
