"""Record projection choices independently from the source-coordinate question."""

import re

from sa_spec import zh
from sa_spec.models import File, Json
from sa_spec.provenance import resolved_params, verify_origins

from sa_agent.coordinates import CENTRE, LOCAL_FIELDS, PREFIX, SIX, STRIP, ZONE
from sa_agent.origins import fragments


def quote(word: str, offsets: list[int], m: re.Match[str]) -> str:
    return word[offsets[m.start()] : offsets[m.end() - 1] + 1]


def projection_origins(
    query: Json,
    words: list[str],
    last: Json,
    current: Json | None,
    entries: list[Json],
    files: list[File],
    *,
    retrying: bool,
) -> Json:
    if retrying or ((last.get("askMeridian") or last.get("askUtm")) and not files):
        prior = last.get("pendingOrigins", {})
    elif current and current.get("analysis") == "projection" and not files:
        prior = current.get("origins", {})
    else:
        prior = {}
    records = {
        k: v for k, v in prior.items() if k == "sourceCrs" or (k in query and v["value"] == query[k])
    }
    turn = len(entries)

    def explicit(key: str, quote: str, value: object) -> None:
        records[key] = {"value": value, "source": "user", "quote": quote, "turn": turn}

    if retrying and last.get("choiceKind") == "source_epsg" and len(files) == 1 and files[0].source_epsg:
        explicit("sourceCrs", entries[-1]["user"].strip(), files[0].source_epsg)
    for word in [] if retrying else words:
        clean, offsets = fragments(word)
        clean = clean.rstrip("。！？!?")

        if "central" in query:
            if "自定义" in clean:
                records.pop("title", None)
            for field, pattern in LOCAL_FIELDS.items():
                if matched := re.search(pattern, clean):
                    explicit(field, quote(word, offsets, matched), query[field])
            continue
        code = re.search(r"epsg:?[1-9]\d{3,4}", clean)
        suffix = re.search(PREFIX + "$", clean)
        strip = re.search(SIX if query.get("width") == 6 else STRIP, clean)
        if query.get("width") == 6 and (evidence := code or strip):
            explicit("width", quote(word, offsets, evidence), 6)
        if code or strip or "target" in query:
            records.pop("title", None)
        if "target" in query:
            explicit("target", quote(word, offsets, code) if code else word.strip(), query["target"])
        if "meridian" in query:
            body = clean[: suffix.start()].rstrip(",") if suffix else clean
            centre = re.search(rf"(?:{CENTRE}|{ZONE})$", body)
            if central := code or centre:
                explicit("meridian", quote(word, offsets, central), query["meridian"])
        if "prefix" in query:
            if requested := suffix or code:
                explicit("prefix", quote(word, offsets, requested), query["prefix"])
            elif (strip or "prefix" not in records) and not query["prefix"]:
                records["prefix"] = {
                    "source": "default",
                    "reason": zh.SIX_DEFAULT if query.get("width") == 6 else zh.ORIGIN_PREFIX,
                    "value": False,
                }
    for name, value in query.items():
        if name in records:
            continue
        if name == "title" and not retrying:
            records[name] = {"source": "default", "reason": zh.ORIGIN_TITLE, "value": value}
        else:
            records[name] = {"source": "unknown", "reason": zh.ORIGIN_LEGACY, "value": value}
    values = dict(query)
    if "sourceCrs" in records:
        values["sourceCrs"] = records["sourceCrs"]["value"]
    verify_origins(records, values, entries)
    return records


def projection_proof(result: Json, records: Json, entries: list[Json]) -> Json:
    params = resolved_params(result)
    if "sourceCrs" not in records:
        records["sourceCrs"] = {
            "source": "inferred",
            "reason": zh.ORIGIN_POINT_LAYER,
            "value": params["sourceCrs"],
        }
    verify_origins(records, params, entries)
    return records
