#!/usr/bin/env python3
"""规格自检与大任务选择。

用法：
  python tools/check_spec.py              自检：编号、依赖、覆盖、Schema、示例、引用、控件白名单、旧名字
  python tools/check_spec.py --next       现在该做哪个大任务、做到哪一步
  python tools/check_spec.py --card T03   打印一个大任务的完整任务卡
  python tools/check_spec.py --render     由 tasks.yaml 生成 backlog/TASKS.md
  python tools/check_spec.py --stats      各阶段进度

依赖：pyyaml、jsonschema
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "spec"
BACKLOG = ROOT / "backlog" / "tasks.yaml"
CONTROLS = ROOT / "ui" / "controls.yaml"

REQ = r"(?:K\d{2}-\d{2}|(?:GIS|SUR|RS|GEO|PHO|LDR|SAR|HYD)-[DWF]\d{2})"
DEF_ROW = re.compile(rf"^\|\s*({REQ})\s*\|", re.MULTILINE)
ANY_REF = re.compile(rf"\b{REQ}\b")
RANGE = re.compile(rf"^({REQ})\.\.({REQ})$")
HC_DEF = re.compile(r"^\|\s*(HC-\d{2})\s*\|", re.MULTILINE)
TASK_REF = re.compile(r"\bT\d{2,}\b(?!\.\d)")
TASK_STEP_REF = re.compile(r"\bT\d{2,}\.\d{2}\b")
STEP_REF = re.compile(r"\$\{([^}]*)\}")
WIP_LIMIT = 1  # 一次只做一个大任务
CLOSED = ("done", "dropped")
OLD_NAMES = re.compile(r"SmartGIS|SmartSurvey|SmartRS\b|SmartGeo\b|SmartPhoto|SmartLiDAR|SmartInSAR|SmartHydro|\bsg_|\.sgproj|\.sgagent|SMARTGIS")
OLD_NAMES_OK = {"00-overview.md", "06-migration.md", "CHANGELOG.md", "KICKOFF.md"}


def load_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_schema(name: str) -> Draft202012Validator:
    schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def doc_texts() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(DOCS.glob("*.md"))}


def defined_requirements(texts: dict[str, str]) -> Counter[str]:
    return Counter(m for text in texts.values() for m in DEF_ROW.findall(text))


def expand(item: str, known: list[str]) -> list[str]:
    match = RANGE.match(item)
    if not match:
        return [item]
    first, last = match.groups()
    prefix = first[:-2]
    if last[:-2] != prefix or first > last:
        raise ValueError(f"区间写法不合法：{item}")
    return [k for k in known if k[:-2] == prefix and first <= k <= last]


def find_cycle(deps: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in deps.get(node, []):
            if state.get(nxt) == 1:
                return stack[stack.index(nxt):] + [nxt]
            if nxt not in state:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for node in deps:
        if node not in state:
            found = visit(node)
            if found:
                return found
    return None


def check_recipe_refs(recipe: dict[str, Any]) -> list[str]:
    """步骤引用只能指向前面的步骤；引用带 when 的步骤必须有 ?? 兜底。"""
    errors: list[str] = []
    seen: dict[str, bool] = {}
    inputs, params = recipe["inputs"], recipe["params"]

    def scan(value: Any, where: str) -> None:
        for expr in STEP_REF.findall(json.dumps(value, ensure_ascii=False)):
            for name in re.findall(r"steps\.([a-z][a-z0-9_]*)", expr):
                if name not in seen:
                    errors.append(f"{where}：引用了不存在或在后面的步骤 {name}")
                elif seen[name] and "??" not in expr:
                    errors.append(f"{where}：步骤 {name} 是条件步骤，引用时必须用 ?? 兜底")
            for name in re.findall(r"inputs\.([a-z][a-z0-9_]*)", expr):
                if name not in inputs:
                    errors.append(f"{where}：未定义的输入 {name}")
            for name in re.findall(r"params\.([a-z][a-z0-9_]*)", expr):
                if name not in params:
                    errors.append(f"{where}：未定义的参数 {name}")

    for step in recipe["steps"]:
        where = f"{recipe['id']}.{step['id']}"
        scan(step.get("with", {}), where)
        for name in step.get("after", []):
            if name not in seen:
                errors.append(f"{where}：after 指向不存在或在后面的步骤 {name}")
        if step["id"] in seen:
            errors.append(f"{where}：步骤 id 重复")
        seen[step["id"]] = "when" in step
    scan(recipe["outputs"], f"{recipe['id']}.outputs")
    return errors


def validate(errors: list[str], validator: Draft202012Validator, data: Any, label: str) -> None:
    for err in validator.iter_errors(data):
        errors.append(f"{label}：{'/'.join(map(str, err.absolute_path)) or '(根)'} {err.message}")


def check() -> int:
    errors: list[str] = []
    texts = doc_texts()
    reqs = defined_requirements(texts)
    known = sorted(reqs)
    errors += [f"需求号重复定义：{r}" for r, n in reqs.items() if n > 1]

    hcs = set(HC_DEF.findall(texts.get("25-decisions-and-risks.md", "")))

    backlog = load_yaml(BACKLOG)
    before = len(errors)
    validate(errors, load_schema("task"), backlog, "tasks.yaml")
    if len(errors) > before:
        return report(errors, 0, 0, 0, 0)
    tasks = backlog["tasks"]
    ids = [t["id"] for t in tasks]
    step_ids = [s["id"] for t in tasks for s in t["steps"]]
    errors += [f"编号重复：{i}" for i, n in Counter(ids + step_ids).items() if n > 1]
    stages = {m["id"] for m in backlog["stages"]}
    position = {i: n for n, i in enumerate(ids)}

    covered: dict[str, list[str]] = defaultdict(list)
    for task in tasks:
        tid = task["id"]
        if task["stage"] not in stages:
            errors.append(f"{tid}：阶段未定义")
        for dep in task["deps"]:
            if dep not in position:
                errors.append(f"{tid}：依赖不存在 {dep}")
            elif position[dep] >= position[tid]:
                errors.append(f"{tid}：依赖的 {dep} 排在自己后面")
        for n, step in enumerate(task["steps"], 1):
            sid = step["id"]
            if sid != f"{tid}.{n:02d}":
                errors.append(f"{sid}：步骤编号应为 {tid}.{n:02d}")
            for item in step["covers"]:
                try:
                    expanded = expand(item, known)
                except ValueError as exc:
                    errors.append(f"{sid}：{exc}")
                    continue
                if not expanded:
                    errors.append(f"{sid}：区间没有匹配到需求 {item}")
                for req in expanded:
                    if req not in reqs:
                        errors.append(f"{sid}：覆盖了未定义的需求 {req}")
                    covered[req].append(sid)
        for node in [task, *task["steps"]]:
            for hc in node.get("human", []) + node.get("human_blocking", []):
                if hc not in hcs:
                    errors.append(f"{node['id']}：未定义的人工检查点 {hc}")
            if node["status"] == "done" and not node.get("evidence"):
                errors.append(f"{node['id']}：状态为 done 但没有证据")
        if task["status"] == "done" and any(s["status"] not in CLOSED for s in task["steps"]):
            errors.append(f"{tid}：还有步骤没做完，不能标 done")

    cycle = find_cycle({t["id"]: [d for d in t["deps"] if d in position] for t in tasks})
    if cycle:
        errors.append("大任务依赖成环：" + " → ".join(cycle))
    errors += [f"需求没有步骤覆盖：{r}" for r in known if r not in covered]

    doing = [t["id"] for t in tasks if t["status"] == "doing"]
    if len(doing) > WIP_LIMIT:
        errors.append(f"同时进行的大任务超过 {WIP_LIMIT} 个：{', '.join(doing)}")

    roots = {n: (ROOT / n).read_text(encoding="utf-8") for n in ("AGENTS.md", "KICKOFF.md", "README.md") if (ROOT / n).exists()}
    for name, text in {**texts, **roots}.items():
        for ref in set(ANY_REF.findall(text)):
            if ref not in reqs:
                errors.append(f"{name}：引用了未定义的需求 {ref}")
        for ref in set(re.findall(r"\bHC-\d{2}\b", text)):
            if ref not in hcs:
                errors.append(f"{name}：引用了未定义的人工检查点 {ref}")
        for ref in set(TASK_REF.findall(text)):
            if ref not in position:
                errors.append(f"{name}：引用了不存在的大任务 {ref}")
        for ref in set(TASK_STEP_REF.findall(text)):
            if ref not in step_ids:
                errors.append(f"{name}：引用了不存在的步骤 {ref}")
        for ref in set(re.findall(r"\bM\d-\d{2}\b", text)):
            errors.append(f"{name}：出现旧任务号 {ref}")
        base = DOCS if name in texts else ROOT
        for link in re.findall(r"\]\((?!https?://)([^)#]+)", text):
            if not (base / link).exists():
                errors.append(f"{name}：链接目标不存在 {link}")
        if name not in OLD_NAMES_OK:
            for line in text.splitlines():
                if OLD_NAMES.search(re.sub(r"旧 ?SmartGIS|《SmartGIS[^》]*》", "", line)):
                    errors.append(f"{name}：出现旧名字：{line.strip()[:60]}")

    errors += check_controls()

    for pattern, schema in (("recipe-*.yaml", "recipe"), ("contract-*.yaml", "deliverable"), ("jobspec-*.yaml", "jobspec")):
        validator = load_schema(schema)
        for path in sorted((ROOT / "examples").glob(pattern)):
            data = load_yaml(path)
            before = len(errors)
            validate(errors, validator, data, path.name)
            if schema == "recipe" and len(errors) == before:
                errors += check_recipe_refs(data)
            for key in ("id", "deliverable", "recipe"):
                ref = data.get(key)
                if ref and ref not in reqs:
                    errors.append(f"{path.name}：{key} 指向未定义的编号 {ref}")

    return report(errors, len(known), len(tasks), len(step_ids), len(hcs))


def report(errors: list[str], reqs: int, tasks: int, steps: int, hcs: int) -> int:
    if errors:
        print(f"发现 {len(errors)} 个问题：")
        for err in errors:
            print("  -", err)
        return 1
    print(f"通过：{reqs} 条需求，{tasks} 个大任务（{steps} 个内部步骤），{hcs} 个人工检查点，全部需求都有步骤覆盖。")
    return 0


def check_controls() -> list[str]:
    """界面控件白名单自身的约束。实际界面与名单的比对在 UI 测试里做。"""
    data = load_yaml(CONTROLS)
    errors: list[str] = []
    controls, limits = data["controls"], data["limits"]
    errors += [f"controls.yaml：控件重复 {i}" for i, n in Counter(c["id"] for c in controls).items() if n > 1]
    main_count = sum(1 for c in controls if c["where"] == "main")
    if main_count > limits["empty_session_visible"]:
        errors.append(f"controls.yaml：空会话控件 {main_count} 类，超过上限 {limits['empty_session_visible']}")
    if len(data["settings"]) > limits["settings_items"]:
        errors.append(f"controls.yaml：设置 {len(data['settings'])} 项，超过上限 {limits['settings_items']}")
    if sum(1 for c in controls if c["where"] == "fallback") != 4:
        errors.append("controls.yaml：兜底手动修改必须正好 4 项")
    return errors


def pick_task(tasks: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """先收尾正在做的大任务，再按顺序开下一个；返回（当前任务，因人工项等待的任务）。"""
    done = {t["id"] for t in tasks if t["status"] in CLOSED or t["status"] == "review"}
    doing = [t for t in tasks if t["status"] == "doing"]
    ready = [t for t in tasks if t["status"] == "todo" and set(t["deps"]) <= done]
    waiting = [t for t in ready if t.get("human_blocking")]
    ready = [t for t in ready if not t.get("human_blocking")]
    return (doing[0] if doing else ready[0] if ready else None), waiting


def card(task: dict[str, Any]) -> list[str]:
    out = [f"## {task['id']} {task['title']}", "", f"**做完以后**：{task['goal']}", ""]
    meta = [f"状态：{task['status']}"]
    if task["deps"]:
        meta.append("先完成：" + "、".join(task["deps"]))
    if task.get("human"):
        meta.append("相关人工项：" + "、".join(task["human"]))
    if task.get("human_blocking"):
        meta.append("**须先有结论：" + "、".join(task["human_blocking"]) + "**")
    out += [" · ".join(meta), "", "**验收对话**（只能发文字和选选项，不许点“确认”“运行”）", "", "| 用户说 | 应该得到 |", "|---|---|"]
    out += [f"| {s['user']} | {s['expect']} |" for s in task["say"]]
    out += ["", "**不做**：" + "；".join(task["not_doing"]), ""]
    if task.get("note"):
        out += [f"**说明**：{task['note']}", ""]
    out += ["**内部步骤**", ""]
    for s in task["steps"]:
        box = "x" if s["status"] in CLOSED else " "
        out.append(f"- [{box}] **{s['id']} {s['title']}**" + ("" if s["status"] in ("todo", "done") else f"（{s['status']}）"))
        if s["covers"]:
            out.append("  - 需求：" + "、".join(s["covers"]))
        out.append("  - 交付：" + "；".join(s["deliver"]))
        out.append("  - 验收：" + "；".join(s["accept"]))
        hc = [f"相关 {h}" for h in s.get("human", [])] + [f"**须先有结论 {h}**" for h in s.get("human_blocking", [])]
        if hc:
            out.append("  - 人工项：" + "、".join(hc))
        if s.get("note"):
            out.append("  - 说明：" + s["note"])
    return out + [""]


def next_task() -> int:
    task, waiting = pick_task(load_yaml(BACKLOG)["tasks"])
    if task is None:
        print("后面的大任务都在等用户结论。先处理 docs/feedback.md，再做持续改进。" if waiting
              else "大任务都做完了。进入持续改进，见 docs/spec/21-working-rules.md 第 4 节。")
    else:
        todo = [s for s in task["steps"] if s["status"] not in CLOSED]
        ready = [s for s in todo if not s.get("human_blocking")]
        print(f"当前大任务：{task['id']} {task['title']}（{len(task['steps']) - len(todo)}/{len(task['steps'])} 步完成）")
        print(f"做完以后：{task['goal']}")
        if ready:
            print(f"下一步：{ready[0]['id']} {ready[0]['title']}")
        elif todo:
            print("剩下的步骤都在等人工结论：" + "、".join(s["id"] for s in todo) + "。把大任务标为 review，继续下一个。")
        else:
            print("步骤都做完了。跑一遍验收对话，写检查点报告，把大任务标为 done。")
        print(f"完整任务卡：python tools/check_spec.py --card {task['id']}")
    if waiting:
        print("等用户结论：" + "、".join(f"{t['id']}（{'、'.join(t['human_blocking'])}）" for t in waiting))
    return 0


def show_card(task_id: str) -> int:
    for task in load_yaml(BACKLOG)["tasks"]:
        if task["id"] == task_id:
            print("\n".join(card(task)))
            return 0
    print(f"没有这个大任务：{task_id}")
    return 1


def render() -> int:
    data = load_yaml(BACKLOG)
    out = ["# 大任务清单（可读版）", "", "> 由 `python tools/check_spec.py --render` 自动生成，不要手改。按顺序做，一次只做一个。", "",
           "| 大任务 | 做完以后 | 步骤 |", "|---|---|---|"]
    out += [f"| {t['id']} {t['title']} | {t['goal']} | {len(t['steps'])} |" for t in data["tasks"]]
    out.append("")
    for st in data["stages"]:
        group = [t for t in data["tasks"] if t["stage"] == st["id"]]
        out += [f"# 阶段 {st['id'][1:]} {st['title']}", "", f"**关口**：{st['gate']}", ""]
        for t in group:
            out += card(t)
    (ROOT / "backlog" / "TASKS.md").write_text("\n".join(out), encoding="utf-8")
    print("已生成 backlog/TASKS.md")
    return 0


def stats() -> int:
    data = load_yaml(BACKLOG)
    for st in data["stages"]:
        group = [t for t in data["tasks"] if t["stage"] == st["id"]]
        if group:
            steps = [s for t in group for s in t["steps"]]
            print(f"阶段 {st['id'][1:]} {st['title']}：大任务 {sum(t['status'] == 'done' for t in group)}/{len(group)}，步骤 {sum(s['status'] in CLOSED for s in steps)}/{len(steps)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SmartApp 规格自检与大任务选择")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--next", action="store_true", help="现在该做什么")
    group.add_argument("--card", metavar="Txx", help="打印一个大任务的任务卡")
    group.add_argument("--render", action="store_true", help="生成 backlog/TASKS.md")
    group.add_argument("--stats", action="store_true", help="各阶段进度")
    args = parser.parse_args()
    if args.next:
        return next_task()
    if args.card:
        return show_card(args.card)
    if args.render:
        return render()
    if args.stats:
        return stats()
    return check()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台默认不是 UTF-8
    sys.exit(main())
