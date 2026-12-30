"""Validate a local, synthetic, installed desktop reopen run without exposing raw sources."""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from sa_tools.registry import sample_files

VERSIONS = (1, 2, 1, 2)


def verify(folder: Path, records: object) -> dict[str, object]:
    hashes = sorted(hashlib.sha256(f.content.encode()).hexdigest() for f in sample_files())
    if not isinstance(records, list) or len(records) != len(VERSIONS):
        raise ValueError("重开记录不完整")
    history: list[int] = []
    fields = {
        "initial",
        "version",
        "parcels",
        "openedParcels",
        "sourceHashes",
        "capture",
        "serviceClosed",
    }
    for index, (record, expected) in enumerate(zip(records, VERSIONS, strict=True)):
        if not isinstance(record, dict) or set(record) != fields:
            raise ValueError("重开记录字段不符")
        initial, count = record["initial"], record["parcels"]
        old = record["openedParcels"]
        if (
            record["serviceClosed"] is not True
            or type(record["version"]) is not int
            or record["version"] != expected
            or record["sourceHashes"] != hashes
            or type(count) is not int
            or count <= 0
        ):
            raise ValueError("重开后版本、输入或退出记录有误")
        if index:
            if (
                type(initial) is not int
                or initial != VERSIONS[index - 1]
                or type(old) is not int
                or old != history[-1]
            ):
                raise ValueError("重开后上次结果未保留")
        elif initial is not None or old is not None:
            raise ValueError("请使用独立的空白项目")
        path = folder / f"reopen-{index + 1}.png"
        if (
            not path.is_file()
            or path.stat().st_size == 0
            or hashlib.sha256(path.read_bytes()).hexdigest() != record["capture"]
        ):
            raise ValueError("重开画面与本次记录不符")
        history.append(count)
    if history[:2] != history[2:] or history[0] >= history[1]:
        raise ValueError("撤销与重做未还原对应地块")
    return {
        "windows": len(history),
        "files": len(hashes),
        "versions": list(VERSIONS),
        "parcels": history,
    }


def verify_interruption(folder: Path, record: object) -> None:
    frame = folder / "reopen-1.png"
    if not frame.is_file() or frame.stat().st_size == 0 or not isinstance(record, dict):
        raise ValueError("缺少中断读取时的画面或记录")
    expected = {
        "capture": hashlib.sha256(frame.read_bytes()).hexdigest(),
        "status": 200,
        "aborted": True,
        "sameHistory": True,
        "version": VERSIONS[0],
    }
    if record != expected or any(
        type(record[key]) is not type(value) for key, value in expected.items()
    ):
        raise ValueError("中断读取后未确认恢复到原对话")


def run(folder: Path, env: dict[str, str]) -> dict[str, object]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("缺少桌面测试环境")
    with tempfile.TemporaryDirectory(dir=".run", prefix="重开验证-") as root:
        output = Path(root).resolve()
        subprocess.run([node, "tests/reopen-windows.mjs", str(output)], env=env, check=True, timeout=120)
        rows = json.loads((output / "evidence.json").read_text("utf8"))
        summary = verify(output, rows)
        interruption = json.loads((output / "interruption.json").read_text("utf8"))
        verify_interruption(output, interruption)
        for i in range(1, len(VERSIONS) + 1):
            src = output / f"reopen-{i}.png"
            shutil.copyfile(src, folder / src.name)
        if verify(folder, rows) != summary:
            raise ValueError("已保存的重开记录与本次检查不符")
        verify_interruption(folder, interruption)
        (folder / "interruption.json").write_text(json.dumps(interruption, indent=2) + "\n", "utf8")
        (folder / "reopen.json").write_text(json.dumps(rows, indent=2) + "\n", "utf8")
        return summary
