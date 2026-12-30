"""Install to an isolated directory. Validate packaged UI against the same dialogue."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify_closure(checks: list[dict[str, object]]) -> None:
    services = [r["serviceClosed"] for r in checks if "serviceClosed" in r]
    windows = [r["closedWindows"] for r in checks if "closedWindows" in r]
    if (
        windows != [5]
        or services != [1, 2, 3, 4, 5]
        or any(type(value) is not int for value in (*services, *windows))
    ):
        raise ValueError("安装版的窗口或本机服务退出记录不完整")


def main() -> None:
    os.chdir(ROOT)
    from tools.checkpoint import baseline, installed_page, preserve_review
    from tools.product_scan import installed
    from tools.reopen_check import run as reopen

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cases", type=Path, help="本机归档的对话评测题目")
    cli.add_argument("--previous", type=Path, help="较早版本试用目录中的 desktop.json")
    args = cli.parse_args()
    if args.previous and not args.cases:
        cli.error("比较试用记录时需要指定本次评测题目")
    version = json.loads((ROOT / "package.json").read_text("utf8"))["version"]
    setup = ROOT / f"out/SmartApp-{version}-win-x64.exe"
    with setup.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != setup.with_suffix(".sha256").read_text().split()[0]:
        raise ValueError("Installer checksum mismatch")
    folder = Path(tempfile.mkdtemp(dir=ROOT / ".run", prefix="安装 验证-"))
    # NSIS /D must be the final switch and unquoted, even for paths with spaces.
    subprocess.run(f'"{setup}" /S /D={folder}', check=True, timeout=180)
    app = folder / "SmartApp.exe"
    if not app.is_file():
        raise RuntimeError("No installed executable")
    names = installed(folder)
    print("Installed product scan", names, flush=True)
    env = {**os.environ, "SMARTAPP_TEST_EXE": str(app)}
    subprocess.run(
        [shutil.which("node") or "node", "tests/desktop.mjs"], env=env, check=True, timeout=120
    )
    proof = Path("out/installed/desktop.json")
    info = json.loads(proof.read_text())
    verify_closure(info["checks"])
    info["reopen"] = reopen(proof.parent, env)
    info["productScan"] = names
    info["sha256"] = digest
    info["installer"] = setup.name
    if args.cases:
        benchmark = subprocess.run(
            [
                sys.executable,
                "-B",
                "tests/installed_benchmark.py",
                "--resources",
                str(folder / "resources"),
                "--cases",
                str(args.cases),
            ],
            check=True,
            stdout=subprocess.PIPE,
        )
        stats = json.loads(benchmark.stdout)
        info["benchmark"] = {**stats, "installerSha256": digest}
    if args.previous:
        info["baseline"] = baseline(args.previous, info)
    report = installed_page(proof.parent, info)
    review = preserve_review(proof.parent, info)
    print("Review", review)
    proof.write_text(json.dumps(info, indent=2) + "\n", "utf8")
    (proof.parent / "index.html").write_text(report, "utf8")
    print(proof, digest)


if __name__ == "__main__":
    main()
