"""Bind survey parameters to the accepted utterance, never a rejected suggestion."""

import re

from sa_spec import zh
from sa_spec.models import File, Json
from sa_spec.provenance import verify_origins

from sa_agent.origins import fragments
from sa_agent.spatial_request import CODE as ROLE_CODE
from sa_agent.spatial_request import METHODS, MODEL
from sa_agent.survey_request import CODE, DATUM


def survey_origins(
    query: Json,
    files: list[File],
    prior: Json,
    entries: list[Json],
    *,
    retrying: bool,
) -> Json:
    params = {k: v for k, v in query.items() if k not in ("model", "title") and v is not None}
    spatial = "variant" in query or "model" in query
    attributes: Json = {}
    if not spatial and len(files) == 1:
        attributes = {"epsg": files[0].source_epsg, "datum": files[0].height_datum}
        for k, v in attributes.items():
            if v is not None:
                params.setdefault(k, v)

    word = entries[-1]["user"]
    clean, offsets = fragments(word)
    resume = retrying or (spatial and prior.get("spatialPending") and not re.search(MODEL, clean))
    previous = prior.get("pendingOrigins", {}) if resume else {}
    records = {k: v for k, v in previous.items() if k in params and v["value"] == params[k]}

    def mark(name: str, match: re.Match[str], value: str | int) -> None:
        if params.get(name) == value:
            records[name] = {
                "source": "user",
                "turn": len(entries),
                "value": value,
                "quote": word[offsets[match.start()] : offsets[match.end() - 1] + 1],
            }

    if spatial:
        for code in re.finditer(ROLE_CODE, clean):
            mark("epsg" if code[1] == "源" else "target_epsg", code, int(code[2]))
        for name, pat in METHODS.items():
            if match := re.search(pat, clean):
                mark("variant", match, name)
    else:
        # Keep offsets into the original utterance even when the year touches the code
        # in the compact form used by fragments().
        projected = re.sub(DATUM, lambda m: " " * len(m[0]), clean)
        for code in re.finditer(CODE, projected):
            mark("epsg", code, int(code[1]))
        if (
            retrying
            and prior.get("choiceKind") == "source_epsg"
            and (match := re.fullmatch(r"\d{4,5}", clean))
        ):
            mark("epsg", match, int(match[0]))
    if match := re.search(DATUM + "|大地高", clean):
        datum = {"大地高": "椭球高", "1985国家高程基准": "1985 国家高程基准"}.get(match[0], match[0])
        mark("datum", match, datum)
    for key, value in params.items():
        if key in records:
            continue
        if attributes.get(key) == value and not (resume and "pendingOrigins" not in prior):
            records[key] = {"source": "inferred", "value": value, "reason": zh.ORIGIN_ATTACHED}
        else:
            records[key] = {"source": "unknown", "value": value, "reason": zh.ORIGIN_LEGACY}
    verify_origins(records, params, entries)
    return records
