"""Column-specific feedback from both standard point tables and user-selected fields."""

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_declared_buffer import school
from test_gis import Q
from test_site_columns import SELECTION

HEADER = "备注,纵距,测站编码,横距,EPSG"
FIRST = "隐藏信息,3300000,001,500000,4547"


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ("备注,3300001, 001 ,500001,4547", ("测站编码", "重复", "第 2 行")),
        ("备注,3300001,,500001,4547", ("测站编码", "点号")),
        ("备注,3300001,002,5_00000,4547", ("横距", "十进制")),
        ("备注,3300001,002,,4547", ("横距", "十进制")),
        ("备注,Infinity,002,500001,4547", ("纵距", "十进制")),
        ("备注,NaN,002,500001,4547", ("纵距", "十进制")),
        ("备注,1e999,002,500001,4547", ("纵距", "有限")),
        ("备注,3300001,002,500001,4548", ("EPSG", "冲突")),
        ("备注,3300001,002,500001,invalid", ("EPSG", "未识别")),
        ("备注,3300001,002,500001", ("4 列", "5 列")),
        ("备注,3300001,002,500001,4547,0", ("6 列", "5 列")),
        ('"备注,3300001,002,500001,4547', ("引号",)),
        ("甲" * 1024 + ",3300001,002,500001,4547", ("长度",)),
    ],
)
def test_K18_03_K01_03_selected_row_details(row, expected):
    source = table(f"{HEADER}\r\n{FIRST}\r\n{row}", **SELECTION)
    copy = source.model_copy(deep=True)
    reply = execute("gis.buffer", Q, [source, school()[1]])
    assert reply.error == "csv_rows" and not reply.result and not reply.choice
    assert source == copy and len(reply.notices) == 1
    notice = reply.notices[0]
    assert notice.startswith("第 3 行") and all(value in notice for value in expected)
    assert "隐藏信息" not in notice and "500001" not in notice


@pytest.mark.parametrize("axis", ["EN", "NE"])
def test_K01_03_xy_header_matches_physical_field(axis):
    raw = "id,Y,X,EPSG\n01,3300000,5_00000,4547\n02,1e999,500000,4547"
    bad = table(raw, xy_order=axis)
    for command, query in [("data.check", {}), ("crs.geographic", {"title": "经纬度"})]:
        reply = execute(command, query, [bad])
        assert reply.error == "csv_rows" and len(reply.notices) == 2
        assert "X" in reply.notices[0] and "Y" not in reply.notices[0]
        assert "Y" in reply.notices[1] and "X" not in reply.notices[1]
        assert "5_00000" not in str(reply)


@pytest.mark.parametrize("sep", ["\r", "\r\n", "\n"])
def test_K01_03_K18_03_gbk_user_columns_report_private_and_in_original_order(sep):
    lines = ['备注,北,"点,号",东', "私有,1,编号001,2", "私有,1,编号001,2", "私有,坏值,编号002,3"]
    lines.extend(f"私有,2,编号{i},1e999" for i in range(3, 12))
    source = table(
        sep.join(lines),
        "gbk",
        codec="gbk",
        site_key="点,号",
        site_east="东",
        site_north="北",
        source_epsg=4547,
    )
    reply = execute("gis.buffer", Q, [source, school()[1]])
    assert reply.error == "csv_rows" and len(reply.notices) == 9
    assert "11 条" in reply.notices[0]
    for line, column in ((3, 3), (4, 2), (5, 4)):
        row = reply.notices[line - 2]
        assert row.startswith(f"第 {line} 行") and f"第 {column} 列" in row
    assert "第 2 行" in reply.notices[1]
    assert not any(word in str(reply) for word in ["私有", "编号001", "点,号", "坏值", "1e999"])
