"""The two projections may coincide. Their roles still require independent evidence."""

import json
import sqlite3

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample

WORDS = "拟合三维四参数，三平移一尺度，参考 EPSG:4547，源 EPSG:4547，椭球高"


def origin(value, quote):
    return {"source": "user", "turn": 1, "value": value, "quote": quote}


@pytest.mark.parametrize(
    "name,quote",
    [
        ("epsg", "参考 EPSG:4547"),
        ("target_epsg", "源 EPSG:4547"),
        ("target_epsg", "EPSG:4547"),
        ("epsg", "4547"),
        ("variant", "一尺度"),
        ("variant", "三维四参数"),
        ("datum", "高"),
    ],
)
def test_K05_03_K18_03_reopen_rejects_substitution_in_same_version(tmp_path, name, quote):
    root = tmp_path / "测区.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    result = run(app, key, WORDS, [sample()])["current"]
    assert app.db.lineage(key, 1)[0]["origins"] == result["origins"]
    with sqlite3.connect(app.db.path) as db:
        data = json.loads(db.execute("SELECT result FROM versions WHERE num=1").fetchone()[0])
        data["origins"][name]["quote"] = quote
        db.execute("UPDATE versions SET result=? WHERE num=1", (json.dumps(data),))
    with pytest.raises(Issue, match="integrity"):
        Project(root).lineage(key, 1)


@pytest.mark.parametrize(
    "word,field,code",
    [
        ("源点坐标系为 ＥＰＳＧ：４５４７", "epsg", 4547),
        ("目标投影是 EPSG:32650", "target_epsg", 32650),
        ("参考点 EPSG 4547", "target_epsg", 4547),
        ("位置向量法", "variant", "position_vector"),
        ("坐标系旋转法", "variant", "coordinate_frame"),
        ("三平移加一尺度差", "variant", "translation_scale"),
        ("大地高", "datum", "椭球高"),
        ("１９８５ 国家高程基准", "datum", "1985 国家高程基准"),
    ],
)
def test_K07_03_K18_03_full_utterance_or_reply_keeps_original_characters(word, field, code):
    values = {field: code}
    origins = {field: origin(code, word)}
    verify_origins(origins, values, [{"user": "七参数，" + word}])
    verify_origins(origins, values, [{"user": word}])


@pytest.mark.parametrize(
    "value,word",
    [
        (4547, "参考 EPSG:4548"),
        (4547, "参考 EPSG:4547"),
    ],
)
def test_K18_03_changed_code_or_truncated_digits(value, word):
    raw = word if "4548" in word else word + "0"
    with pytest.raises(Issue, match="integrity"):
        verify_origins({"target_epsg": origin(value, word)}, {"target_epsg": value}, [{"user": raw}])
