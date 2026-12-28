import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene


@pytest.mark.parametrize(
    "request_text,labels,bases",
    [
        ("计算 NDVI", ("NIR", "Red"), ("inferred", "inferred")),
        ("用 B04 和 B08 计算 NDVI", ("B08", "B04"), ("inferred", "inferred")),
        ("计算 NDVI，红光第 ２ 层", ("NIR", "Red"), ("user", "inferred")),
        ("算NDVI，第１波段是近红外", ("NIR", "Red"), ("inferred", "user")),
        ("求NDVI，近红外第1层，红光第2层", ("", ""), ("user", "user")),
    ],
)
def test_K07_03_RS_F02_ndvi_per_layer_origin(tmp_path, request_text, labels, bases):
    app = Service(Project(tmp_path / "植被.smartapp"))
    key = app.db.create()
    result = run(app, key, request_text, [scene(labels=labels)])["current"]
    records = result["origins"]
    if "B04" in request_text:
        assert records["named_pair"]["value"] is True
        assert records["named_pair"]["quote"] == "B04 和 B08"
    assert records["title"]["source"] == "default"
    for band, basis in zip(("red_band", "nir_band"), bases, strict=True):
        row = records[band]
        assert row["value"] == result["query"][band]
        assert row["source"] == basis
        if basis == "user":
            assert row["turn"] == 1 and row["quote"] in request_text
        else:
            assert "标签" in row["reason"] and "quote" not in row
    if bases[0] != bases[1]:
        assert "你提供的层号" in result["notices"][0] and "标签" in result["notices"][0]
    renamed = run(app, key, "标题改成林区植被")["current"]
    assert renamed["query"].keys() == result["query"].keys()
    assert renamed["origins"]["title"]["turn"] == 2
    assert renamed["origins"]["red_band"] == records["red_band"]
    assert app.db.lineage(key, 2)[-1]["origins"] == renamed["origins"]


def test_K07_03_preserve_both_answers_after_bad_reply(tmp_path):
    path = tmp_path / "分次.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    assert run(app, key, "求NDVI，红光第２波段", [scene(labels=("", ""))])["pending"]
    assert run(app, key, "近红外第9层")["pending"]
    app = Service(Project(path))
    records = run(app, key, "近红外第1层")["current"]["origins"]
    assert records["red_band"]["quote"] == "红光第２波段" and records["red_band"]["turn"] == 1
    assert records["nir_band"]["quote"] == "近红外第1层" and records["nir_band"]["turn"] == 3


def test_K07_03_use_prior_band_review_only_for_the_same_attachment(tmp_path):
    app = Service(Project(tmp_path / "先识别.smartapp"))
    key = app.db.create()
    assert run(app, key, "红光2，近红外1", [scene(labels=("", ""))])["pending"]
    result = run(app, key, "求NDVI")["current"]
    assert result["origins"]["red_band"]["quote"] == "红光2"
    assert result["origins"]["nir_band"]["turn"] == 1
    assert run(app, key, "红光2，近红外1", [scene(labels=("", ""))])["pending"]
    result = run(app, key, "求NDVI", [scene()])["current"]
    assert result["origins"]["red_band"]["source"] == "inferred"
