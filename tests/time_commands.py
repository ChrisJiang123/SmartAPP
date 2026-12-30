"""Compare deterministic registered replies. Run from the root with PYTHONPATH=core;."""

import argparse
import base64
import hashlib
import io
import json
import statistics
import time
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import tifffile
from sa_spec.models import File
from sa_tools.registry import execute
from test_change import Q, pair
from test_gis import Q as BUFFER
from test_gis import files, layer
from test_ndvi import desktop_scene
from test_zonal import PARAMS, parcels


def multiband(shift):
    y, x = np.indices((192, 256))
    table = np.stack([((x + 3 * y + band) % 17 + 20).astype("uint16") for band in range(8)])
    table[6, 10:180, 5:130] += shift
    table[6, :10, :4] = 65535
    tags = ET.Element("GDALMetadata")
    for i, label in [(1, "Red"), (6, "NIR")]:
        ET.SubElement(tags, "Item", name="DESCRIPTION", sample=str(i), role="description").text = label
    buf = io.BytesIO()
    tifffile.imwrite(
        buf,
        table,
        planarconfig="separate",
        photometric="minisblack",
        metadata=None,
        compression="deflate",
        tile=(64, 64),
        extratags=[
            (33550, "d", 3, (10.0, 10.0, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
            (42112, "s", 0, ET.tostring(tags), False),
            (42113, "s", 0, "65535", False),
        ],
    )
    return File(name=f"八波段{shift}.tif", content=base64.b64encode(buf.getvalue()).decode())


def cases():
    a, b = multiband(0), multiband(10)
    return {
        "points": (
            "data.check",
            {},
            [layer(f"位置{i}", "Point", [[500000 + i, 3320000]]) for i in range(2)],
        ),
        "buffer": ("gis.buffer", BUFFER, files()),
        "change": ("rs.change", Q, pair()),
        "zonal": ("rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 15, 0)])]),
        "index": ("rs.ndvi", {}, [desktop_scene()]),
        "eight-index": ("rs.ndvi", {}, [a]),
        "eight-change": ("rs.change", Q | {"band": 7}, [a, b]),
    }


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def checked(name, reply):
    if reply.error or reply.choice or not reply.result:
        raise ValueError(f"未得到完整结果 {name}")
    return digest(reply.model_dump(mode="json"))


def source(command, params, files_in):
    return digest([command, params, [f.model_dump(mode="json") for f in files_in]])


def measure(group, repeat):
    if repeat < 1 or not group:
        raise ValueError("请至少运行一轮")
    rows = {}
    for label, (command, params, files_in) in group.items():
        fingerprint = source(command, params, files_in)
        baseline = checked(label, execute(command, params, files_in))
        timings = []
        for _ in range(repeat):
            start = time.perf_counter_ns()
            reply = execute(command, params, files_in)
            timings.append((time.perf_counter_ns() - start) / 1e6)
            if checked(label, reply) != baseline or source(command, params, files_in) != fingerprint:
                raise ValueError(f"前后内容不一致 {label}")
        rows[label] = {
            "command": command,
            "input": fingerprint,
            "reply": baseline,
            "repeat": repeat,
            "minMs": min(timings),
            "medianMs": statistics.median(timings),
            "maxMs": max(timings),
        }
    return rows


def verify(earlier, later):
    if not earlier or earlier.keys() != later.keys():
        raise ValueError("计时题目有变化")
    for label, left in earlier.items():
        if any(left.get(k) != later[label][k] for k in ("command", "input", "reply", "repeat")):
            raise ValueError(f"复测内容有变化 {label}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=35)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    report = measure(cases(), args.repeat)
    if args.compare:
        verify(json.loads(args.compare.read_text("utf-8-sig")), report)
    print(json.dumps(report, indent=2))
