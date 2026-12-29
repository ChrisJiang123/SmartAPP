"""TIFF 6.0 §13 code stream tests, with an independent literal-only encoder."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_data.tiff_lzw import expand
from sa_spec.models import File, Issue
from sa_tools.registry import execute


def coded(items):
    bits = "".join(format(code, "09b") for code in items)
    bits += "0" * (-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        ([256, 65, 66, 258, 260, 257], b"ABABABA"),
        ([256, 1, 2, 256, 3, 4, 257], bytes([1, 2, 3, 4])),
        ([256, 0, 258, 259, 260, 257], bytes(10)),
    ],
)
def test_K18_03_dictionary_reset_and_next_code(codes, expected):
    assert expand(coded(codes), len(expected)) == expected


@pytest.mark.parametrize(
    ("codes", "size"),
    [
        ([65, 66, 257], 2),
        ([256, 65, 66], 2),
        ([256, 65, 66, 257], 1),
        ([256, 65, 66, 257], 3),
        ([256, 258, 257], 1),
        ([256, 65, 260, 257], 2),
        ([256, 0, 258, 259, 260, 257], 8),
        ([256, 1, 2, 256, 258, 257], 4),
    ],
)
def test_K18_03_bad_or_truncated_lzw(codes, size):
    with pytest.raises(Issue):
        expand(coded(codes), size)


def strip_file(planar, order, predict):
    values = np.array([[[1, 4], [3, 8], [5, 7]], [[1, 3], [2, 9], [8, 2]]], dtype=order + "u2")
    stored = values.copy()
    if predict:
        stored[:, 1:] -= values[:, :-1]
    stream = io.BytesIO()
    tif.imwrite(
        stream,
        values if planar == "contig" else values.transpose(2, 0, 1),
        byteorder=order,
        planarconfig=planar,
        photometric="minisblack",
        rowsperstrip=1,
        metadata=None,
        extratags=[
            (316, "H", 1, 2 if predict else 1, False),
            (33550, "d", 3, (4, 2, 0), False),
            (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
        ],
    )
    # A literal stream per row and, in separate layout, per band.
    rows = stored if planar == "contig" else stored.transpose(2, 0, 1).reshape(-1, 3)
    offsets = []
    sizes = []
    stream.seek(0, 2)
    for row in rows:
        offsets.append(stream.tell())
        enc = coded([256, *row.tobytes(), 257])
        sizes.append(stream.write(enc))
    stream.seek(0)
    with tif.TiffFile(stream, mode="r+") as doc:
        tags = doc.pages[0].tags
        tags[259].overwrite(5)
        tags[273].overwrite(offsets)
        tags[279].overwrite(sizes)
        stream.seek(tags[316].offset)
        stream.write((317).to_bytes(2, "little" if order == "<" else "big"))
    return File(name="两层.tif", content=base64.b64encode(stream.getvalue()).decode()), values


@pytest.mark.parametrize("planar", ["contig", "separate"])
@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("predict", [False, True])
def test_K18_03_lzw_strips(planar, order, predict):
    item, v = strip_file(planar, order, predict)
    answer = execute("data.check", {}, [item])
    assert not answer.error
    for band, layer in enumerate(answer.result["bands"]["layers"]):
        assert layer["stats"]["mean"] == v[:, :, band].mean()
    reply = execute("rs.ndvi", {"red_band": 1, "nir_band": 2}, [item])
    assert not reply.error
    grid = tif.imread(io.BytesIO(base64.b64decode(reply.result["geotiff"])))
    red, nir = v.astype("float64").transpose(2, 0, 1)
    assert np.array_equal(grid, (nir - red) / (nir + red))


def test_K18_03_tiff_code_width_transitions():
    # Independent literal stream. Decoder switches after dictionary entries 510, 1022, 2046.
    sequence = bytes(n % 251 for n in range(3800))
    fields = ["100000000"]
    for index, value in enumerate(sequence):
        width = 9 if index < 254 else 10 if index < 766 else 11 if index < 1790 else 12
        fields.append(format(value, f"0{width}b"))
    fields.extend(["000100000000", "001100001", "100000001"])
    bits = "".join(fields)
    bits += "0" * (-len(bits) % 8)
    raw = int(bits, 2).to_bytes(len(bits) // 8, "big")
    assert expand(raw, len(sequence) + 1) == sequence + b"a"
    with pytest.raises(Issue):
        expand(raw[:-2], len(sequence) + 1)
