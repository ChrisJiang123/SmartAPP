"""Check product assets and our own frozen backend in a clean install of this build."""

from pathlib import Path
from types import CodeType

from tools.guard import LEGACY


def check(name: str, value: str) -> None:
    if LEGACY.search(value):
        raise ValueError(f"旧名称 {name}")


def check_code(name: str, code: CodeType) -> None:
    def walk(item: object) -> None:
        if isinstance(item, CodeType):
            walk(item.co_names)
            walk(item.co_varnames)
            walk(item.co_consts)
            walk(item.co_filename)
            walk(item.co_name)
        elif isinstance(item, (tuple, frozenset)):
            for field in item:
                walk(field)
        elif isinstance(item, str):
            check(name, item)
        elif isinstance(item, bytes):
            check(name, item.decode("utf8", "replace"))

    walk(code)


def check_tree(root: Path, *, dist: bool = False) -> dict[str, int]:
    counts = {"paths": 0, "texts": 0}
    if not root.is_dir():
        raise FileNotFoundError(root)
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        check(rel, rel)
        counts["paths"] += 1
        if not dist and not rel.startswith(
            ("resources/app/", "resources/dist/", "resources/backend/runtime/")
        ):
            continue
        if "/notices/" in rel or not path.is_file():
            continue
        if path.suffix.lower() in {
            ".txt",
            ".js",
            ".mjs",
            ".cjs",
            ".html",
            ".css",
            ".json",
            ".svg",
            ".toml",
            ".map",
            ".md",
            ".yaml",
        }:
            check(rel, path.read_text("utf-8"))
            counts["texts"] += 1
    return counts


def installed(root: Path) -> dict[str, int]:
    from PyInstaller.archive.readers import CArchiveReader

    counts = check_tree(root)
    path = root / "resources/backend/smartappd.exe"
    if not path.is_file():
        raise FileNotFoundError(path)
    # Only inspect binaries produced by the current build on this machine.
    outer = CArchiveReader(str(path))
    for entry in outer.toc:
        check(entry, entry)
    modules = outer.open_embedded_archive("PYZ.pyz")
    scanned = 0
    for name in modules.toc:
        check(name, name)
        if name.startswith(("sa_", "packs.")):
            code = modules.extract(name)
            if isinstance(code, CodeType):
                check_code(name, code)
                scanned += 1
    if not scanned or not counts["texts"]:
        raise ValueError("缺少程序代码或资源")
    counts["modules"] = scanned
    return counts


if __name__ == "__main__":
    assets = check_tree(Path("dist"), dist=True)
    if not assets["texts"]:
        raise ValueError("缺少界面文件")
    print(assets)
