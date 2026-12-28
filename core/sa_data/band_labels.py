"""从当前影像的完整标签寻找唯一波段，不读取像元、猜测文件名或自动更改层序。"""

import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sa_spec import zh

REVIEW_METHOD = "band-labels/1"
ROLES = zh.BAND_ROLES
CODES = {"red_band": "b04", "nir_band": "b08"}
# Copernicus S2A L2A 波段表，引用与单位换算见 docs/migration/report.md。
# 精确匹配十进制元数据，不做邻近搜索，避免把窄近红外 B8A 当作 B08。
S2A_CENTERS_UM = {Decimal("0.6646"): "red_band", Decimal("0.8328"): "nir_band"}
ALIASES = {"red": "red_band", "红光": "red_band", "nir": "nir_band", "近红外": "nir_band"}
TAG_NAMES = {"name", "band_name", "bandname", "common_name", "description", "long_name"}
# 例如 B08 也可能标为全色。存在明确的其他用途时不能仅按名称推定为近红外。
OTHER_LABEL = re.compile(
    r"(?:red[ _-]?edge\d*|nir0?\d+|coastal|blue|green|yellow|pan(?:chromatic)?|"
    r"swir\d*|cirrus|thermal|qa|scl|红边\d*|蓝光|绿光|全色|短波红外|热红外)"
)


@dataclass
class BandMapping:
    names: list[list[str]]
    centers_um: dict[int, Decimal] = field(default_factory=dict)
    suggested: dict[str, int] = field(default_factory=dict)
    reason: str = ""
    missing: bool = False
    known: dict[str, int] = field(default_factory=dict)
    other: set[int] = field(default_factory=set)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    # JSON 默认保留最后一个同名字段，可能掩盖相互矛盾的中心波长或名称。
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate eo:bands field")
    return fields


def resolve(
    names: Sequence[Sequence[str]],
    tags: Mapping[str, str],
    eo_bands: str | None,
    *,
    named_pair: bool = False,
) -> BandMapping:
    """层号按文件顺序。先校验所有内嵌字段，再综合同层各处的标注。"""
    result = BandMapping([list(layer) for layer in names])
    platforms = {v.strip().casefold() for k, v in tags.items() if k.casefold() == "platform"}
    s2a = platforms == {"sentinel-2a"}
    entries = {tags.get("eo:bands"), eo_bands}
    if tags.get("eo", "").startswith("bands="):
        entries.add(tags["eo"][6:])
    entries.discard(None)
    if len(entries) > 1:
        result.reason = zh.BAND_VERSIONS
        return result
    embedded = next(iter(entries), None)
    if embedded is not None:
        try:
            bands = (
                json.loads(embedded, parse_float=Decimal, object_pairs_hook=_unique_fields)
                if len(embedded) <= 32768
                else None
            )
        except (ValueError, RecursionError, InvalidOperation):
            bands = None
        if (
            not isinstance(bands, list)
            or len(bands) != len(result.names)
            or not all(isinstance(b, dict) for b in bands)
        ):
            result.reason = zh.BAND_ENTRY_INVALID
            return result
        for index, (labels, entry) in enumerate(zip(result.names, bands, strict=True), 1):
            for key in ("name", "common_name"):
                if key not in entry:
                    continue
                if not isinstance(entry[key], str):
                    result.reason = zh.BAND_NAME_INVALID
                    return result
                labels.append(entry[key])
            if "center_wavelength" in entry and s2a:
                value = entry["center_wavelength"]
                if type(value) is int:
                    value = Decimal(value)
                if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
                    result.reason = zh.WAVELENGTH_INVALID.format(layer=index)
                    return result
                result.centers_um[index] = value
    result.suggested, result.reason = _match(result, named_pair, s2a)
    return result


def _match(metadata: BandMapping, named_pair: bool, s2a: bool) -> tuple[dict[str, int], str]:
    # 只接受完整、有限的标签组合。Red Edge、NIR08、B8A 和自由文本均不作别名。
    candidates: dict[str, list[int]] = {key: [] for key in ROLES}
    for index, labels in enumerate(metadata.names, 1):
        roles: set[str] = set()
        codes: set[str] = set()
        other = False
        unclear = False
        for value in labels:
            if len(value) > 96:
                unclear = True
                continue
            text = unicodedata.normalize("NFKC", value).lower().strip()
            if not text:
                continue
            if OTHER_LABEL.fullmatch(text):
                other = True
                continue
            parts = re.split(r"[\s_:()/、-]+", text.strip("()"))
            if any(OTHER_LABEL.fullmatch(p) for p in parts):
                other = True
                codes.update(p for p in parts if p in CODES.values())
                continue
            if not all(p in ALIASES or re.fullmatch(r"b\d{1,2}[a-z]?", p) for p in parts):
                unclear = True
                continue
            roles.update(ALIASES[p] for p in parts if p in ALIASES)
            codes.update(p for p in parts if p.startswith("b"))
        if len(roles) > 1 or len(codes) > 1:
            return {}, zh.BAND_CONFLICT.format(layer=index)
        if index in metadata.centers_um:
            wave_role = S2A_CENTERS_UM.get(metadata.centers_um[index])
            if wave_role is not None:
                if (
                    other
                    or unclear
                    or (roles and roles != {wave_role})
                    or (codes and codes != {CODES[wave_role]})
                ):
                    return {}, zh.WAVELENGTH_CONFLICT.format(layer=index)
                roles.add(wave_role)
                codes.add(CODES[wave_role])
            elif roles or codes.intersection(CODES.values()):
                return {}, zh.WAVELENGTH_CONFLICT.format(layer=index)
        matches = {key for key, code in CODES.items() if code in codes}
        # 不能用同层的短标签掩盖另一处未完整读懂的用途。无关层的备注不参与匹配。
        if unclear and (roles or matches):
            return {}, zh.BAND_UNCLEAR.format(layer=index)
        if roles and matches and roles != matches:
            if named_pair:
                return {}, zh.BAND_NAMED_CONFLICT.format(layer=index)
            if s2a:
                return {}, zh.BAND_SENSOR_CONFLICT.format(layer=index)
        if named_pair:
            # 不按编号推定其他传感器的用途。只有需求点名时才按 B04、B08 查找。
            roles = matches
        if roles and other:
            return {}, zh.BAND_OTHER.format(layer=index)
        if other:
            metadata.other.add(index)
        for role in roles:
            candidates[role].append(index)
    for role, indices in candidates.items():
        if len(indices) > 1:
            return {}, zh.BAND_DUPLICATE.format(role=ROLES[role])
    metadata.known = {role: indices[0] for role, indices in candidates.items() if indices}
    for role, indices in candidates.items():
        if not indices:
            name = CODES[role].upper() if named_pair else ROLES[role]
            metadata.missing = True
            return {}, zh.BAND_MISSING.format(name=name)
    return {k: v[0] for k, v in candidates.items()}, ""


def mismatch(suggested: Mapping[str, int], red: int, nir: int) -> str | None:
    if suggested and suggested != {"red_band": red, "nir_band": nir}:
        return zh.BAND_DISAGREEMENT.format(**suggested)
    return None
