"""A conflicting declaration identifies the file and both actual and requested codes."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q
from test_lineage import run
from test_mercator_inputs import parcel_file
from test_web_vector_extent import EAST, request, web_pair


@pytest.mark.parametrize("command", ["data.check", "data.parcel_check", "gis.buffer"])
@pytest.mark.parametrize("package", [False, True])
def test_K02_02_K18_03_aliases_cannot_relabel_input(command, package):
    point, parcel = web_pair(EAST)
    item = parcel_file(3395) if package else parcel
    original = item.content
    declared = 3857 if package else 3395
    actual = 3395 if package else 3857
    params = {"source": declared, "epsg": declared}
    inputs = [item]
    if command == "gis.buffer":
        params |= Q
        inputs = [item, point]
    reply = execute(command, params, inputs)
    if command == "data.check":
        row = reply.result["layers"][0]
        assert row["issues"] == ["source_conflict"]
        assert row["crs"] == actual and not row["assumed"] and "calculationBounds" not in row
    else:
        assert reply.error == "source_conflict" and not reply.result
    notes = [note for note in reply.notices if "EPSG:" + str(declared) in note]
    assert len(notes) == 1 and item.name in notes[0] and "EPSG:" + str(actual) in notes[0]
    assert item.content == original


def test_K18_03_K01_03_report_each_layer_once_and_recover_without_a_new_upload(tmp_path):
    path = tmp_path / "核实原始投影.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    files = web_pair(EAST)
    result = run(app, key, "检查图层，源 EPSG:3395，计算投影 EPSG:3395", files)
    assert result["pending"] and not result["current"]
    entry = result["entries"][-1]
    text = entry["answer"] + "".join(entry.get("problems", []))
    assert all(text.count(f.name) == 1 for f in files)
    assert all(text.count("EPSG:" + str(code)) == 2 for code in (3395, 3857))
    fixed = run(Service(Project(path)), key, "检查图层，源 EPSG:3857，计算投影 EPSG:3395")
    assert fixed["pending"] == result["pending"] and not fixed["current"]
    assert all(not row["issues"] for row in fixed["entries"][-1]["inspection"])
    final = run(app, key, request(3395))
    assert final["current"]["version"] == 1 and final["current"]["sourceCrs"] == 3857


def test_K02_02_K07_03_direct_buffer_names_the_disagreement(tmp_path):
    app = Service(Project(tmp_path / "声明.smartapp"))
    text = request(3395).replace("源 EPSG:3857", "源 EPSG:3395")
    result = run(app, app.db.create(), text, web_pair(EAST))
    assert not result["current"]
    answer = result["entries"][-1]["answer"]
    assert "学校.geojson" in answer and "EPSG:3857" in answer and "EPSG:3395" in answer


def test_K02_02_K01_03_point_table_declaration_disagrees():
    from test_mercator_inputs import batch

    file = batch(3395, "declared")[0]
    reply = execute("data.check", {"source": 3857}, [file])
    assert reply.error == "source_conflict" and not reply.result
    assert len(reply.notices) == 1 and file.name in reply.notices[0]
    assert all(word in reply.notices[0] for word in ("EPSG:3395", "EPSG:3857"))
