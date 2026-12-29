"""通用 CSV 写出、标识符和 GeoJSON 文件解码。调用方负责图层语义及错误文案。"""

import csv
import io
import json
import math
from collections.abc import Iterable
from typing import Any, Never, overload

from sa_spec import zh
from sa_spec.models import DetailedIssue
from sa_spec.settings import DuplicateField, unique_object

__all__ = [
    "CSV_ID_METHOD",
    "DuplicateField",
    "IdentifierTypeError",
    "InvalidCollection",
    "InvalidGeoJSON",
    "InvalidIdentifier",
    "InvalidProperties",
    "check_id",
    "csv_bytes",
    "csv_cell",
    "decode_geojson",
    "needs_escape",
    "read_geojson",
    "unique_object",
]

CSV_ID_METHOD = "csv-id/1"


def needs_escape(value: str) -> bool:
    # 公式前缀和原有单引号共用一条转义规则，按文本读取后恰好移除一枚即可还原。
    return value.lstrip().startswith(("=", "+", "-", "@", "'"))


@overload
def csv_cell(value: str) -> str: ...


@overload
def csv_cell(value: object) -> object: ...


def csv_cell(value: object) -> object:
    if isinstance(value, str) and needs_escape(value):
        return "'" + value
    return value


def csv_bytes(header: Iterable[str], rows: Iterable[Iterable[object]]) -> bytes:
    stream = io.StringIO(newline="")
    w = csv.writer(stream)
    # 动态表头也是文本单元格，不能绕过与明细相同的前缀处理。
    w.writerow(csv_cell(label) for label in header)
    for row in rows:
        w.writerow([csv_cell(value) for value in row])
    return stream.getvalue().encode("utf-8-sig")


class IdentifierTypeError(TypeError):
    """编号不是文本或整数。布尔值不能当作整数。"""


class InvalidIdentifier(ValueError):
    """编号为空、过长或含不可打印字符。"""


def check_id(value: object) -> str:
    """保留文本编号的前导零。长度限制沿用工作室的 80 个可打印字符。"""
    if type(value) not in (str, int):
        raise IdentifierTypeError
    try:
        text = str(value).strip()
    except ValueError:
        # 超长整数可能先触发 Python 的十进制转换限制。保留解释器保护。
        raise InvalidIdentifier from None
    if not 1 <= len(text) <= 80 or not text.isprintable():
        raise InvalidIdentifier
    return text


class InvalidGeoJSON(ValueError):
    """GeoJSON 无法解码或集合结构无效。"""


class InvalidCollection(InvalidGeoJSON):
    """不是带有 features 数组的 FeatureCollection。"""


class InvalidProperties(InvalidGeoJSON):
    """只传递要素位置，不带出属性内容。"""

    def __init__(self, position: int) -> None:
        super().__init__(position)
        self.position = position


def _reject_constant(_: str) -> Never:
    raise InvalidGeoJSON


def _finite(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise InvalidGeoJSON
    return value


def read_geojson(raw: bytes | str, *, parcel: bool | None, name: str = "") -> dict[str, Any]:
    """Use a role only when it is known before geometry parsing."""
    try:
        return decode_geojson(raw)
    except DuplicateField:
        label = zh.JSON_ROLES[parcel]
        raise DetailedIssue("field_repeat", zh.JSON_REPEAT.format(role=label, name=name)) from None


def decode_geojson(raw: bytes | str) -> dict[str, Any]:
    """逐对象核对重复字段，保留集合顺序。几何、坐标系和编号交给图层读入器。"""
    try:
        text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw.removeprefix("\ufeff")
        data: object = json.loads(
            text, object_pairs_hook=unique_object, parse_constant=_reject_constant, parse_float=_finite
        )
    except DuplicateField:
        raise
    except (ValueError, RecursionError):
        raise InvalidGeoJSON from None
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise InvalidCollection
    features = data.get("features")
    if not isinstance(features, list):
        raise InvalidCollection
    for position, item in enumerate(features, 1):
        if isinstance(item, dict):
            # []、false、0 和空串都不能当作缺省属性，否则可能误用顺序号。
            properties = item.get("properties")
            if properties is not None and not isinstance(properties, dict):
                raise InvalidProperties(position)
    return data
