"""Plain-language layer questions must stay read-only until a map is requested."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

LAYERS = [
    "这张图里红光和近红外各在哪一层？",
    "请帮我看看这幅影像的红光和近红外分别是第几层",
    "近红外和红光在哪两层",
    "红光和近红外是第几波段？",
]
MAPS = [
    "帮我画张植被指数图",
    "给我一张这幅影像的植被指数图",
    "把这张图做成植被指数图",
    "请做一张归一化植被指数图",
    "用这张卫星影像画一张 NDVI 图。",
]


@pytest.mark.parametrize("words", LAYERS)
def test_RS_F02_K18_02_identify_roles_without_creating_an_index(tmp_path, words):
    path = tmp_path / "查看.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    state = run(service, key, words, [scene()])
    assert state["pending"] and not state["current"]
    band = state["entries"][-1]["bands"]
    assert band["selected"] == {"red_band": 2, "nir_band": 1} and not band["namedPair"]
    reopened = Service(Project(path))
    output = run(reopened, key, MAPS[0])["current"]
    assert output["version"] == 1 and output["stats"]["mean"] == 0.125
    assert reopened.db.lineage(key, 1)[0]["command"] == "rs.ndvi"


@pytest.mark.parametrize("words", MAPS)
def test_RS_F02_K18_02_map_and_unlabelled_scene_follow_up(tmp_path, words):
    path = tmp_path / "作图.smartapp"
    service = Service(Project(path))
    complete = run(service, service.db.create(), words, [scene()])["current"]
    assert complete["analysis"] == "ndvi" and complete["stats"]["valid"] == 4
    key = service.db.create()
    waiting = run(service, key, words, [scene(labels=("", ""))])
    assert waiting["pending"] and not waiting["current"]
    row = waiting["entries"][-1]
    assert row["needNdvi"] and not row["pendingBands"]
    assert row["bands"]["canChoose"]
    output = run(Service(Project(path)), key, "红光第２层，近红外第１层")["current"]
    assert output["stats"] == complete["stats"]
    for role in ("red_band", "nir_band"):
        assert output["origins"][role]["turn"] == 2


@pytest.mark.parametrize(
    "words",
    [
        "不要画植被指数图",
        "请画一张植被指数图，只算东边",
        "画张植被指数图，把无效值当零",
        "把这张图做成植被覆盖率图",
        "红光和近红外在哪两层，顺便算面积",
        "红光和短波红外分别在哪一层",
        "帮我画张植被指数图，阈值0.3",
        "给我一张这幅影像的植被指数图，每块地都分开算",
    ],
)
def test_RS_F02_K07_03_do_not_drop_a_restriction_or_change_the_index(tmp_path, words):
    service = Service(Project(tmp_path / "范围.smartapp"))
    state = run(service, service.db.create(), words, [scene()])
    assert not state["current"] and "bands" not in state["entries"][-1]
