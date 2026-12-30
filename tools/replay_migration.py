"""在开发环境复核归档中的算法、测试、对话和清单。每项在独立进程运行。"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_CHECKS = (
    "tools/check_backend_tests.py",
    "tools/replay_migrated.py",
    "tools/replay_parameters.py",
    "tests/replay_parameter_records.py",
    "tests/replay_template_exports.py",
    "tests/replay_export_review.py",
    "tests/replay_checkpoint_history.py",
    "tests/replay_questions.py",
    "tests/replay_professional.py",
    "tests/replay_plane.py",
    "tests/replay_projection_guide.py",
    "tests/replay_pinned_samples.py",
    "tests/replay_inputs.py",
    "tests/replay_point_table.py",
    "tests/replay_survey_table.py",
    "tests/replay_balance.py",
    "tests/replay_difference.py",
    "tests/replay_band_guide.py",
    "tests/replay_index.py",
    "tests/replay_raster_validity.py",
    "tests/replay_pair.py",
    "tests/replay_change.py",
    "tests/replay_zonal.py",
    "tests/replay_vector_geometry.py",
    "tests/replay_parcel_identifiers.py",
    "tests/replay_geopackage.py",
)


class CheckResult(TypedDict):
    name: str
    exitCode: int | None


def jobs(archive: Path) -> dict[str, list[str]]:
    plan = {script: [script, "--archive", str(archive)] for script in ARCHIVE_CHECKS}
    plan["inventory"] = ["tools/check_inventory_calls.py"]
    plan["dialogues"] = [
        "-m",
        "pytest",
        "-q",
        "tests/test_inventory_dialogues.py",
        "tests/test_command_equivalence.py",
    ]
    return plan


def evidence(text: str, statuses: dict[str, int | None]) -> list[dict[str, object]]:
    from tools.check_inventory_calls import routes

    claims = {r.original: r.command for r in routes()}
    assets = {"tests/", "bench/", "examples/", "smartgis/plan_templates.py"}
    results = []
    for line in text.splitlines():
        if not line.startswith("|") or line.startswith(("| 归档条目", "|---")):
            continue
        source, method, job, review, scope = (v.strip() for v in line.strip("|").split("|"))
        if source not in claims or not scope:
            raise ValueError("缺少核对范围，或归档条目重复或不存在。")
        if method not in {"原算法", "原测试", "原样例", "当前检查", "清单"}:
            raise ValueError("复查方法未登记。")
        if (job == "inventory") != (method == "当前检查") or job == "dialogues":
            raise ValueError("复查方法与运行组不符。")
        if review not in {"—", "5", "6", "7", "8"}:
            raise ValueError("请核实待决定事项。")
        required = ["inventory"]
        if source not in assets:
            required.append("dialogues")
        if job != "inventory":
            required.append(job)
        if not set(required) <= statuses.keys():
            raise ValueError("复查组没有运行。")
        results.append(
            {
                "original": source,
                "command": claims.pop(source),
                "method": method,
                "checks": required,
                "checksPassed": all(statuses[k] == 0 for k in required),
                "questions": [] if review == "—" else [int(review)],
                "scope": scope,
            }
        )
    if claims:
        raise ValueError("有迁移条目未列出复查依据。")
    return results


def pending_reviews(entries: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[int, list[str]] = {}
    for row in entries:
        questions = row["questions"]
        name = row["original"]
        if not isinstance(name, str) or not isinstance(questions, list):
            raise TypeError("无法核对待决定事项。")
        for number in questions:
            if type(number) is not int:
                raise TypeError("待决定事项编号无效。")
            groups.setdefault(number, []).append(name)
    return [
        {"document": "docs/questions.md", "question": number, "sources": sorted(names)}
        for number, names in sorted(groups.items())
    ]


def environment() -> dict[str, str]:
    env = os.environ.copy()
    # Assertion-based comparisons must not inherit -O or a developer's test filter.
    for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONOPTIMIZE"):
        env.pop(key, None)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    search = [str(ROOT / "core"), str(ROOT)]
    search.extend(str(Path(p).resolve()) for p in env.get("PYTHONPATH", "").split(os.pathsep) if p)
    env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(search))
    return env


def main(argv: list[str] | None = None) -> int:
    from tools.replay_migrated import REVISION

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True, help="只读 Git 仓库目录")
    cli.add_argument(
        "--require-contact-parity", action="store_true", help="相邻地块判断与归档有差异即失败"
    )
    cli.add_argument(
        "--require-no-pending", action="store_true", help="迁移清单仍有关联的待决定事项时返回失败"
    )
    options = cli.parse_args(argv)
    archive = options.archive.resolve()
    if not archive.is_dir():
        cli.error("找不到归档目录。")
    env = environment()
    checks: list[CheckResult] = []
    for name, args in jobs(archive).items():
        if name == "tests/replay_vector_geometry.py" and options.require_contact_parity:
            args.append("--require-contact-parity")
        print(f"正在复核 {name}", file=sys.stderr, flush=True)
        code: int | None
        try:
            # Avoid collecting unrelated temporary paths that other programs
            # create and remove while pytest discovers the archived fixtures.
            with tempfile.TemporaryDirectory(prefix="smartapp-check-") as tmp:
                child = env | {"TMPDIR": tmp, "TEMP": tmp, "TMP": tmp}
                process = subprocess.run(
                    [sys.executable, "-B", *args], cwd=ROOT, env=child, check=False, stdout=sys.stderr
                )
                code = process.returncode
        except OSError as exc:
            print(f"{name} 启动失败，系统错误号 {exc.errno}", file=sys.stderr)
            code = None
        checks.append({"name": name, "exitCode": code})
    passed = all(entry["exitCode"] == 0 for entry in checks)
    pending: list[dict[str, object]] | None = None
    try:
        entries = evidence(
            (ROOT / "docs/migration/evidence.md").read_text("utf8"),
            {row["name"]: row["exitCode"] for row in checks},
        )
        pending = pending_reviews(entries)
    except (OSError, TypeError, ValueError) as exc:
        print(f"迁移依据清单无法核实。{exc}", file=sys.stderr)
        entries = []
        passed = False
    checks_passed = passed
    if options.require_no_pending and pending:
        passed = False
    # stdout is the machine-readable receipt. Paths and logs stay out of it.
    print(
        json.dumps(
            {
                "revision": REVISION,
                "checks": checks,
                "evidence": entries,
                "checksPassed": checks_passed,
                "noPendingRequired": options.require_no_pending,
                "pendingReviews": pending,
                "passed": passed,
                "contactParityRequired": options.require_contact_parity,
                "contactReview": {"document": "docs/questions.md", "question": 7},
            },
            indent=2,
        )
    )
    return int(not passed)


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
