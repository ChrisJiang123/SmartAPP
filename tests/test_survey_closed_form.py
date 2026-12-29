"""Archive B test_survey_contract.py, through SmartApp's registered commands."""

import base64
import csv
import io
import math

import pytest
from sa_spec.models import File
from sa_tools.registry import execute

OPTIONS = {"epsg": 4547, "datum": "1985 国家高程基准"}


def right_angle(*, legacy=True, extra_error=0, swapped=False):
    # Archive B reverses the complete header and writes UTF-8 with BOM.
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    axes = ("x", "y", "z") if legacy else ("E", "N", "H")
    fields = ["id", "role", *axes, *("ref_" + c for c in axes)]
    writer.writerow(fields[::-1])
    for role, locations in (
        ("control", [(0, 0), (100, 0), (100, 60), (0, 60)]),
        ("check", [(15, 35), (30, 60), (103, 40), (-3, -4)]),
    ):
        for i, (east, north) in enumerate(locations):
            e, n, h = 500000 + east, 3320000 + north, 10 + i
            re, rn, rh = 500000 - 2 * north, 3320000 + 2 * east, h + 3
            if role == "check" and i == 3:
                re, rn, rh = re + 3 + extra_error, rn - 4, rh + 2
                if swapped:
                    re, rn = rn, re
            writer.writerow([rh, rn, re, h, n, e, role, f"{role}{i}"])
    raw = stream.getvalue().encode("utf-8-sig")
    return File(
        name="同名点.csv", content=base64.b64encode(raw).decode(), xy_order="EN" if legacy else None
    )


@pytest.mark.parametrize("legacy", [True, False])
def test_K01_03_K18_03_complete_height_ranges_and_swapped_last_point(legacy):
    doc = right_angle(legacy=legacy, swapped=True)
    original = doc.model_dump()
    for cmd in ("data.check", "data.summary"):
        report = execute(cmd, {}, [doc])
        layer = report.result["layers"][0]
        assert not layer["issues"] and "crs" not in layer and "fit" not in report.result
        assert layer["controls"] == layer["checks"] == 4
        assert layer["referenceBounds"][2] > 3000000
        assert layer["heightRange"] == [10, 13] and layer["referenceHeightRange"] == [13, 18]
        if cmd == "data.check":
            assert "check3" not in [item["id"] for item in layer["examples"]]
            fields = "ref_z,ref_y,ref_x,z,y,x,role,id" if legacy else "ref_H,ref_N,ref_E,H,N,E,role,id"
            assert layer["fields"] == fields.split(",")
            assert any("源点范围" in line and "高程 H 10 至 13" in line for line in report.notices)
            assert any("参考点范围" in line and "高程 H 13 至 18" in line for line in report.notices)
        else:
            assert "examples" not in layer and "源点范围" in layer["summary"]
            assert "参考点范围" in layer["summary"]
    bad = execute("survey.fit", OPTIONS, [doc])
    assert bad.error == "survey_extent" and not bad.result and len(bad.notices) == 1
    columns = ("ref_x", "ref_y") if legacy else ("ref_E", "ref_N")
    assert all(token in bad.notices[0] for token in ("参考坐标", "第 9 行", "check3", "颠倒", *columns))
    assert doc.model_dump() == original


@pytest.mark.parametrize("legacy", [True, False])
def test_K02_04_K18_03_closed_form_rotation_and_check_errors(legacy):
    base = execute("survey.fit", OPTIONS, [right_angle(legacy=legacy)]).result
    fit = base["fit"]
    assert fit["sourceOrigin"] == [500050, 3320030]
    assert fit["targetOrigin"] == [499940, 3320100]
    assert [fit[k] for k in ("a", "angle", "dh")] == [0, 90, 3]
    assert abs(fit["b"] - 2) <= math.ulp(2.0) and fit["scale"] == fit["b"]
    # Archive B's floating-point bounds for the largest component (53), not survey tolerances.
    component = 53 * math.ulp(2.0) + math.ulp(2.0 * 53)
    radial = math.hypot(component, component) + math.ulp(5.0)
    checks = [row for row in base["rows"] if row["role"] == "check"]
    assert [r["id"] for r in checks] == [f"check{i}" for i in range(4)]
    for row, expected in zip(checks, [[0] * 4] * 3 + [[-3, 4, -2, 5]], strict=True):
        for key, exact, error in zip(
            ("deltaE", "deltaN", "deltaH", "horizontal"),
            expected,
            [component, component, 0, radial],
            strict=True,
        ):
            assert abs(row[key] - exact) <= error
    assert abs(base["stats"]["checkRmse"] - 2.5) <= radial and base["stats"]["checkHeight"] == 1
    assert [r["position"] for r in checks] == ["inside", "boundary", "outside", "outside"]
    assert [r["outsideM"] for r in checks] == [0, 0, 3, 5]
    changed = execute("survey.fit", OPTIONS, [right_angle(legacy=legacy, extra_error=1)]).result
    assert fit == changed["fit"]
    for key in ("id", "position", "outsideM"):
        assert [r[key] for r in base["rows"]] == [r[key] for r in changed["rows"]]
    assert abs(changed["stats"]["checkRmse"] - math.sqrt(8)) <= radial
