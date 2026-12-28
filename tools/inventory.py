"""Read-only index of the two archived revisions. Never load UI or test bodies."""

import ast
import subprocess
import sys
from pathlib import Path


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", sys.argv[1], *args]).decode("utf-8").strip()


refs = ["archive-before-smartapp", "archive/wip"]
paths = [set(git("ls-tree", "--name-only", "-r", ref).splitlines()) for ref in refs]
names = set.union(*paths)
lines = [
    "# K18-01 迁移盘点",
    "",
    *(f"- {r} · {git('rev-parse', r + '^{}')}" for r in refs),
    "",
    "首批取距离单位、原始闭合环校验、米制缓冲并集、面积换算。仅做整块距离查询。距离以最近边界为准，显示整块平面面积，另列预览缓冲区。旧版切分面积口径留到 T02。",
    "",
    "版本 A 为归档标签，B 为暂存分支。同路径优先检查 B，测试为同名或相关测试文件线索，未代表测试已通过。只查界面目录名，不读取其内容。",
    "",
    "|模块|版本|用途|去向|理由|测试线索|直接依赖|目标|",
    "|---|---|---|---|---|---|---|---|",
]
for folder, purpose in {
    "smartgis/web/": "旧界面及 showcase",
    "ui/": "界面",
    "apps/": "应用入口",
    "workers/": "旧执行环境",
    "tools/": "旧构建、检查和发布",
    "tests/": "后端算法测试及旧界面测试",
    "bench/": "坐标与对话样例",
    "examples/": "点表、地块",
    "core/__init__.py": "旧包入口",
}.items():
    transfer = folder in {"tests/", "examples/", "bench/"}
    ref = "".join(c for c, s in zip("AB", paths) if any(x.startswith(folder) for x in s))
    lines.append(
        f"|{folder}|{ref}|{purpose}|{'改后搬' if transfer else '不搬'}|{'仅保留后端用例，排除界面及启动脚本' if transfer else '独立重建'}|待筛选|不引入|{'tests / bench' if transfer else '—'}|"
    )
for path in sorted(names):
    if (
        not path.endswith(".py")
        or path.startswith(("smartgis/web/", "ui/"))
        or not path.startswith(("smartgis/", "core/"))
        or path == "core/__init__.py"
    ):
        continue
    ref = "".join(c for c, s in zip("AB", paths) if path in s)
    mod = Path(path).stem
    dest = "sa_data"
    if mod in {
        "area_units",
        "distance",
        "radius_request",
        "parameter_sources",
        "revision",
        "checkpoints",
    }:
        dest = "sa_agent"
    if mod in {"projected", "zones", "crs_roles", "projected_crs", "projection_guide"}:
        dest = "sa_crs"
    if mod.startswith("survey"):
        dest = "packs/survey"
    if mod in {"delivery", "change_table", "ndvi_table", "zonal_table"}:
        dest = "sa_qc / sa_report"
    if mod in {"plan_contract", "run_store", "engine", "plan_templates"}:
        dest = "sa_tools / sa_engine"
    skip = mod in {
        "__init__",
        "zh_cn",
        "planner",
        "agent_import",
        "agent_record",
        "agent_document",
        "server",
        "clarify",
    }
    src = ast.parse(git("show", refs[int("B" in ref)] + ":" + path))
    desc = (ast.get_docstring(src) or "包入口").split("。")[0].splitlines()[0][:50].replace("|", "/")
    deps = set()
    for node in src.body:
        if isinstance(node, ast.Import):
            deps.update(n.name.split(".")[0] for n in node.names)
        if isinstance(node, ast.ImportFrom):
            if node.module:
                deps.add(node.module)
            else:
                deps.update(n.name for n in node.names)
    tests = (
        ", ".join(
            sorted(
                {Path(n).stem for n in names if n.startswith("tests/test_") and mod.split("_")[0] in n}
            )[:3]
        )
        if mod != "__init__"
        else ""
    )
    action = (
        "不搬"
        if skip
        else "搬"
        if mod in {"area_units", "distance", "band_labels", "parcel_ids", "zones"}
        else "改后搬"
    )
    why = {
        "搬": "纯计算或词表，适配类型",
        "不搬": "旧协议或交互层",
        "改后搬": "分离契约与执行，复核阈值",
    }[action]
    lines.append(
        f"|{path}|{ref}|{desc}|{action}|{why}|{tests or '无直接同名测试'}|{', '.join(sorted(deps)) or '无'}|{'—' if skip else dest}|"
    )
Path("docs/migration/inventory.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
