"""拒绝重复 JSON 字段，确保每个设置只有一个值。"""

import json

from sa_spec.models import Issue, Json


class DuplicateField(ValueError):
    """同一 JSON 对象含重复字段。异常不携带输入内容。"""


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """解码后按对象核对名称，包括使用转义写出的同名字段。"""
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise DuplicateField
    return obj


def read_settings(raw: bytes) -> Json:
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except RecursionError as exc:
        raise ValueError from exc
    if not isinstance(data, dict):
        raise Issue("params")
    return data
