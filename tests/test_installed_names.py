"""Product labels must be checked in generated files, installed code and filenames."""

import pytest

from tools.product_scan import check_code, check_tree, installed


def test_K18_04_language_constants_nested_in_backend_functions():
    old = "Smart" + "Survey"
    unit = compile("def record():\n    return " + repr(old), "service.py", "exec")
    with pytest.raises(ValueError, match="service"):
        check_code("service", unit)
    check_code("service", compile("name='SmartApp'", "service.py", "exec"))


@pytest.mark.parametrize(
    ("folder", "file", "body"),
    [
        ("dist", "main.js", "Smart" + "GIS"),
        ("app", "main.cjs", "Smart" + "LiDAR"),
        ("app", "package.json", "a." + "sgproj"),
        ("dist", "logo." + "sgdraw", ""),
        ("backend/runtime", "gateway.toml", "Smart" + "Geo"),
        ("backend/runtime", "sg_" + "old.pyd", ""),
        ("dist", "picture.svg", "Smart" + "Photo"),
    ],
)
def test_K18_04_generated_assets_and_paths(tmp_path, folder, file, body):
    data = tmp_path / "resources" / folder
    data.mkdir(parents=True)
    (data / file).write_text(body, encoding="utf8")
    with pytest.raises(ValueError):
        check_tree(tmp_path)


def test_K18_04_license_text_and_missing_frozen_app(tmp_path):
    for part in ["app", "dist", "backend/runtime"]:
        folder = tmp_path / "resources" / part
        folder.mkdir(parents=True)
        (folder / "a.json").write_text('"SmartApp"')
    notices = tmp_path / "resources/backend/runtime/notices"
    notices.mkdir()
    (notices / "license.txt").write_text("Smart" + "GIS")
    assert check_tree(tmp_path)["texts"] == 3
    with pytest.raises(FileNotFoundError):
        installed(tmp_path)
