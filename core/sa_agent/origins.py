"""Shared exact quotation and per-version parameter validation."""

import unicodedata

from sa_spec import zh
from sa_spec.models import Issue, Json
from sa_spec.provenance import resolved_params, verify_origins


def fragments(text: str) -> tuple[str, list[int]]:
    # Retain offsets so a full-width number or spaced EPSG survives a round trip.
    chars, positions = [], []
    for index, char in enumerate(text):
        for token in unicodedata.normalize("NFKC", char).lower():
            if not token.isspace():
                chars.append(token)
                positions.append(index)
    return "".join(chars), positions


def complete_origins(
    result: Json, query: Json, records: Json, previous: Json | None, entries: list[Json]
) -> Json:
    params = resolved_params(result)
    origins = dict(records)
    for key, value in params.items():
        if key in origins:
            continue
        if key == "title" and key not in query:
            source, reason = "default", zh.ORIGIN_TITLE
        elif key == "source" and query[key] is None:
            label = zh.ZONAL_GPKG if result.get("zonalReference") == "gpkg" else zh.ZONAL_PRJ
            source, reason = "inferred", label.format(code=value)
        elif key in result.get("bandSources", {}) and result["bandSources"][key] != "user":
            source, reason = "inferred", zh.BAND_ORIGINS[result["bandSources"][key]]
        elif previous and "origins" not in previous and resolved_params(previous).get(key) == value:
            source, reason = "unknown", zh.ORIGIN_LEGACY
        else:
            raise Issue("integrity")
        origins[key] = {"source": source, "reason": reason, "value": value}
    verify_origins(origins, params, entries)
    return origins
