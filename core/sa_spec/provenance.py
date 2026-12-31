"""A parameter claim belongs to one immutable version and one local conversation."""

import re
from decimal import Decimal
from typing import Literal

from pydantic import Field, ValidationError

from sa_spec import zh
from sa_spec.band_phrases import confirms_band
from sa_spec.buffer_preset import BUFFER_PRESET, delegation_clause
from sa_spec.distance import normalize
from sa_spec.models import Issue, Json, Strict
from sa_spec.phrases import LIMIT, VECTOR_EPSG, confirms_number, confirms_parcel_code, fragments
from sa_spec.survey_phrases import confirms_plane_code, confirms_survey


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


def _confirms_buffer_grid(name: str, quote: str, raw: str, params: Json) -> bool:
    if "side" not in params or name not in ("source", "epsg", "shared_crs"):
        return True
    # The two projections may be identical. A correct number alone does not prove its role.
    parts = (raw, *raw.splitlines()) if "\n" in raw else (raw,)
    for part in parts:
        clean, offsets = fragments(part)
        for match in VECTOR_EPSG.finditer(clean):
            if part[offsets[match.start()] : offsets[match.end() - 1] + 1] != quote:
                continue
            code = int(match["code"])
            if params.get("shared_crs"):
                return (
                    not (match["target"] or match["source"])
                    and params.get("source") == params.get("epsg") == code
                )
            if match["shared"] or name == "shared_crs" or code != params[name]:
                continue
            # A bare EPSG reply is also legal when the other role was already filled.
            return not match["target" if name == "source" else "source"]
    return False


def verify_origins(
    origins: Json,
    params: Json,
    entries: list[Json],
    *,
    through: int | None = None,
    spatial_pending: bool = False,
) -> None:
    spatial = spatial_pending or "variant" in params or "target_epsg" in params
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
                or not _confirms_buffer_grid(name, item.quote, raw, params)
                or (
                    name == "source"
                    and ("threshold" in params or "band" in params)
                    and not confirms_parcel_code(value, item.quote, raw)
                )
                or not confirms_band(name, value, item.quote, raw)
                or not confirms_number(name, value, item.quote, raw)
                or (
                    name == "epsg"
                    and "datum" in params
                    and not spatial
                    and not confirms_plane_code(value, item.quote, raw)
                )
                or not confirms_survey(name, value, item.quote, raw, spatial=spatial)
            ):
                raise Issue("integrity")
        elif not item.reason or item.quote or item.turn:
            raise Issue("integrity")


def rounded_radius(origins: Json) -> bool:
    """Recover the verified distance in metres without rounding it to a float."""
    item = origins.get("radius")
    if not item or item.get("source") != "user":
        return False
    clean, _ = fragments(item["quote"])
    metres = normalize(clean).removesuffix("米")
    return Decimal(metres) != Decimal(str(item["value"]))


def rounded_threshold(origins: Json) -> bool:
    """Compare a verified original quote to the number recorded for computation."""
    item = origins.get("threshold")
    if not item or item.get("source") != "user":
        return False
    clean, _ = fragments(item["quote"])
    match = re.fullmatch(LIMIT, clean)
    if not match:
        raise Issue("integrity")
    return Decimal(match[1]) != Decimal(str(item["value"]))


def resolved_params(result: Json) -> Json:
    params = dict(result["query"])
    if result.get("analysis") in ("near", "buffer") and not params.get("epsg"):
        params["calculationCrs"] = result["crs"]
    if result.get("analysis") == "projection":
        params["sourceCrs"] = result["sourceCrs"]
    if "zonal" in result and params.get("source") is None:
        params["source"] = result["sourceCrs"]
    return params
