"""Portable attachment diagnostics retain the count and original line without exposing cell values."""

import json

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.registry import execute
from test_csv_points import table
from test_original_row_positions import reversed_pairs


def selected_points():
    source = (
        "北坐标,备注,私有点号,东坐标\r\n"
        "3320000,内部数据,001,500020\r\n"
        "3320001,内部数据,001,500030\r\n"
        "3320002,内部数据,002,坏值\r\n"
        "1e999,内部数据,003,500040\r\n"
        "3320003,内部数据,004\r\n"
        "3320004,内部数据,,500050"
    )
    return table(
        source,
        "gbk",
        codec="gbk",
        site_key="私有点号",
        site_east="东坐标",
        site_north="北坐标",
        source_epsg=4547,
    )


def multiple(count):
    return table("点号,东坐标,北坐标,EPSG\n" + "私有点号,坏值,3320000,4547\n" * count)


@pytest.mark.parametrize(
    "file,issue,lines,columns",
    [
        (selected_points(), "csv_rows", [3, 4, 5, 6, 7], [3, 4, 1, None, 3]),
        (
            reversed_pairs(),
            "survey_rows",
            [3, 5, 6, 7, 8, 9, 10, 11],
            [8, 7, 1, 8, "6、5", "3、2", None, 4],
        ),
    ],
)
def test_K18_03_K01_03_attachment_details_exclude_private_cells(tmp_path, file, issue, lines, columns):
    client = TestClient(
        create_app(tmp_path, "http://testserver", "unit"),
        headers={"Authorization": "Bearer unit", "origin": "http://testserver"},
    )
    response = client.post("/api/attachments/summary", json={"files": [file.model_dump()]})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json() == execute("data.summary", {}, [file]).result
    assert response.json()["issues"] == [issue]
    layer = response.json()["layers"][0]
    assert not {"bounds", "crs", "count"}.intersection(layer)
    report = layer["rowReport"]
    assert report["total"] == len(lines) and len(report["examples"]) == len(lines)
    for msg, line, col in zip(report["examples"], lines, columns, strict=True):
        assert msg.startswith(f"第 {line} 行")
        if col is not None:
            assert f"第 {col} 列" in msg
    assert str(len(lines)) + " 条错误记录" in layer["summary"] and "第 3 行" in layer["summary"]
    assert not any(
        value in response.text
        for value in ["私有点号", "内部数据", "坏值", "3320000", "500030", file.content]
    )
    assert not client.get("/api/chats").json()


@pytest.mark.parametrize("count", [1, 2, 8, 9, 2000])
def test_K01_03_K18_03_examples_are_limited_but_total_is_exact(count):
    info = execute("data.summary", {}, [multiple(count)]).result["layers"][0]
    assert info["issues"] == ["csv_rows"]
    report = info["rowReport"]
    assert report["total"] == count and len(report["examples"]) == min(count, 8)
    assert str(count) + " 条错误记录" in info["summary"] and "第 2 行" in info["summary"]
    assert all(v.startswith(f"第 {i} 行") for i, v in enumerate(report["examples"], 2))
    assert len(json.dumps(report, ensure_ascii=False).encode()) < 4096
    assert "私有点号" not in str(info) and "坏值" not in str(info)


def test_K01_03_reports_belong_to_their_own_attachment():
    files = [
        selected_points(),
        reversed_pairs().model_copy(update={"name": "测量点.csv"}),
        multiple(9).model_copy(update={"name": "取水点.csv"}),
    ]
    result = execute("data.summary", {}, files).result
    assert result["issues"] == ["csv_rows", "survey_rows"]
    assert [item["rowReport"]["total"] for item in result["layers"]] == [5, 8, 9]
