"""Create an offline index of the five T02 scenarios after an installed desktop run."""

import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

CASES = {
    "vegetation": (
        "算一下这张影像的植被指数，出张图",
        "按波段标签出图。标签缺失时列出每层缩略图，等你指定层号。",
        {
            "ndvi": "指数图",
            "band-stats": "各层预览",
            "missing-nir": "补充层号",
            "ndvi-origins": "参数来源",
        },
    ),
    "coordinates": (
        "这批坐标转成 2000 三度带 114 度",
        "转换测点，显示投影和往返差。往返差不能用于判断实测精度。",
        {"projection": "查看测点"},
    ),
    "encoding": (
        "拖进一个编码混乱的 SHP",
        "对照同一字段的两种读法。按选择继续计算，并保留使用的编码。",
        {"encoding": "样例", "shape-source": "原件记录"},
    ),
    "inspection": (
        "这份数据有什么问题",
        "先检查图形和属性。编码有歧义时，选对样例会接着检查。",
        {"inspect": "检查记录", "inspect-choice": "发现歧义", "inspect-again": "重新检查"},
    ),
    "buffer": (
        "我要那个缓冲区分析",
        "沿用同一对话里给出的半径，在地图上看覆盖范围和分地块面积。",
        {"buffer": "覆盖图", "question": "补充半径"},
    ),
}


TASK_NAMES = {
    "vector": "缓冲区",
    "survey": "测量",
    "raster": "两期变化",
    "raster_ndvi": "植被指数",
    "raster_zonal": "分区统计",
    "block": "按预期拦截",
}


def timing(record: dict[str, Any]) -> str:
    if "timing" not in record:
        return ""
    data = record["timing"]
    if (
        not isinstance(data, dict)
        or set(data) != {"goal", "slowestMs"}
        or not isinstance(data["goal"], str)
        or data["goal"] not in TASK_NAMES
        or type(data["slowestMs"]) is not int
        or data["slowestMs"] < 0
    ):
        raise ValueError("对话耗时记录无效")
    label = TASK_NAMES[data["goal"]]
    return f"本机最慢一组为{label}，用时 {data['slowestMs']} 毫秒，含建对话、准备数据和核对结果。"


def assessment(proof: dict[str, Any]) -> str:
    if "benchmark" not in proof:
        return "本次未运行安装版对话评测。"
    row = proof["benchmark"]
    keys = {"total", "completed", "blocked"}
    if (
        not isinstance(row, dict)
        or set(row) - {"timing"}
        != keys | {"installerSha256", "casesSha256", "failedLines", "passed", "quality"}
        or row["installerSha256"] != proof["sha256"]
        or not isinstance(row["casesSha256"], str)
        or not re.fullmatch("[a-f0-9]{64}", row["casesSha256"])
        or row["passed"] is not True
        or row["failedLines"] != []
        or not all(type(row[k]) is int and row[k] >= 0 for k in keys)
        or row["total"] != row["completed"] + row["blocked"]
        or not row["completed"]
    ):
        raise ValueError("安装版对话评测记录无效")
    timing(row)
    quality = row["quality"]
    metrics = {"labeled", "matched", "quotes", "classified", "unexpected"}
    if (
        not isinstance(quality, dict)
        or set(quality) != metrics | {"passed"}
        or quality["passed"] is not True
        or not all(type(quality[k]) is int and quality[k] >= 0 for k in metrics)
        or not 0 < quality["matched"] <= quality["labeled"]
        or quality["matched"] + quality["quotes"] > quality["classified"]
        or quality["unexpected"]
    ):
        raise ValueError("标注参数或来源记录不完整")
    return (
        f"安装版对话评测共 {row['total']} 组，完成 {row['completed']} 组，按预期拦截 {row['blocked']} 组。"
        f"标注参数命中 {quality['matched']} / {quality['labeled']}。"
        f"核对来源 {quality['classified']} 项，未说明来源 {quality['unexpected']} 项。"
    )


def version(proof: dict[str, Any]) -> tuple[int, ...]:
    name = proof.get("installer")
    sha = proof.get("sha256")
    match = (
        re.fullmatch(r"SmartApp-(\d+\.\d+\.\d+)-win-x64\.exe", name) if isinstance(name, str) else None
    )
    if match is None or not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{64}", sha):
        raise ValueError("安装记录缺少有效的版本或摘要")
    return tuple(map(int, match[1].split(".")))


def comparison(proof: dict[str, Any]) -> str:
    if "baseline" not in proof:
        return ""
    prior = proof["baseline"]
    if (
        not isinstance(prior, dict)
        or set(prior) != {"installer", "sha256", "benchmark"}
        or version(prior) >= version(proof)
        or prior["sha256"] == proof["sha256"]
        or "benchmark" not in proof
    ):
        raise ValueError("请选择更早版本的试用记录")
    assessment(prior)
    assessment(proof)
    before = prior["benchmark"]
    after = proof["benchmark"]
    if (
        before["casesSha256"] != after["casesSha256"]
        or before["total"] != after["total"]
        or before["quality"]["labeled"] != after["quality"]["labeled"]
    ):
        raise ValueError("两次评测题目或标注范围不同")
    tag = ".".join(map(str, version(prior)))
    if all(before[k] == after[k] for k in ("completed", "blocked", "quality")):
        return f"与 {tag} 相比，完成、拦截及参数核对结果相同。"
    return (
        f"与 {tag} 相比，上次完成 {before['completed']} 组，"
        f"按预期拦截 {before['blocked']} 组，命中标注参数 {before['quality']['matched']} 项。"
    )


def baseline(path: Path, proof: dict[str, Any]) -> dict[str, Any]:
    # Use the previous run's captured files and installer. Never infer a baseline by time alone.
    previous = json.loads(path.read_text("utf8"))
    if not isinstance(previous, dict) or "benchmark" not in previous:
        raise ValueError("旧试用记录缺少评测")
    version(previous)
    installed_page(path.parent, previous)
    selected = {k: previous[k] for k in ("installer", "sha256", "benchmark")}
    comparison({**proof, "baseline": selected})
    verify_installer(path.parent, previous)
    return selected


def installed_page(folder: Path, proof: dict[str, Any]) -> str:
    """Require each link in the installed review to match a capture from this run."""
    records = proof.get("screenshots")
    groups = proof.get("t02")
    checks = proof.get("checks")
    expected = {k for _, _, images in CASES.values() for k in images}
    if not isinstance(groups, dict) or groups.keys() != CASES.keys():
        raise ValueError("对话清单不完整")
    if not isinstance(records, dict) or records.keys() != expected:
        raise ValueError("缺少本次试用的截图记录")
    if not isinstance(checks, list) or not all(isinstance(row, dict) for row in checks):
        raise ValueError("缺少窗口记录")
    closed = [r["closedWindows"] for r in checks if "closedWindows" in r]
    if closed != [5] or type(closed[0]) is not int:
        raise ValueError("尚未完成全部窗口检查")
    for key, (_, _, pictures) in CASES.items():
        tags = groups[key]
        if (
            not isinstance(tags, list)
            or not all(isinstance(v, str) for v in tags)
            or sorted(tags) != sorted(pictures)
        ):
            raise ValueError("对话截图清单不符")
        for tag in pictures:
            path = folder / (tag + ".png")
            if not path.is_file():
                raise ValueError("缺少对话截图 " + tag)
            with path.open("rb") as stream:
                if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise ValueError("截图文件格式不符 " + tag)
                stream.seek(0)
                if hashlib.file_digest(stream, "sha256").hexdigest() != records[tag]:
                    raise ValueError("截图与本次试用不符 " + tag)
    return page(folder, proof)


def verify_installer(folder: Path, proof: dict[str, Any]) -> Path:
    version(proof)
    setup: Path = folder.parent / proof["installer"]
    if not setup.is_file():
        raise ValueError("找不到这次试用的安装包")
    with setup.open("rb") as installer:
        if hashlib.file_digest(installer, "sha256").hexdigest() != proof["sha256"]:
            raise ValueError("安装包与试用记录不符")

    return setup


def preserve_review(folder: Path, proof: dict[str, Any]) -> Path:
    """Save this run's five demonstrations beside the matching installer."""
    installed_page(folder, proof)
    setup = verify_installer(folder, proof)

    # Keep a narrow receipt. Desktop checks can also contain internal diagnostic data.
    receipt = {
        key: proof[key] for key in ("t02", "screenshots", "installer", "sha256", "passed", "errors")
    }
    if "benchmark" in proof:
        receipt["benchmark"] = proof["benchmark"]
    if "baseline" in proof:
        receipt["baseline"] = proof["baseline"]
    controls = next(c for c in proof["checks"] if "windowControls" in c)
    receipt["checks"] = [
        {k: controls[k] for k in ("conversationControls", "windowControls")},
        {"closedWindows": next(c["closedWindows"] for c in proof["checks"] if "closedWindows" in c)},
    ]
    # Publish the page last. A new run, even of the same version, gets its own directory.
    saved = Path(tempfile.mkdtemp(prefix=setup.stem + "-review-", dir=folder.parent))
    for tag in receipt["screenshots"]:
        name = tag + ".png"
        shutil.copyfile(folder / name, saved / name)
    review = installed_page(saved, receipt)
    (saved / "desktop.json").write_text(json.dumps(receipt, indent=2) + "\n", "utf8")
    index = saved / "index.html"
    index.write_text(review, "utf8")
    return index


def page(folder: Path, proof: dict[str, Any]) -> str:
    installer = proof.get("installer", "")
    digest = proof.get("sha256", "")
    if (
        proof.get("passed") is not True
        or proof.get("errors") != []
        or not re.fullmatch(r"SmartApp-\d+\.\d+\.\d+-win-x64\.exe", installer)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
    ):
        raise ValueError("安装包或桌面验证记录不完整")
    counts: dict[str, Any] = next((c for c in proof.get("checks", []) if "windowControls" in c), {})
    if not all(type(counts.get(k)) is int for k in ("windowControls", "conversationControls")):
        raise ValueError("缺少窗口检查记录")
    items = []
    for key, (request, caption, pictures) in CASES.items():
        if set(proof.get("t02", {}).get(key, [])) != set(pictures):
            raise ValueError("对话截图清单不完整")
        links = []
        for tag, label in pictures.items():
            path = folder / (tag + ".png")
            if not path.is_file() or not path.stat().st_size:
                raise ValueError("缺少对话截图 " + tag)
            links.append(f'<a href="{tag}.png">{label}</a>')
        cover = next(iter(pictures))
        items.append(
            f'<article><a href="{cover}.png"><img src="{cover}.png" alt="{pictures[cover]}"></a>'
            f"<div><h2>{request}</h2><p>{caption}</p><nav>{''.join(links)}</nav></div></article>"
        )
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SmartApp · 桌面试用记录</title>
<style>
*{{box-sizing:border-box}}
body{{max-width:920px;margin:3em auto;padding:0 24px;font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif;color:#202123}}
header,article{{border-bottom:1px solid #ddd;padding:15px 0}}header{{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}}
h1,h2,p{{margin:0}}h1{{font-size:25px}}h2{{font-size:17px}}p{{color:#50545a;margin:4px 0}}
article{{display:grid;grid-template-columns:27% auto;gap:24px;align-items:center;break-inside:avoid}}
img{{width:100%;display:block;border:1px solid #e6e6e6;border-radius:7px}}
nav{{display:flex;flex-wrap:wrap;gap:14px}}a{{text-decoration:underline;text-underline-offset:3px;color:#165994}}
footer{{padding-top:12px;font-size:13px;overflow-wrap:anywhere}}
@media(max-width:600px){{article{{grid-template-columns:1fr;gap:10px}}}}
@page{{size:A4;margin:12mm}}@media print{{body{{margin:0;padding:0;font-size:10pt}}article{{padding:9px 0}}h2{{font-size:11pt}}}}
</style>
<header><h1>SmartApp 桌面试用记录</h1><a href="../{installer}">{installer}</a></header>
<p>Windows 版 · 本机合成数据 · T02 迁移进行中。点开截图可查看完整窗口。运行上方安装包后打开 SmartApp。</p>
{"".join(items)}
<footer><p>{assessment(proof)}{comparison(proof)}</p>
<p>{timing(proof.get("benchmark", {}))}</p><p>请试用首页、地图和接着修改的流程。对话区有 {counts["conversationControls"]} 个控件，首页整窗有 {counts["windowControls"]} 个。
当前版本保留常驻侧栏，试用反馈将用于确认后续布局。</p>
<p>部分旧功能还在逐项比对。示例结果仅供核对，尚未通过正式交付验收。</p>
<p>安装包 SHA-256 <code>{digest}</code></p></footer></html>
"""
