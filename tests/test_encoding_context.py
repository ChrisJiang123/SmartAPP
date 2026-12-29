"""The examples must expose differences after long ASCII prefixes."""

import base64
from io import BytesIO

import pytest
import shapefile
from pyproj import CRS
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import files
from test_lineage import run


def long_group(prefix):
    streams = {suffix: BytesIO() for suffix in ("shp", "dbf", "shx")}
    with shapefile.Writer(**streams, encoding="gbk") as w:
        w.field("remark", "C", size=251)
        w.point(500000, 3300000)
        w.record(prefix + "水源")
    members = {k: f.getvalue() for k, f in streams.items()}
    members["prj"] = CRS.from_epsg(4547).to_wkt().encode()
    return [
        File(name=f"水源.{suffix}", content=base64.b64encode(data).decode())
        for suffix, data in members.items()
    ]


def long_table(prefix):
    return [table("id,E,N,EPSG,note\r\n001,500000,3300000,4547," + prefix + "水源\r\n", "gbk")]


@pytest.mark.parametrize("build,max_len", [(long_group, 64), (long_table, 60)])
@pytest.mark.parametrize("size", [39, 53, 55, 56, 60, 64, 157, 245])
def test_K01_02_K01_03_distinct_samples_for_long_attribute(build, max_len, size):
    group = build("A" * size)
    before = [f.model_dump() for f in group]
    result = execute("data.check", {}, group)
    assert result.error == "encoding"
    options = result.choice["options"]
    assert len(options) == len(set(options.values())) == 2
    assert "水源" in options["gbk"] and "ˮԴ" in options["utf-8"]
    assert all(0 < len(sample) <= max_len for sample in options.values())
    assert [f.model_dump() for f in group] == before


@pytest.mark.parametrize("build", [long_group, long_table])
def test_K01_03_K18_03_continue_chosen_example_after_restart(tmp_path, build):
    group = build("A" * 188)
    path = tmp_path / "识别.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    ask = run(app, key, "离水源500米以内的地块有哪些", group + [files()[1]])
    entry = ask["entries"][-1]
    assert ask["pending"] and not ask["current"]
    assert len(entry["options"]) == 2
    selected = next(option for option in entry["options"] if "水源" in option)
    app = Service(Project(path))
    result = run(app, key, selected)["current"]
    assert result and result["count"] == 1
    assert "GBK" in str(result["notices"])
    assert run(app, key, "改成800米")["current"]["count"] == 2


def test_K01_03_keep_field_name_without_repeating_long_prefix():
    result = execute("data.check", {}, long_group("A" * 220))
    for option in result.choice["options"].values():
        assert option.startswith("remark = …")
        assert "A" * 32 not in option
