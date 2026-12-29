"""Read fixed backend test files and run them against current SmartApp modules."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

REVISION = "e502060a96dbda1836e3df7ef52e7b789ce6cdc7"


class Suite(NamedTuple):
    digest: str
    old: str
    new: str
    additional: tuple[tuple[str, str], ...] = ()


# These tests have matching public contracts. No adapters for arguments, answers or limits.
SUITES = {
    "test_projection_contract.py": Suite(
        "a02029ed8ae6570e1aed1d60ca6843238d3b8e46f127e6755e1308e92929edc8",
        "from smartgis import projection_guide as guide",
        "from sa_crs import guide",
        (("from smartgis.plan_contract import Problem", "from sa_spec.models import Issue as Problem"),),
    ),
    "test_buffer_contract.py": Suite(
        "cd0ba399c1391eec2469ff1638b422bf021fdc59b52b8af49c0fe6f49dcb55c5",
        "from smartgis import buffer_geometry as bg",
        "from sa_data import buffer_geometry as bg",
        (("from smartgis.plan_contract import Problem", "from sa_spec.models import Issue as Problem"),),
    ),
    "test_survey_basis.py": Suite(
        "1240f051fb8209a768a86125445bd22437938a7d4ebebcdf136bd4ab9e385c98",
        "from smartgis import survey_basis as basis",
        "from sa_agent import survey_basis as basis",
        (
            (
                "from smartgis.plan_contract import Clarification, Problem",
                "from sa_agent.survey_basis import Clarification\nfrom sa_spec.models import Issue as Problem",
            ),
        ),
    ),
    "test_ndvi_table.py": Suite(
        "d946fe6bef9a1dea27d0ec15cdde225eea3eabe0332c55378206cd0caf31ceca",
        "from smartgis import ndvi_table",
        "from sa_data import pixel_table as ndvi_table",
        (("from smartgis.plan_contract import Problem", "from sa_spec.models import Issue as Problem"),),
    ),
    "test_core_revision.py": Suite(
        "4e72499c7ed5eb0f32f1bd70d4d853d5b85e7dd65670767a34fb5010dfda5d27",
        "from smartgis import distance as legacy",
        "from sa_agent import distance as legacy",
        (
            ("from core.sg_agent import ", "from sa_agent import "),
            ("from smartgis import area_units as former", "from sa_agent import area_units as former"),
            ("from core.sg_agent.revision import ", "from sa_agent.revision import "),
        ),
    ),
    "test_core_formats.py": Suite(
        "3a2b27dba2f4f37e4a651bd0a390a244aeca17d4c0b8610bfbf914f08bc6532c",
        "from smartgis import formats as legacy",
        "from core.sa_data import formats as legacy",
        (
            ("from core.sg_data import formats", "from core.sa_data import formats"),
            (
                "from core.sg_spec.plan_contract import DuplicateField",
                "from sa_spec.settings import DuplicateField",
            ),
        ),
    ),
    "test_unit_parsing.py": Suite(
        "aac73b92524b434147bac54733310acd0eaf647821990419cfda58651493a37c",
        "from smartgis import area_units, distance",
        "from sa_agent import area_units, distance",
    ),
    "test_core_projection.py": Suite(
        "09939babb7f5ac32158bd3c086fc4f4759ae14d9573443d08a594af830b877f6",
        "from core.sg_crs.projected import ",
        "from sa_crs.plane import ",
    ),
    "test_core_zones.py": Suite(
        "244208e1a47e7eecbc71845067de23499ef76b0816ef4c8070023fb860de5553",
        "from core.sg_crs.zones import ",
        "from sa_crs.zones import ",
    ),
    "test_crs_declarations.py": Suite(
        "d71f69d78692d574e65fc3c892ac5863764d8195b47f2ef61b29050c520c4c6f",
        "from smartgis import crs_roles as roles",
        "from sa_crs import roles",
    ),
    "test_json_fields.py": Suite(
        "63bb6cfe469a6804ccbfd012e7313ca1dbb0f49e2ffcb3f64fe750a5d94e247d",
        "from smartgis.plan_contract import ",
        "from sa_spec.settings import ",
    ),
    "test_band_labels.py": Suite(
        "12e1d2949d0d12973729082da15421214511b47b85a4942ca75355dce433d2c3",
        "from smartgis import band_labels",
        "from sa_data import band_labels",
    ),
}


def read_blob(archive: Path, name: str) -> bytes:
    return subprocess.check_output(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(archive),
            "cat-file",
            "blob",
            f"{REVISION}:tests/{name}",
        ]
    )


def redirect(suite: Suite, raw: bytes) -> bytes:
    if hashlib.sha256(raw).hexdigest() != suite.digest:
        raise ValueError("归档测试与盘点版本不符。")
    for before, after in ((suite.old, suite.new), *suite.additional):
        if before.encode() not in raw:
            raise ValueError("未找到预期的导入语句。")
        raw = raw.replace(before.encode(), after.encode())
    return raw


def run(archive: Path) -> int:
    prepared = {name: redirect(suite, read_blob(archive, name)) for name, suite in SUITES.items()}
    core = Path(__file__).resolve().parents[1] / "core"
    with tempfile.TemporaryDirectory(prefix="smartapp-tests-") as tmp:
        root = Path(tmp)
        tests = root / "tests"
        tests.mkdir()
        if "test_core_formats.py" in prepared:
            # Its isolated interpreter ignores PYTHONPATH and inserts tests/.. itself.
            # Use the checked-out sources for that child, without importing the application.
            for package, target, names in (
                ("sa_data", root / "core" / "sa_data", ("__init__", "formats")),
                ("sa_spec", root / "sa_spec", ("__init__", "settings", "models", "zh")),
            ):
                target.mkdir(parents=True)
                for stem in names:
                    shutil.copyfile(core / package / (stem + ".py"), target / (stem + ".py"))
        for name, body in prepared.items():
            (tests / name).write_bytes(body)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
        env.update(
            PYTHONPATH=os.pathsep.join([str(core), tmp]),
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
        )
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider", *prepared],
            cwd=tests,
            env=env,
            check=False,
        ).returncode


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", required=True, type=Path, help="只读 Git 仓库目录")
    args = cli.parse_args()
    raise SystemExit(run(args.archive))
