"""A parameter claim belongs to one immutable version and one local conversation."""

from typing import Literal

from pydantic import Field, ValidationError

from sa_spec import zh
from sa_spec.buffer_preset import BUFFER_PRESET, delegation_clause
from sa_spec.models import Issue, Json, Strict
from sa_spec.phrases import confirms_number
from sa_spec.survey_phrases import confirms_survey


class Delegation(Strict):
    quote: str = Field(min_length=1)
    turn: int = Field(ge=1)


class Attribution(Strict):
    delegation: Delegation | None = None
    value: str | float | int | bool
    source: Literal["user", "inferred", "default", "unknown"]
    quote: str | None = Field(default=None, min_length=1)
    turn: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, min_length=1)


def version_turns(entries: list[Json]) -> dict[int, int]:
    """A later undo or redo can mention the same version but cannot supply its evidence."""
    turns: dict[int, int] = {}
    for i, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise Issue("integrity")
        number = entry.get("version")
        if type(number) is int and number > 0:
            turns.setdefault(number, i)
    return turns


def verify_origins(
    origins: Json, params: Json, entries: list[Json], *, through: int | None = None
) -> None:
    cutoff = len(entries) if through is None else through
    if through is not None and not 1 <= through <= len(entries):
        raise Issue("integrity")
    if not isinstance(origins, dict) or origins.keys() != params.keys():
        raise Issue("integrity")
    for name, value in params.items():
        try:
            item = Attribution.model_validate(origins[name])
        except ValidationError as exc:
            raise Issue("integrity") from exc
        if item.value != value or type(item.value) is not type(value):
            raise Issue("integrity")
        if proof := item.delegation:
            if (
                name != "radius"
                or item.source != "default"
                or value != BUFFER_PRESET
                or item.reason != zh.BUFFER_PRESET
                or proof.turn > cutoff
            ):
                raise Issue("integrity")
            statement = entries[proof.turn - 1].get("user")
            if not isinstance(statement, str) or delegation_clause(statement) != proof.quote:
                raise Issue("integrity")
        if item.source == "user":
            if not item.turn or item.turn > cutoff or not item.quote or item.reason:
                raise Issue("integrity")
            raw = entries[item.turn - 1].get("user")
            if (
                not isinstance(raw, str)
                or item.quote not in raw
                or not confirms_number(name, value, item.quote, raw)
                or not confirms_survey(
                    name, value, item.quote, raw, spatial="variant" in params or "target_epsg" in params
                )
            ):
                raise Issue("integrity")
        elif not item.reason or item.quote or item.turn:
            raise Issue("integrity")


def resolved_params(result: Json) -> Json:
    params = dict(result["query"])
    if result.get("analysis") in ("near", "buffer") and not params.get("epsg"):
        params["calculationCrs"] = result["crs"]
    if result.get("analysis") == "projection":
        params["sourceCrs"] = result["sourceCrs"]
    if "zonal" in result and params.get("source") is None:
        params["source"] = result["sourceCrs"]
    return params
