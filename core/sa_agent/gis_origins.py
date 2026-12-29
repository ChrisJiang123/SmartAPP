"""Retain independent evidence for parcel selection and covered-area revisions."""

import re

from sa_crs.roles import VECTOR_EPSG
from sa_spec import zh
from sa_spec.buffer_preset import BUFFER_PRESET, delegation_clause
from sa_spec.models import Json
from sa_spec.provenance import verify_origins

from sa_agent.area_units import UNIT_PATTERN, canonical_unit
from sa_agent.buffer_request import EXPORT, SITE
from sa_agent.distance import RAW_DISTANCE, normalize
from sa_agent.origins import fragments


def gis_origins(
    params: Json, words: list[str], prior: Json, entries: list[Json], *, defaulted: bool = False
) -> Json:
    params = {k: v for k, v in params.items() if v is not None}
    if "radius" in params:
        params["radius"] = float(params["radius"])
    records = {k: v for k, v in prior.items() if k in params and v["value"] == params[k]}
    for word in words:
        text, offsets = fragments(word)

        def remember(
            key: str, m: re.Match[str], value: object, raw: str = word, indices: list[int] = offsets
        ) -> None:
            if key in params and params[key] == value:
                records[key] = {
                    "source": "user",
                    "turn": len(entries),
                    "value": params[key],
                    "quote": raw[indices[m.start()] : indices[m.end() - 1] + 1],
                }

        for code in VECTOR_EPSG.finditer(text):
            number = int(code["code"])
            if params.get("shared_crs") and not code["target"] and not code["source"]:
                remember("source", code, number)
                remember("epsg", code, number)
                remember("shared_crs", code, True)
            elif code["target"]:
                remember("epsg", code, number)
            elif code["source"]:
                remember("source", code, number)
            elif not code["shared"]:
                # A bare EPSG reply fills the outstanding role, even when the codes coincide.
                for key in ("source", "epsg"):
                    if key not in records and params.get(key) == number:
                        remember(key, code, number)
                        break

        without_codes = VECTOR_EPSG.sub(lambda m: " " * len(m[0]), text)
        for distance in re.finditer(rf"\d+(?:\.\d+)?万米|{RAW_DISTANCE}", without_codes):
            try:
                metres = normalize(distance[0])
                remember("radius", distance, float(metres.removesuffix("米")))
            except ValueError:
                continue
        for display in UNIT_PATTERN.finditer(text):
            remember("area_unit", display, canonical_unit(display[0]))
        for place in re.finditer(SITE, text):
            remember("site_label", place, place[0])
        for side, pattern in (
            ("east", "东(?:侧|边)?"),
            ("west", "西(?:侧|边)?"),
            ("all", "全部|所有|两边|不限"),
        ):
            if m := re.search(pattern, text):
                remember("side", m, side)
        if m := re.search(EXPORT, text):
            remember("export_uncovered" if m["which"] == "未覆盖" else "export_coverage", m, True)
        if m := re.search("csv点(?:表|位|坐标)", text):
            remember("sites_format", m, "csv")

    if defaulted and "radius" in params:
        records["radius"] = {
            "value": params["radius"],
            "source": "default",
            "reason": zh.BUFFER_PRESET if params["radius"] == BUFFER_PRESET else zh.DEFAULT_DISTANCE,
        }
        if params["radius"] == BUFFER_PRESET:
            if words and (quote := delegation_clause(entries[-1]["user"])):
                records["radius"]["delegation"] = {"turn": len(entries), "quote": quote}
            elif not words and "delegation" in prior.get("radius", {}):
                records["radius"]["delegation"] = prior["radius"]["delegation"]
    for key, value in params.items():
        if key in records:
            continue
        if key == "calculationCrs":
            source, reason = "inferred", zh.ORIGIN_METRIC
        elif key in zh.GIS_DEFAULTS and zh.GIS_DEFAULTS[key][0] == value:
            source, reason = "default", zh.GIS_DEFAULTS[key][1]
        elif key == "title":
            source, reason = "default", zh.ORIGIN_TITLE
        elif key == "unit":
            source, reason = "default", zh.ORIGIN_UNIT
        else:
            source, reason = "unknown", zh.ORIGIN_LEGACY
        records[key] = {"source": source, "reason": reason, "value": value}
    verify_origins(records, params, entries)
    return records
