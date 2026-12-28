"""Explicit, metered integration test using the key in Windows Credential Manager."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
import os
from sa_runtime.planner import confirm_scope
from sa_gateway.vault import Vault


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--use-standard-api", action="store_true", required=True)
    parser.add_argument(
        "--project", type=Path, default=Path(os.environ["APPDATA"]) / "SmartApp/projects"
    )
    args = parser.parse_args()
    vault = Vault(args.project)
    try:
        vault.authorize()
    except PermissionError:
        raise SystemExit("本机未启用标准 API 或尚未添加密钥。")
    path = Path("out/glm-check.json")
    path.parent.mkdir(exist_ok=True)
    results = []
    for i in range(20):
        side = ("all", "east", "west")[i % 3]
        confirm_scope(args.project, side, vault.authorize)
        results.append({"scope": side, "time": datetime.now(UTC).isoformat(), "ok": True})
        path.write_text(json.dumps(results, indent=2), "utf-8")


if __name__ == "__main__":
    main()
