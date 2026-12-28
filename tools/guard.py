"""检查产品源码边界、可见控件与锁定的依赖清单。"""

import ast
import json
import re
import tomllib
from pathlib import Path

import yaml

LAYERS = [
    "sa_spec",
    "sa_crs",
    "sa_data",
    "sa_tools",
    "sa_engine",
    "sa_agent",
    "sa_mcp",
    "sa_runtime",
    "sa_server",
]
LEGACY = re.compile(
    r"Smart(?:GIS|Survey|Geo|RS|Photo|LiDAR|InSAR|Hydro)|\bsg_|\.(?:sgproj|sgagent|sgdraw)",
    re.IGNORECASE,
)
CONTROL = re.compile(r"<(?:button|textarea|input|select|a|summary)\b[^>]*>", re.DOTALL)


def inspect_code(name: str, body: str, allowed: set[str]) -> None:
    if LEGACY.search(name + "\n" + body):
        raise ValueError(f"旧名称 {name}")
    if name.endswith((".vue", ".html")):
        for tag in CONTROL.findall(body):
            key = re.search(r'data-control="([\w_]+)"', tag)
            if not key or key[1] not in allowed:
                raise ValueError(f"未登记的控件 {name} {tag}")
    owner = name.split("/")[1]
    if owner != "sa_runtime" and re.search(r"CODEX_HOME|app-server|thread/start|turn/start", body):
        raise ValueError(f"引擎边界 {name}")
    if owner != "sa_gateway" and "open.bigmodel.cn" in body:
        raise ValueError(f"模型边界 {name}")
    if not name.endswith(".py"):
        return
    tree = ast.parse(body)
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "pack":
            raise ValueError(f"专业包分支 {name}")
        if isinstance(node, ast.ImportFrom):
            imports = [node.module or ""]
            if node.module == "packs":
                imports += [f"packs.{n.name}" for n in node.names]
        elif isinstance(node, ast.Import):
            imports = [n.name for n in node.names]
        else:
            continue
        for dep in imports:
            root = dep.split(".")[0]
            if (
                owner in LAYERS
                and root in LAYERS
                and LAYERS.index(owner) < LAYERS.index(root)
                or dep.startswith("packs.")
                and dep.split(".")[1] != owner
                or owner in {"sa_agent", "sa_server", "sa_mcp", "sa_runtime"}
                and root in {"sa_data", "shapely", "pyproj"}
                or root in {"openai", "zhipuai"}
                and owner != "sa_gateway"
            ):
                raise ValueError(f"非法依赖 {name} -> {dep}")


def check_license(value: str) -> None:
    if (
        re.search(r"\bA?GPL|NonCommercial|-NC\b|unknown|research only|EUPL", value, re.IGNORECASE)
        or not value
    ):
        raise ValueError(f"禁止或未登记的许可证 {value}")


def sbom() -> dict[str, dict[str, str]]:
    data = {}
    for path, p in json.loads(Path("package-lock.json").read_text("utf-8"))["packages"].items():
        if not path:
            continue
        lic = p.get("license", "")
        check_license(lic)
        data[path] = {"version": p["version"], "license": lic, "integrity": p["integrity"]}
    ledger = json.loads(Path("docs/python-licenses.json").read_text("utf-8"))
    for lib in tomllib.loads(Path("uv.lock").read_text("utf-8"))["package"]:
        name = lib["name"]
        if name == "smartapp":
            continue
        entry = ledger.get(name, {})
        if entry.get("version") != lib["version"]:
            raise ValueError("请登记 " + name + " " + lib["version"])
        if entry.get("scope") != "build-only":
            check_license(entry["license"])
        data["python/" + name] = entry | {"hashes": [w["hash"] for w in lib["wheels"]]}
    return data


def check_versions(root: Path) -> None:
    npm = json.loads((root / "package.json").read_text("utf8"))
    lock = json.loads((root / "package-lock.json").read_text("utf8"))
    project = tomllib.loads((root / "pyproject.toml").read_text("utf8"))["project"]
    packages = tomllib.loads((root / "uv.lock").read_text("utf8"))["package"]
    versions = [x["version"] for x in packages if x["name"] == project["name"]]
    if versions != [npm["version"]] or not all(
        data["version"] == npm["version"] for data in (lock, lock["packages"][""], project)
    ):
        raise ValueError("应用与锁文件版本不一致")


def main() -> None:
    check_versions(Path.cwd())
    controls = yaml.safe_load(Path("ui/controls.yaml").read_text("utf-8"))
    ids = {item["id"] for item in controls["controls"]}
    for root in ("core", "packs", "ui/app", "ui/preview", "ui/shell", "workers"):
        for file in Path(root).rglob("*"):
            if file.suffix in {".ts", ".py", ".vue", ".cjs", ".js", ".html", ".css", ".json"}:
                inspect_code(file.as_posix(), file.read_text("utf-8"), ids)
    Path("out").mkdir(exist_ok=True)
    Path("out/sbom.json").write_text(json.dumps(sbom(), indent=2), "utf-8")


if __name__ == "__main__":
    main()
