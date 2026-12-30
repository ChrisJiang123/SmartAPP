"""Read template keys and filenames from the archive, then inspect current jobs and ZIPs."""

import argparse
import ast
import base64
import hashlib
import io
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from replay_professional import DIGESTS
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import describe, execute
from test_change import Q, pair
from test_lineage import run
from test_ndvi import scene
from test_survey import sample
from test_uncovered import dataset
from test_zonal import PARAMS, parcels

from tools.replay_migrated import REVISION

TEMPLATE = "smartgis/plan_templates.py"
COMMANDS = {
    "vector": "gis.buffer",
    "survey": "survey.fit",
    "raster": "rs.change",
    "raster_zonal": "rs.zonal",
    "raster_ndvi": "rs.ndvi",
}
type Definition = tuple[list[str], list[str], tuple[str, ...]]


def entry(node: ast.expr, key: str) -> ast.expr:
    assert isinstance(node, ast.Dict)
    (item,) = [
        v
        for k, v in zip(node.keys, node.values, strict=True)
        if isinstance(k, ast.Constant) and k.value == key
    ]
    return item


def templates(raw: bytes) -> dict[str, Definition]:
    if hashlib.sha256(raw).hexdigest() != DIGESTS[TEMPLATE]:
        raise ValueError("归档摘要不符")
    # Read only the data declarations. Do not load the old package or evaluate its call expressions.
    defs = {}
    for item in ast.parse(raw.decode("utf8")).body:
        if (
            isinstance(item, ast.Assign)
            and len(item.targets) == 1
            and isinstance(item.targets[0], ast.Name)
        ):
            defs[item.targets[0].id] = item.value
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            defs[item.target.id] = item.value

    def field(node: ast.expr) -> str:
        if isinstance(node, ast.Dict):
            return str(ast.literal_eval(entry(node, "key")))
        if isinstance(node, ast.Name):
            return field(defs[node.id])
        assert isinstance(node, ast.Call)
        if isinstance(node.func, ast.Attribute):
            assert node.func.attr == "copy"
            return field(node.func.value)
        assert isinstance(node.func, ast.Name) and node.func.id == "number"
        return str(ast.literal_eval(node.args[0]))

    def literal(node: ast.expr) -> str:
        return str(ast.literal_eval(defs[node.id] if isinstance(node, ast.Name) else node))

    def names(node: ast.expr) -> tuple[str, ...]:
        if isinstance(node, ast.Name):
            return names(defs[node.id])
        assert isinstance(node, ast.Tuple)
        return tuple(
            s
            for elem in node.elts
            for s in (names(elem.value) if isinstance(elem, ast.Starred) else (literal(elem),))
        )

    out: dict[str, Definition] = {}
    files = defs["DELIVERABLES"]
    requirements = {literal(k): names(v) for k, v in zip(files.keys, files.values, strict=True)}
    for goal in COMMANDS:
        if goal == "raster_ndvi":
            spec = defs["NDVI_TEMPLATE"]
        elif goal == "raster_zonal":
            spec = defs["ZONAL_TEMPLATE"]
        else:
            spec = entry(defs["CATALOG"], goal)
        roles = []
        fields = []
        for column in ("files", "fields"):
            values = entry(spec, column)
            assert isinstance(values, ast.List)
            for row in values.elts:
                if isinstance(row, ast.Starred):
                    assert goal == "raster_zonal" and isinstance(row.value, ast.Call)
                    assert ast.unparse(row.value.args[0]) == f"CATALOG['raster']['{column}']"
                    (roles if column == "files" else fields).extend(
                        out["raster"][0 if column == "files" else 1]
                    )
                elif column == "files":
                    roles.append(ast.literal_eval(row)[0])
                else:
                    fields.append(field(row))
        out[goal] = roles, fields, requirements[goal]
    assert set(out) == set(requirements)
    return out


def check_inputs(goal: str, roles: list[str], fields: list[str]) -> None:
    info = describe(COMMANDS[goal])
    # Sites can be points, paths or areas. Match by role, not by filename.
    aliases = {
        "vector": {"sites": "water", "parcels": "parcel"},
        "survey": {"points": "survey_table"},
        "raster_ndvi": {"image": "raster"},
    }
    current = [aliases.get(goal, {}).get(name, name) for name in roles]
    assert sorted(current) == sorted(info["inputs"])
    if goal.startswith("raster"):
        assert current == info["inputs"]
    properties = info["schema"]["properties"]
    assert fields and len(fields) == len(set(fields))
    for name in fields:
        assert properties.get(name, {}).get("description")


def export(root: Path, goal: str) -> bytes:
    if goal == "raster":
        response = execute("rs.change", Q, pair())
    elif goal == "raster_zonal":
        area = parcels([(0, -20, 15, 0), (15, -20, 40, 0)])
        response = execute("rs.zonal", PARAMS, [*pair(), area])
    else:
        service = Service(Project(root / f"{goal}.smartapp"))
        chat = service.db.create()
        if goal == "vector":
            text, files, command = "半径10米缓冲区", dataset(), "gis.buffer_archive"
        elif goal == "survey":
            text, files, command = "求四参数，EPSG:4547，椭球高", [sample()], "survey.archive"
        else:
            assert goal == "raster_ndvi"
            text, files, command = (
                "算一下植被指数",
                [scene(red=[[1, 2], [3, 4]], nir=[[2, 3], [4, 5]])],
                "rs.ndvi_archive",
            )
        result = run(service, chat, text, files)
        assert result["current"] and result["current"]["version"] == 1
        assert "zip" in describe(command)["outputs"]
        response = execute(command, {}, [], workspace=ProjectRef(service.db.path, chat))
    assert not response.error and not response.choice
    return base64.b64decode(response.result["archive"], validate=True)


def check_files(data: bytes, required: tuple[str, ...], extra: tuple[str, ...]) -> None:
    with ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None and all(i.file_size > 0 for i in z.infolist())
        assert sorted(z.namelist()) == sorted((*required, *extra))


def verify(archive: Path) -> None:
    raw = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{TEMPLATE}"]
    )
    with tempfile.TemporaryDirectory(prefix="smartapp-outputs-") as tmp:
        for goal, (roles, fields, required) in templates(raw).items():
            check_inputs(goal, roles, fields)
            extra = ("zonal_balance.csv",) if goal == "raster_zonal" else ()
            check_files(export(Path(tmp), goal), required, extra)
            print(goal, len(roles), len(fields), len(required), len(extra))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    verify(cli.parse_args().archive)
