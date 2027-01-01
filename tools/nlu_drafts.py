"""Build reviewable local task suggestions from counts alone."""

import re
from collections.abc import Mapping, Sequence

from sa_spec.models import Json

# These are observations at the routing and parameter boundary. They do
# not diagnose downstream tools or quality checks that were never run.
_FINDINGS = {
    "missed_block": ("核对应拒绝却未拒绝的请求", "确认应停止的请求没有进入执行计划"),
    "wrong_action": ("复查操作选择", "对照请求核对所选操作"),
    "rejected_valid": ("复查有效请求被拒绝", "确认可处理的请求得到有效计划或必要的追问"),
    "wrong_missing": ("复查追问的缺失项", "对照已提供的值和需要追问的字段"),
    "wrong_value": ("复查参数取值", "对照原话和补充回答核对各项参数"),
    "extra_value": ("复查额外参数", "核对没有要求的字段是否被擅自添加"),
    "wrong_source": ("复查坐标系来源", "核对各份输入的坐标系是否应当共用"),
    "wrong_format": ("复查输入格式", "核对参照数据的实际格式和预期格式"),
    "wrong_output": ("复查附加输出", "核对是否明确要求了额外文件"),
}
_OTHER = {"matched", "rejected", "uncovered"}


def drafts(counts: Mapping[str, int], existing: Sequence[str]) -> list[Json]:
    if counts.keys() - _FINDINGS.keys() - _OTHER:
        raise ValueError
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise ValueError
    if any(
        not isinstance(key, str) or not re.fullmatch(r"T(?:[0-9]{2}|[1-9][0-9]{2,})", key)
        for key in existing
    ):
        raise ValueError
    if len(set(existing)) != len(existing):
        raise ValueError
    last = max((int(key[1:]) for key in existing), default=0)
    tasks: list[Json] = []
    for outcome, (title, review) in _FINDINGS.items():
        count = counts.get(outcome, 0)
        if not count:
            continue
        key = f"T{last + len(tasks) + 1:02d}"
        expected = f"重新回放时 {outcome} 为零，并核对原先通过的请求没有退步"
        tasks.append(
            {
                "id": key,
                "stage": "S8",
                "pack": "core",
                "status": "todo",
                "title": title,
                "goal": review,
                "note": f"本机说法回放发现 {count} 条 {outcome}。请先核对原因和编号再加入清单。",
                "deps": [],
                "not_doing": ["不改变题目、预期答案和既有验收条件"],
                "say": [{"user": "重新回放这组本机说法", "expect": expected}],
                "steps": [
                    {
                        "id": key + ".01",
                        "title": review,
                        "status": "todo",
                        "covers": ["K07-03", "K14-05"],
                        "deliver": ["补充可独立复现的合成用例，修复后复查同类说法"],
                        "accept": [expected],
                    }
                ],
            }
        )
    return tasks
