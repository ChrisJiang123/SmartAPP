"""Build a Windows per-user test package from a clean staging directory."""

import base64
import hashlib
import importlib.metadata as meta
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / ".run/pack"
OUT = ROOT / "out"
VERSION = json.loads((ROOT / "package.json").read_text("utf8"))["version"]
NAME = f"SmartApp-{VERSION}-win-x64"
NSIS_HASH = "VKMiizYdmNdJOWpRGz4trl4lD++BvYP2irAXpMilheUP0pc93iKlWAoP843Vlraj8YG19CVn0j+dCo/hURz9+Q=="


def makensis() -> Path:
    folder = PACK / "nsis"
    archive = PACK / "nsis.7z"
    if not archive.exists():
        urllib.request.urlretrieve(
            "https://github.com/electron-userland/electron-builder-binaries/releases/download/nsis-3.0.4.1/nsis-3.0.4.1.7z",
            archive,
        )
    if base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode() != NSIS_HASH:
        raise RuntimeError("NSIS digest mismatch")
    folder.mkdir(exist_ok=True)
    subprocess.run(["tar", "-xf", archive, "-C", folder], check=True)
    return folder / "Bin/makensis.exe"


def freeze() -> None:
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--onedir",
        "--paths",
        "core",
        "--name",
        "smartappd",
        "--distpath",
        ".run/frozen",
        "--workpath",
        ".run/pyi",
        "--specpath",
        str(PACK),
        "--collect-data",
        "pyproj",
        "--collect-data",
        "mcp",
    ]
    for mod in [
        "uvicorn.logging",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.loops.asyncio",
        "uvicorn.lifespan.on",
    ]:
        args += ["--hidden-import", mod]
    for mod in [
        "mypy",
        "pytest",
        "PyInstaller",
        "setuptools",
        "importlinter",
        "tkinter",
        "ruff",
        "pathspec",
    ]:
        args += ["--exclude-module", mod]
    subprocess.run([*args, "core/sa_server/__main__.py"], check=True)


def notices(dest: Path) -> None:
    dest.mkdir()
    shutil.copy("out/sbom.json", dest)
    shutil.copy("docs/licenses.md", dest)
    cp = Path(sys.base_prefix) / "LICENSE.txt"
    if cp.is_file():
        shutil.copy(cp, dest / "python.txt")
    for name, info in json.loads(Path("docs/python-licenses.json").read_text("utf8")).items():
        if info.get("scope"):
            continue
        dist = meta.distribution(name)
        for rel in dist.files or []:
            if ".dist-info/" not in str(rel) or not rel.name.lower().startswith(
                ("license", "notice", "copying")
            ):
                continue
            file = Path(dist.locate_file(rel))
            if file.is_file():
                target = dest / name / Path(*rel.parts[1:])
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy(file, target)
    for path, item in json.loads(Path("package-lock.json").read_text("utf-8"))["packages"].items():
        if not path or item.get("dev"):
            continue
        for file in Path(path).glob("*"):
            if file.is_file() and file.name.lower().startswith(("license", "copying", "notice")):
                target = dest / "js" / path.removeprefix("node_modules/")
                target.mkdir(exist_ok=True, parents=True)
                shutil.copy(file, target)


def bundle(dest: Path) -> None:
    from sa_runtime.engine import verify_binary
    from sa_runtime.planner import executable

    verify_binary(executable())
    shutil.copytree(
        "node_modules/electron/dist", dest, ignore=shutil.ignore_patterns("default_app.asar")
    )
    (dest / "electron.exe").rename(dest / "SmartApp.exe")
    app = dest / "resources/app"
    app.mkdir(parents=True, exist_ok=True)
    (app / "package.json").write_text(
        json.dumps(
            {"name": "smartapp", "productName": "SmartApp", "main": "main.cjs", "version": VERSION}
        ),
        "utf8",
    )
    shutil.copy("ui/shell/main.cjs", app)
    shutil.copy("ui/shell/write-policy.cjs", app)
    shutil.copytree("dist", dest / "resources/dist")
    backend = dest / "resources/backend"
    shutil.copytree(".run/frozen/smartappd", backend)
    shutil.copytree(
        "runtime", backend / "runtime", ignore=shutil.ignore_patterns("contract-tests", "__pycache__")
    )
    shutil.copy(executable(), backend / "runtime/codex.exe")
    notices(dest / "notices")
    if any(
        p.name in {"rg.exe", "codex-voice-host.exe", "codex-code-mode-host.exe"}
        or p.suffix in {".smartapp", ".env", ".geojson"}
        for p in dest.rglob("*")
    ):
        raise RuntimeError("unexpected bundle content")


def main() -> None:
    os.chdir(ROOT)
    PACK.mkdir(exist_ok=True, parents=True)
    OUT.mkdir(exist_ok=True)
    if "--stage-only" not in sys.argv:
        freeze()
    staging = Path(tempfile.mkdtemp(prefix="bundle-", dir=PACK)) / "SmartApp"
    bundle(staging)
    (PACK / "staging.txt").write_text(str(staging), "utf8")
    installer = OUT / (NAME + ".exe")
    actions = []
    for item in sorted(staging.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        op = "RMDir" if item.is_dir() else "Delete"
        actions.append(f'{op} "$INSTDIR\\{item.relative_to(staging)}"')
    (PACK / "remove.nsh").write_text("\n".join(actions), "utf-8-sig")
    subprocess.run(
        [
            makensis(),
            "/V2",
            f"/DINPUT={staging}",
            f"/DOUTPUT={installer}",
            f"/DREMOVE={PACK / 'remove.nsh'}",
            ROOT / "installers/trial.nsi",
        ],
        check=True,
    )
    with installer.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    installer.with_suffix(".sha256").write_text(f"{digest}  {installer.name}\n", "utf8")
    print(installer, digest)


if __name__ == "__main__":
    main()
