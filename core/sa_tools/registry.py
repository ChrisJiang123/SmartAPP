from collections.abc import Callable
from dataclasses import dataclass

from pydantic import ValidationError
from sa_data.parcels import nearby
from sa_data.sample import example
from sa_spec.models import File, Issue, Json, Query, Reply


@dataclass(frozen=True)
class Command:
    name: str
    description: str
    handler: Callable[[Query, list[File], Callable[[int], None]], Reply]


COMMANDS = {
    "gis.near": Command("周边地块", "按距水源最近距离筛选地块，含边界，统计整块平面面积。", nearby)
}


def describe(command: str) -> Json:
    item = COMMANDS[command]
    return {
        "id": command,
        "name": item.name,
        "description": item.description,
        "schema": Query.model_json_schema(),
        "inputs": ["parcel", "water"],
        "outputs": ["map", "table"],
        "modifies": True,
        "deterministic": True,
        "resources": "O(features + vertices + spatial index candidates)",
        "defaults": {},
    }


def sample_files() -> list[File]:
    return example()


def execute(
    command: str, params: Json, files: list[File], step: Callable[[int], None] = lambda _: None
) -> Reply:
    if command not in COMMANDS:
        return Reply(error="command")
    try:
        query = Query.model_validate(params)
        return COMMANDS[command].handler(query, files, step)
    except ValidationError:
        return Reply(error="params")
    except Issue as exc:
        return Reply(error=str(exc))
    except (OverflowError, ArithmeticError, ValueError):
        return Reply(error="geometry")
