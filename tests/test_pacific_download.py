"""Only offer a stored polygon layer when the projection preserves its edges."""

import hashlib
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sa_agent.intent import lineage_request
from sa_data import parcels
from sa_server.api import create_app
from sa_spec.models import Issue
from test_lineage import run
from test_pacific_seams import crossing


@pytest.mark.parametrize("coverage", [True, False])
def test_K01_05_K18_03_recheck_layer_before_direct_download_and_zip(tmp_path, coverage):
    api = create_app(tmp_path, "http://testserver", "local-test")
    service = api.state.service
    key = service.db.create()
    statement = "源 EPSG:3832，计算投影 EPSG:3395，学校周边做500米缓冲区，" + (
        "导出覆盖面" if coverage else "导出未覆盖面"
    )
    with patch.object(parcels, "_check_pacific_edges", return_value=None):
        prior = run(service, key, statement, crossing())["current"]
        assert prior["gpkgId"] and prior["area"] > 4000000000
    with pytest.raises(Issue, match="crs"):
        service.db.vector_file(key, 1, coverage=coverage)
    request = run(service, key, "把第1版缓冲结果打包")
    entry = request["entries"][-1]
    assert not entry.get("bufferBundle") and "180°" in entry["answer"] and "未打包" in entry["answer"]
    assert request["current"] == prior
    # A continuous second projection of a partially covered parcel produces
    # a valid file for each branch, with independent saved digests.
    revise = statement.replace("3395", "3832").replace("500米", "40米")
    fixed = run(service, key, revise, crossing())["current"]
    assert fixed["version"] == 2 and 0 < fixed["covered"] < 10000
    suffix = "coverage" if coverage else "uncovered"
    base = f"/api/chats/{key}/version/"
    headers = {"authorization": "Bearer local-test"}
    with TestClient(api) as client:
        rejected = client.get(base + "1/" + suffix, headers=headers)
        assert rejected.status_code == 409 and "content-disposition" not in rejected.headers
        answer = client.get(base + "2/" + suffix, headers=headers)
        assert (
            answer.status_code == 200 and hashlib.sha256(answer.content).hexdigest() == fixed["gpkgId"]
        )
    ready = run(service, key, "把第2版缓冲结果打包")
    assert ready["entries"][-1]["bufferBundle"]["version"] == 2
    assert ready["current"] == fixed


@pytest.mark.parametrize(
    "words,version",
    [
        ("把第1版缓冲结果打包", 1),
        ("请把第２版的缓冲区结果打包。", 2),
        ("帮我把地块覆盖包打包", None),
        ("下载第3版的缓冲结果", 3),
    ],
)
def test_K07_03_K18_03_pack_just_the_selected_version(words, version):
    request = lineage_request(words)
    assert request.action == "lineage" and request.query == {"bufferBundle": True, "version": version}


@pytest.mark.parametrize(
    "words", ["把第0版缓冲结果打包", "把第1版和第2版缓冲结果打包", "把第1版缓冲结果打包再改成800米"]
)
def test_K07_03_K18_03_no_guess_for_combined_packaging(words):
    assert lineage_request(words) is None


def test_K07_03_K18_03_do_not_join_version_digits():
    with pytest.raises(Issue, match="params"):
        lineage_request("把第１ ２版缓冲结果打包")
