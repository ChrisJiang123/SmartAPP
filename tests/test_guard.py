import pytest

from tools.guard import check_license, check_versions, inspect_code


@pytest.mark.parametrize(
    "name,body",
    [
        ("core/sa_data/reader.py", "from sa_server import app"),
        ("core/sa_data/reader.py", "import sa_agent"),
        ("core/sa_agent/run.py", "title='SmartGIS'"),
        ("ui/app/App.vue", "<button>确认执行</button>"),
        ("packs/gis/to.py", "import packs.survey"),
        ("core/sa_agent/other.py", "import shapely"),
    ],
)
def test_invalid_boundaries(name, body):
    with pytest.raises(ValueError):
        inspect_code(name, body, {"input"})


@pytest.mark.parametrize("lic", ["GPL-3.0", "AGPL-3.0", "unknown", "CC-BY-NC", "MIT AND GPL-2.0"])
def test_forbidden_license(lic):
    with pytest.raises(ValueError):
        check_license(lic)


def test_release_versions_are_synchronized(tmp_path):
    import json
    import shutil
    from pathlib import Path

    check_versions(Path.cwd())
    for path in ["package.json", "package-lock.json", "uv.lock", "pyproject.toml"]:
        shutil.copyfile(path, tmp_path / path)
    lock = tmp_path / "package-lock.json"
    data = json.loads(lock.read_text("utf8"))
    data["packages"][""]["version"] = "bad"
    lock.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match="版本"):
        check_versions(tmp_path)
