"""Project numerical results and exported check rows onto the old backend review contract."""

import hashlib
import math
from collections.abc import Callable

from replay_professional import select
from sa_spec.models import Json

HASHES = {
    "smartgis/survey_review.py": "16013a46115c9c0afc202d21a40c97f9f3095c5ef954d05e4a2fa9175f2894bc",
    "core/sg_spec/plan_contract.py": "34131191f96ac11103258b0478941ca8bd1b449779b7e9a68f4f4631d3f72588",
}


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    return "\n\n".join(
        [
            "import json\nfrom shapely.errors import GEOSException\nfrom shapely.geometry import MultiPoint",
            *select(sources["core/sg_spec/plan_contract.py"], ("canonical",)),
            *select(sources["smartgis/survey_review.py"], ("verify",)),
        ]
    )


def inputs(result: Json) -> tuple[Json, Json]:
    stats = result["stats"]
    controls = [row for row in result["rows"] if row["role"] == "control"]
    checks = [row for row in result["rows"] if row["role"] == "check"]
    # Apply the archived sampling policy only to this temporary comparison.
    if len(checks) > 500:
        checks = sorted(checks, key=lambda r: -r["outsideM"])[:500]
    view = {
        "type": "survey",
        "controls": [[r["east"], r["north"]] for r in controls[:300]],
        "control_hull": result["hull"],
        "checks": [[r["east"], r["north"]] for r in checks],
        "positions": [r["position"] for r in checks],
        "residuals": [[r["deltaE"], r["deltaN"]] for r in checks],
    }
    summary = {
        "coordinate_space": "source_xy",
        "area_m2": stats["hullArea"],
        "inside": stats["inside"],
        "boundary": stats["boundary"],
        "outside": stats["outside"],
        "covered": stats["inside"] + stats["boundary"],
        "max_outside_m": stats["maxOutside"],
    }
    return view, summary


def check_export(
    verify: Callable[..., None], groups: Json, result: Json, errors: list[Json], distances: list[Json]
) -> None:
    view, summary = inputs(result)
    locations = [[r["check_id"], r["position"], r["outside_m"]] for r in distances]
    offsets = [[r["check_id"], r["dx_m"], r["dy_m"]] for r in errors]
    expected_keys = [name for name, _ in groups["check"]]
    assert [r[0] for r in locations] == [r[0] for r in offsets] == expected_keys
    verify(groups, view, summary, locations, offsets)
    # Keep the summary untouched. Even the last point must still be inspected.
    wrong = [row.copy() for row in locations]
    wrong[-1][-1] = str(math.nextafter(float(wrong[-1][-1]), math.inf))
    try:
        verify(groups, view, summary, wrong, offsets)
    except ValueError as problem:
        assert str(problem) == "check distribution"
    else:
        raise AssertionError("未发现最后一个检查点的距离变化")
