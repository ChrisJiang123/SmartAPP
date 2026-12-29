"""Match the exact text for an explicit band assignment, a product pair or a review."""

import re
from collections.abc import Iterator

from sa_spec.phrases import fragments

REVIEW = r"(?:我)?已(?:核对产品说明|核实波段用途)"
ROLE = r"(?:红光|近红外)"
INDEX = r"(?:[1-9][0-9]{0,4})"
LEVEL = r"(?:波段|层)"
BAND = rf"(?:{ROLE}(?:波段)?(?:为|是|用|:)?第?{INDEX}{LEVEL}?|第?{INDEX}{LEVEL}(?:为|是|的|:)?{ROLE})"
CONNECTOR = r"(?:和|及|与|、|,)"
PAIR = rf"{BAND}{CONNECTOR}{BAND}"
RED_CODE = r"(?:红光|(?<![a-z])red)(?:为|是|:)?b04"
NIR_CODE = r"(?:近红外|(?<![a-z])nir)(?:为|是|:)?b08"
NAMED_PAIR = (
    rf"(?:{RED_CODE}{CONNECTOR}{NIR_CODE}|{NIR_CODE}{CONNECTOR}{RED_CODE}"
    rf"|b04{CONNECTOR}b08|b08{CONNECTOR}b04)"
)


def band_phrases(raw: str) -> Iterator[tuple[str, int | bool, str]]:
    clean, offsets = fragments(raw)
    if reviewed := re.match(REVIEW, clean):
        yield "reviewed_bands", True, raw[offsets[0] : offsets[reviewed.end() - 1] + 1]
    for match in re.finditer(rf"(?P<named>{NAMED_PAIR})|{BAND}", clean):
        if match.start() and clean[match.start()].isdigit() and clean[match.start() - 1].isdigit():
            continue
        if (
            match.end() < len(clean)
            and clean[match.end() - 1].isdigit()
            and clean[match.end()].isdigit()
        ):
            continue
        quote = raw[offsets[match.start()] : offsets[match.end() - 1] + 1]
        if match["named"]:
            yield "named_pair", True, quote
        else:
            role = "red_band" if "红光" in match[0] else "nir_band"
            yield role, int(re.findall(INDEX, match[0])[0]), quote


def confirms_band(name: str, value: object, quote: str, raw: str) -> bool:
    if name not in ("red_band", "nir_band", "named_pair", "reviewed_bands"):
        return True
    parts = (raw, *raw.splitlines()) if "\n" in raw else (raw,)
    return any(
        role == name and type(number) is type(value) and number == value and phrase == quote
        for part in parts
        for role, number, phrase in band_phrases(part)
    )
