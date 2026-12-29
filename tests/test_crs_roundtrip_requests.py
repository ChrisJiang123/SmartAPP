"""Replay the fixed phrase set as real conversations, including follow-up choices."""

import math

from pyproj import CRS, Transformer
from sa_agent.work import Service
from sa_tools.project import Project
from test_crs_phrases import EXAMPLES
from test_gis import layer
from test_lineage import run


def replay(app):
    geographic = CRS.from_epsg(4490).get_geod()
    counters = {"first": 0, "asked": 0, "checked": 0}
    for phrase, expected in EXAMPLES:
        k = app.db.create()
        if expected == 4490:
            lon, lat = 114.15, 30.06
            src = 4547
            east, north = Transformer.from_crs(4490, src, always_xy=True).transform(lon, lat)
        else:
            src = 4490
            if isinstance(expected, int):
                west, south, east, north = CRS.from_epsg(expected).area_of_use.bounds
                lon, lat = (west + east) / 2, (north + south) / 2
            else:
                lon, lat = 114.15, 30.06
            east, north = lon, lat
        files = [layer("测点", "Point", [[east, north]], src)]
        state = run(app, k, phrase, files)
        if isinstance(expected, str):
            counters["asked"] += 1
            assert state["pending"] and state["current"] is None
            prompt = state["entries"][-1]
            options = prompt["options"]
            if expected == "ask_crs":
                assert not prompt.get("askMeridian") and "CGCS2000 经纬度" in options
                choice = "CGCS2000 经纬度"
                epsg = 4490
            else:
                assert prompt["askMeridian"] and options[0] == "中央经线 114°"
                choice = options[0]
                epsg = 4526 if "，加带号" in phrase else 4547
            state = run(app, k, choice)
        else:
            counters["first"] += 1
            epsg = expected
        result = state["current"]
        assert result and result["version"] == 1 and not state["pending"], phrase
        assert result["sourceCrs"] == src and result["crs"] == epsg, phrase
        [row] = result["rows"]
        if epsg == 4490:
            delta = geographic.inv(lon, lat, row["east"], row["north"])[2]
        else:
            target = Transformer.from_crs(4490, epsg, always_xy=True).transform(lon, lat)
            delta = math.dist([row["east"], row["north"]], target)
        assert 1000 * delta <= 0.1 and result["roundtripMm"] <= 0.1, phrase
        assert run(app, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1
        counters["checked"] += 1
    return counters


def test_K02_01_K02_03_all_phrases_through_project(tmp_path):
    path = tmp_path / "分带词典.smartapp"
    result = replay(Service(Project(path)))
    assert result == {"first": 51, "asked": 11, "checked": 62}
    assert len(Project(path).chats()) == len(EXAMPLES)
