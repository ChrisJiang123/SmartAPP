"""Re-run the two neighbouring chat thresholds with actual files on disk."""

import base64
import json
from decimal import Decimal

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_cli import invoke
from test_lineage import run
from test_threshold_precision import LONG, PREFIX, SUFFIX
from test_zonal import parcels


@pytest.mark.parametrize("zonal", [False, True])
def test_K03_06_K18_03_cli_threshold_replay_and_reopen(tmp_path, zonal):
    source = pair()
    params = {"band": 1}
    command = "rs.change"
    if zonal:
        source.append(parcels([(0, -20, 40, 0)]))
        params["source"] = 4547
        command = "rs.zonal"
    paths = []
    for item in source:
        path = tmp_path / item.name
        if item.name.endswith(".tif"):
            path.write_bytes(base64.b64decode(item.content))
        else:
            path.write_text(item.content, encoding="utf8")
        paths.append(str(path))

    def replay(values):
        prefix = json.dumps(params)[:-1] + ',"threshold":'
        raw = "[" + ",".join(prefix + value + "}" for value in values) + "]"
        return invoke(command, "--params", raw, "--input", *paths)

    folder = tmp_path / "复算.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    tail = SUFFIX if zonal else ""
    invalid = run(app, key, PREFIX + LONG + tail, source)
    status, reply = replay(["5", LONG])
    assert status == 1 and reply["error"] == "params" and "results" not in reply
    assert reply["notices"][0] in invalid["entries"][-1]["answer"] and not invalid["current"]

    values = ["5", "5.000000000000001"]
    first = run(app, key, PREFIX + values[0] + tail, source)["current"]
    second = run(app, key, "阈值改为" + values[1])["current"]
    reopened = Service(Project(folder))
    status, reply = replay(values)
    assert status == 0 and len(reply["results"]) == 2
    for version, expected, value, count, row in zip(
        (1, 2), (first, second), values, (2, 0), reply["results"], strict=True
    ):
        direct = execute(command, dict(params, threshold=Decimal(value)), source)
        actual = row["result"]
        assert not row["error"] and not direct.error
        # GeoJSON position tuples in memory become arrays on the wire.
        assert actual == direct.model_dump(mode="json")["result"]
        assert actual["stats"]["area"] == 100 * count
        assert actual["stats"]["changed"] == count
        assert Decimal(str(actual["query"]["threshold"])) == Decimal(value)
        assert reopened.db.read(key, version)["current"] == expected
        for field in ("query", "stats", "preview"):
            assert actual[field] == expected[field]
        if zonal:
            assert actual["zonal"] == expected["zonal"]
            assert actual["zonal"]["rows"][0]["changed"] == count
        archive = reopened.db.raster(key, version, archive=True)
        assert archive == base64.b64decode(actual["archive"])
