import base64
import io

import pytest
import shapefile
from pyproj import CRS
from sa_spec.models import File
from sa_tools.registry import execute
from test_gis import Q, files


def point(encoding="gbk", text="水源", cpg=None):
    shp, dbf, shx = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, dbf=dbf, shx=shx, encoding=encoding) as w:
        w.field("name", "C")
        w.point(500000, 3300000)
        w.record(text)
    payload = {
        "shp": shp.getvalue(),
        "dbf": dbf.getvalue(),
        "shx": shx.getvalue(),
        "prj": CRS.from_epsg(4547).to_wkt().encode(),
    }
    if cpg:
        payload["cpg"] = cpg.encode()
    return [
        File(name="水源." + suffix, content=base64.b64encode(data).decode())
        for suffix, data in payload.items()
    ]


@pytest.mark.parametrize("encoding,cpg", [("gbk", None), ("utf8", "65001"), ("gbk", "936")])
def test_K01_02_K01_03_shp(encoding, cpg):
    data = point(encoding, text="地块", cpg=cpg)
    report = execute("data.check", {}, data)
    assert report.error is None and not report.result["issues"]
    assert report.result["layers"][0]["crs"] == 4547
    assert execute("gis.near", Q, data + [files()[1]]).result["count"] == 1


def test_K01_03_missing_and_ambiguous():
    assert execute("data.check", {}, point()[:-1]).error == "parts"
    assert execute("data.check", {}, point("utf8", "水源")).error == "encoding"
    assert execute("data.check", {}, point("gbk", "地块", "UTF-8")).error == "encoding"


def test_K01_03_gbk_also_valid_utf8(tmp_path):
    from sa_agent.work import Service
    from sa_tools.project import Project
    from test_service import ready

    service = Service(Project(tmp_path / "编码.smartapp"))
    chat = service.db.create()
    service.submit(chat, "500米", point() + [files()[1]])
    state = ready(service, chat)
    options = state["entries"][-1]["options"]
    assert len(options) == 2 and state["current"] is None
    service.submit(chat, next(opt for opt in options if "水源" in opt), [])
    result = ready(service, chat)["current"]
    assert result["count"] == 1
    service.submit(chat, "改成800米", [])
    assert ready(service, chat)["current"]["count"] == 2


def test_K07_03_buffer_ask_then_encoding(tmp_path):
    from sa_agent.work import Service
    from sa_tools.project import Project
    from test_service import ready

    service = Service(Project(tmp_path / "缓冲.smartapp"))
    chat = service.db.create()
    service.submit(chat, "我要那个缓冲区分析", point() + [files()[1]])
    assert ready(service, chat)["pending"]
    service.submit(chat, "500米", [])
    options = ready(service, chat)["entries"][-1]["options"]
    service.submit(chat, next(opt for opt in options if "水源" in opt), [])
    assert ready(service, chat)["current"]["analysis"] == "buffer"
