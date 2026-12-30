"""An invalid layer must stay visible without becoming a valid parcel selection."""

import base64
import hashlib

import pytest
from test_geopackage import package


@pytest.mark.parametrize("bad", [False, True])
def test_K18_03_K01_03_catalog_uses_real_registered_command(bad):
    from replay_geopackage import inspect

    raw = base64.b64decode(package("UPDATE gpkg_geometry_columns SET z=1" if bad else "").content)
    value = inspect(raw, 4547)
    assert value["sha256"] == hashlib.sha256(raw).hexdigest()
    assert value["source"] == 4547 and value["candidates"] == int(not bad)
    assert bool(value["layers"][0]["issues"]) == bad


def test_K18_03_replay_directory_guard():
    from replay_geopackage import Problem, inspect

    with pytest.raises(Problem):
        inspect(b"bad", 4547)


def test_K18_03_only_pinned_test_and_generators_are_accepted(monkeypatch):
    import replay_geopackage as module

    assert set(module.HASHES) == {
        "tests/test_geopackage.py",
        "smartgis/formats.py",
        "smartgis/vector.py",
    }
    contents = {path: path.encode() for path in module.HASHES}
    monkeypatch.setattr(
        module, "HASHES", {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()}
    )
    for changed in contents:
        with pytest.raises(ValueError, match="摘要"):
            module.prepare(
                lambda name, target=changed: contents[name] + (b"!" if name == target else b"")
            )
