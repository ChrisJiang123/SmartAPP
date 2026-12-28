"""Rehearse paired, externally supplied coordinate checks in a fresh disposable project."""

import argparse
import json
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sa_agent.work import Service
from sa_spec.models import File, Issue
from sa_tools.project import Project, fingerprint
from test_csv_points import table
from test_gis import layer
from test_lineage import run
from test_survey import survey_points


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, str_min_length=1)


class EN(Model):
    E: float
    N: float


class Case(Model):
    id: str
    group: str
    reference: str
    input: Literal["parcels", "survey_source", "survey_reference", "point", "csv"]
    source: int
    target: int
    valid: EN
    invalid: EN
    must_mention: list[str] = Field(min_length=1)


def materialize(case: Case, coord: EN) -> tuple[str, str, list[File]]:
    e, n = coord.E, coord.N
    if case.input == "parcels":
        if case.source != case.target:
            raise ValueError("parcel CRS")
        ring = [[e, n], [e + 10, n], [e + 10, n + 10], [e, n + 10], [e, n]]
        anchor = case.valid
        return (
            "gis.near",
            "查水源500米以内的地块",
            [
                layer("地块", "Polygon", [[ring]], case.source),
                layer("水源", "Point", [[anchor.E, anchor.N]], case.source),
            ],
        )
    if case.input.startswith("survey_"):
        if case.source != case.target or case.source != 4547:
            raise ValueError("survey CRS")
        rows = survey_points().splitlines()
        index = 2 if case.input == "survey_source" else 5
        columns = rows[-1].split(",")
        columns[index : index + 2] = [str(e), str(n)]
        rows[-1] = ",".join(columns)
        return "survey.fit", "求四参数，EPSG:4547，椭球高", [table("\n".join(rows))]
    if case.input == "csv":
        header = "lon,lat" if case.source in (4326, 4490) else "E,N"
        doc = table(f"id,{header},EPSG\nP01,{e},{n},{case.source}")
    else:
        doc = layer("测点", "Point", [[e, n]], case.source)
    if case.target == 3857:
        return "crs.web", "投影到网页墨卡托", [doc]
    return "crs.project", f"投影至EPSG:{case.target}", [doc]


def read_cases(file: Path) -> list[Case]:
    cases = [Case.model_validate_json(line) for line in file.read_text("utf-8-sig").splitlines()]
    if len(cases) != 12 or len({r.id for r in cases}) != len(cases):
        raise ValueError("expected 12 distinct cases")
    if any(item.valid == item.invalid for item in cases):
        raise ValueError("unchanged coordinates")
    return cases


def check(app: Service, case: Case) -> str:
    k = app.db.create()
    name, phrase, good = materialize(case, case.valid)
    original = fingerprint(good)
    valid = run(app, k, phrase, good)["current"]
    if not valid or valid["version"] != 1 or valid["crs"] != case.target:
        raise Issue("integrity")
    _, _, bad = materialize(case, case.invalid)
    state = run(app, k, phrase, bad)
    entry = state["entries"][-1]
    messages = [entry["answer"], *entry.get("problems", []), *entry.get("notices", [])]
    if state["current"] != valid or any(
        not any(word in msg for msg in messages) for word in case.must_mention
    ):
        raise Issue("integrity")
    record = app.db.lineage(k, 1)[0]
    if name != record["command"] or [f["sha256"] for f in record["sources"]] != [
        f["sha256"] for f in original
    ]:
        raise Issue("integrity")
    return k


def rehearse(file: Path, destination: Path) -> dict:
    if destination.suffix != ".smartapp":
        raise ValueError("expected .smartapp")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    data = file.read_bytes()
    cases = read_cases(file)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        temp = Path(folder) / "coordinates.smartapp"
        app = Service(Project(temp))
        keys = []
        for index, case in enumerate(cases, 1):
            try:
                keys.append(check(app, case))
            except Issue as exc:
                raise ValueError(f"case {index}") from exc
        reopened = Service(Project(temp))
        for k in keys:
            entry = run(reopened, k, "核对本次对话")["entries"][-1]
            if entry.get("audit", {}).get("versions") != 1:
                raise Issue("integrity")
        if file.read_bytes() != data:
            raise Issue("integrity")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        temp.rename(destination)
    return {"accepted": len(keys), "blocked": len(keys), "matched": len(keys), "chats": keys}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(rehearse(args.file, args.destination)))
