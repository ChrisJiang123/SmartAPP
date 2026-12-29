"""Keep the original words for each scene parameter, including follow-up answers."""

import re
import unicodedata

from sa_spec import zh
from sa_spec.models import Json
from sa_spec.provenance import verify_origins

from sa_agent.change import BAND, LIMIT
from sa_agent.origins import fragments
from sa_agent.vegetation import BAND as VEGETATION_BAND
from sa_agent.vegetation import INDEX, REVIEW


def request_origins(query: Json, words: list[str], turn: int, prior: Json, rename: bool) -> Json:
    records = {k: v for k, v in prior.items() if k in query and v["value"] == query[k]}
    for word in words:
        if rename:
            if query["title"] not in unicodedata.normalize("NFKC", word):
                continue
            records["title"] = {"source": "user", "value": query["title"], "turn": turn, "quote": word}
            continue
        normalized, offsets = fragments(word)
        for key, pattern in (
            ("band", BAND),
            ("threshold", LIMIT),
            ("source", r"epsg:?([1-9]\d{3,4})(?!\d)"),
        ):
            match = re.search(pattern, normalized)
            if not match:
                continue
            number = next(v for v in match.groups() if v is not None)
            if query.get(key) != float(number):
                continue
            records[key] = {
                "source": "user",
                "value": query[key],
                "quote": word[offsets[match.start()] : offsets[match.end() - 1] + 1],
                "turn": turn,
            }
    return records


def band_origins(query: Json, words: list[str], prior: Json, entries: list[Json]) -> Json:
    records = {k: v for k, v in prior.items() if k in query and v["value"] == query[k]}
    for word in words:
        normalized, offsets = fragments(word)
        if query.get("reviewed_bands") and (confirmation := re.match(REVIEW, normalized)):
            records["reviewed_bands"] = {
                "source": "user",
                "value": True,
                "quote": word[offsets[0] : offsets[confirmation.end() - 1] + 1],
                "turn": len(entries),
            }
        for match in re.finditer(rf"{VEGETATION_BAND}|b04(?:和|与|、)b08", normalized):
            if match[0].startswith("b04"):
                key = "named_pair"
                value: int | bool = True
            else:
                key = "red_band" if "红光" in match[0] else "nir_band"
                value = int(re.findall(INDEX, match[0])[0])
            if query.get(key) == value:
                records[key] = {
                    "source": "user",
                    "value": value,
                    "quote": word[offsets[match.start()] : offsets[match.end() - 1] + 1],
                    "turn": len(entries),
                }
    for key, value in query.items():
        if key not in records:
            records[key] = {"source": "unknown", "reason": zh.ORIGIN_LEGACY, "value": value}
    verify_origins(records, query, entries)
    return records
