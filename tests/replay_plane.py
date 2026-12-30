"""Compare check rows, shapes, statistics and exported tables with archive B's numeric kernel."""

import argparse
import base64
import hashlib
import json
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import DIGESTS, select
from replay_survey_delivery import check as check_delivery
from replay_survey_delivery import prepare as prepare_delivery
from replay_survey_review import check_export
from replay_survey_review import prepare as prepare_review
from sa_agent.work import Service
from sa_spec.models import Json
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run as say
from test_plane_oracle import data, network
from test_survey import Q
from test_survey_bundle import unpack

HASHES = {
    "smartgis/survey.py": "738bbbd75a0999d7cd6ee8e4ed10cd05c37434496f8bc3500de2e40d81f54724",
    "smartgis/survey_points.py": DIGESTS["smartgis/survey_points.py"],
}


def projection(result: Json) -> Json:
    stats, fit = result["stats"], result["fit"]
    checks = [row for row in result["rows"] if row["role"] == "check"]
    return {
        "transform.json": {
            "epsg": result["crs"],
            "datum": result["query"]["datum"],
            "controls": stats["controls"],
            "checks": stats["checks"],
            "source_origin_xy": fit["sourceOrigin"],
            "reference_origin_xy": fit["targetOrigin"],
            "a": fit["a"],
            "b": fit["b"],
            "scale": fit["scale"],
            "angle_degrees": fit["angle"],
            "dz": fit["dh"],
        },
        "residuals.csv": [
            (r["id"], r["deltaE"], r["deltaN"], r["deltaH"], r["horizontal"]) for r in checks
        ],
        "check_distribution.csv": [[r["id"], r["position"], r["outsideM"]] for r in checks],
        "hull": result["hull"],
        "statistics": {
            "rmse_xy_m": stats["checkRmse"],
            "rmse_z_m": stats["checkHeight"],
            "max_xy_m": stats["maxCheckHorizontal"],
            "max_abs_z_m": stats["maxCheckHeight"],
            "control_hull": {
                "area_m2": stats["hullArea"],
                "inside": stats["inside"],
                "boundary": stats["boundary"],
                "outside": stats["outside"],
                "covered": stats["inside"] + stats["boundary"],
                "max_outside_m": stats["maxOutside"],
            },
        },
    }


def compare(
    root: Path,
    seed: int,
    size: int,
    reference: Callable[..., tuple[Json, Json]],
    verify: Callable[..., None],
    validate: Callable[..., object],
) -> None:
    # Only these deterministic, projected metre coordinates are fed to the numeric kernel.
    rows = []
    for i in range(size):
        rows.extend([[f"N{i}-{key}", role, *point] for key, role, *point in network(seed + i)])
    groups = {role: [(k, v) for k, kind, *v in rows if kind == role] for role in ("control", "check")}
    original, files = reference(groups, Q)
    summary = deepcopy(original["statistics"])
    expected = json.loads(files["transform.json"])
    formula = expected.pop("formula")
    hull = original["preview"]["control_hull"]
    assert summary.pop("parameters") == json.loads(files["transform.json"])
    assert summary["control_hull"].pop("coordinate_space") == "source_xy"
    app = Service(Project(root / "测区.smartapp"))
    key = app.db.create()
    state = say(app, key, "求四参数，EPSG:4547，椭球高", [data(rows)])
    assert projection(state["current"]) == {
        **files,
        "transform.json": expected,
        "hull": hull,
        "statistics": summary,
    }
    reply = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    raw = base64.b64decode(reply.result["archive"], validate=True)
    check_delivery(validate, original, groups, raw)
    transform, errors, distances = unpack(raw)
    check_export(verify, groups, state["current"], errors, distances)
    assert transform.pop("input_columns") == state["current"]["inputColumns"]
    assert transform == {**expected, "formula": formula}
    assert [
        (r["check_id"], float(r["dx_m"]), float(r["dy_m"]), float(r["dz_m"]), float(r["radial_m"]))
        for r in errors
    ] == files["residuals.csv"]
    assert [[r["check_id"], r["position"], float(r["outside_m"])] for r in distances] == files[
        "check_distribution.csv"
    ]


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    return "\n\n".join(
        [
            """from __future__ import annotations
import numpy as np
import pytest
import shapely as sh
from shapely.geometry import Polygon
from replay_plane import compare

# Evaluate only the pinned numerical functions. The old planner, storage and writer are excluded.
Problem=ValueError
def validate_coordinates(groups,p):
    return []
def csv_bytes(labels,rows):
    return list(rows)
""",
            prepare_review(read),
            prepare_delivery(read),
            *select(sources["smartgis/survey_points.py"], ("group_items",)),
            *select(
                sources["smartgis/survey.py"], ("_coordinate_arrays", "_distribution", "analyze_points")
            ),
            """
@pytest.mark.parametrize("seed,size",[(seed,1) for seed in range(64)]+[(100,2),(200,37),(300,38),(400,126)])
def test_plane(tmp_path,seed,size):
    compare(tmp_path, seed,size,analyze_points,verify,_survey)
""",
        ]
    )


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
