"""Spatial roles, transform conventions and height references in the user's original wording."""

import re
from collections.abc import Iterator

from sa_spec.phrases import fragments

COMMON_EPSG = r"epsg:?([1-9][0-9]{3,4})(?!\d)"
ROLE_CODE = r"(源|参考|目标)(?:点)?(?:坐标系|投影)?(?:为|是)?epsg:?([1-9]\d{3,4})(?!\d)"
METHODS = {
    "position_vector": r"位置矢量法?|位置向量法?",
    "coordinate_frame": r"坐标框架法?|坐标系旋转法?",
    "translation_scale": r"三平移(?:和|加)?一尺度差?",
}
DATUM = r"1985国家高程基准|椭球高|同一项目独立高程"


def plane_codes(clean: str) -> Iterator[re.Match[str]]:
    # Preserve offsets and keep the height datum's year separate from the projection code.
    projected = re.sub(DATUM, lambda m: " " * len(m[0]), clean)
    return re.finditer(COMMON_EPSG, projected)


def confirms_plane_code(value: object, quote: str, raw: str) -> bool:
    clean, offsets = fragments(raw)
    if re.fullmatch(r"[1-9][0-9]{3,4}", clean):
        return int(clean) == value and raw[offsets[0] : offsets[-1] + 1] == quote
    return any(
        int(code[1]) == value
        and raw[offsets[code.start()] : offsets[code.end() - 1] + 1] == quote
        and not re.match(r"\.\d|米|公里|千米|(?:km|m)(?![a-z])", clean[code.end() :])
        for code in plane_codes(clean)
    )


def survey_fields(clean: str, *, spatial: bool) -> Iterator[tuple[str, re.Match[str], str | int]]:
    if spatial:
        for code in re.finditer(ROLE_CODE, clean):
            yield "epsg" if code[1] == "源" else "target_epsg", code, int(code[2])
        for name, pattern in METHODS.items():
            if match := re.search(pattern, clean):
                yield "variant", match, name
    if match := re.search(DATUM + "|大地高", clean):
        datum = {"大地高": "椭球高", "1985国家高程基准": "1985 国家高程基准"}.get(match[0], match[0])
        yield "datum", match, datum


def confirms_survey(name: str, value: object, quote: str, raw: str, *, spatial: bool) -> bool:
    if name != "datum" and not (spatial and name in {"epsg", "target_epsg", "variant"}):
        return True
    clean, offsets = fragments(raw)
    return any(
        key == name
        and parsed == value
        and raw[offsets[match.start()] : offsets[match.end() - 1] + 1] == quote
        for key, match, parsed in survey_fields(clean, spatial=spatial)
    )
