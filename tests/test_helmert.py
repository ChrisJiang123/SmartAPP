import base64
import json

import numpy as np
import pytest
from pyproj import Transformer
from sa_agent.work import Service
from sa_crs.helmert import fit_geocentric
from sa_spec.models import File, Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_lineage import run

Q = {"epsg": 4547, "target_epsg": 32650, "variant": "position_vector", "datum": "椭球高"}
KNOWN = [126.7, -89.4, 43.7, 7.9, 2.3, -1.6, 3.1]


def points(variant="position_vector", check_shift=0.0):
    first = Transformer.from_crs(4547, 4479, always_xy=True, allow_ballpark=False)
    last = Transformer.from_crs(4978, 32650, always_xy=True, allow_ballpark=False)
    rotation = (
        "" if variant == "translation_scale" else "+rx=2.3 +ry=-1.6 +rz=3.1 +convention=" + variant
    )
    known = Transformer.from_pipeline("+proj=helmert +x=126.7 +y=-89.4 +z=43.7 +s=7.9 " + rotation)
    lines = ["id,role,E,N,H,ref_E,ref_N,ref_H"]
    entries = [
        (19000, 0, 10),
        (110000, 0, 24),
        (118000, 100000, 540),
        (20000, 100000, 329),
        (65000, 64000, 85),
        (39000, 72000, 72),
        (95000, 120000, 84),
        (60000, 0, 52),
    ]
    for i, (e, n, h) in enumerate(entries):
        source = (500000 + e, 3300000 + n, h)
        e2, n2, h2 = last.transform(*known.transform(*first.transform(*source)))
        role = "control" if i < 4 else "check"
        if role == "check":
            e2 += check_shift
        lines.append(f"P{i},{role},{source[0]},{source[1]},{h},{e2:.12f},{n2:.12f},{h2:.12f}")
    return "\n".join(lines) + "\n"


def sample(variant="position_vector", shift=0):
    return File(name="公共点.csv", content=base64.b64encode(points(variant, shift).encode()).decode())


@pytest.mark.parametrize("variant", ["position_vector", "coordinate_frame", "translation_scale"])
def test_K02_04_helmert_proj_and_holdout(variant):
    query = Q | {"variant": variant}
    output = execute("survey.helmert", query, [sample(variant)])
    assert not output.error
    out = output.result
    fit = out["fit"]
    params = [fit[key] for key in ("translationX", "translationY", "translationZ", "scalePpm")]
    if variant != "translation_scale":
        params.extend(fit[k] * 3600 for k in ("rotationX", "rotationY", "rotationZ"))
    np.testing.assert_allclose(params, KNOWN[: len(params)], rtol=1e-9, atol=0)
    assert out["stats"]["checkSpatial"] < 1e-7
    assert out["stats"]["outside"] == 1 and out["stats"]["maxOutside"] == 20000
    assert [r["position"] for r in out["rows"][-4:]] == ["inside", "inside", "outside", "boundary"]
    other = execute("survey.helmert", query, [sample(variant, 0.2)]).result
    assert other["fit"] == fit
    assert other["stats"]["checkRmse"] == pytest.approx(0.2, abs=1e-7)
    assert other["stats"]["checkSpatial"] > 0.19
    assert all("参考点采用 EPSG:4547" not in n for n in output.notices)


def test_K02_04_helmert_model_and_units():
    for override in (
        {"variant": "auto"},
        {"datum": "1985 国家高程基准"},
        {"target_epsg": 4326},
        {"epsg": 3857},
    ):
        assert execute("survey.helmert", Q | override, [sample()]).error
    source = np.array([[1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]])
    with pytest.raises(Issue, match="survey_degenerate"):
        fit_geocentric(source, source, 3, "position_vector")


def test_K07_03_spatial_followups_do_not_assume_a_convention(tmp_path):
    path = tmp_path / "三维.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, "拟合布尔沙七参数", [sample()])
    assert first["pending"] and "椭球高" in first["entries"][-1]["answer"]
    app = Service(Project(path))
    refs = run(app, key, "源EPSG:4547，参考EPSG:32650，椭球高")
    assert refs["pending"] and "坐标框架法" in refs["entries"][-1]["answer"]
    assert run(app, key, "不采用位置矢量法")["current"] is None
    done = run(app, key, "位置矢量法")["current"]
    assert done["query"]["target_epsg"] == 32650 and done["query"]["variant"] == "position_vector"
    rename = run(app, key, "把标题改成测区检核")["current"]
    assert rename["fit"] == done["fit"] and rename["query"]["title"] == "测区检核"
    assert app.db.lineage(key, 2)[0]["command"] == "survey.helmert"
    assert run(app, key, "撤销")["current"] == done


def test_K07_03_translation_scale_requires_explicit_model(tmp_path):
    app = Service(Project(tmp_path / "四参数.smartapp"))
    key = app.db.create()
    text = "三维四参数，源EPSG:4547，目标EPSG:32650，椭球高"
    first = run(app, key, text, [sample("translation_scale")])
    assert first["pending"] and "三平移" in first["entries"][-1]["answer"]
    assert run(app, key, "三平移一尺度")["current"]["query"]["variant"] == "translation_scale"


def test_K03_06_helmert_cli(tmp_path):
    f = sample()
    path = tmp_path / f.name
    path.write_bytes(base64.b64decode(f.content))
    code, result = invoke("survey.helmert", "--params", json.dumps(Q), "--input", str(path))
    assert code == 0 and result["results"][0]["result"]["stats"]["checks"] == 4
