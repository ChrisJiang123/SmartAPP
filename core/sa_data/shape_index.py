"""Read-only record checks per the ESRI Shapefile Technical Description, tables 1, 2 and 17."""

from struct import unpack_from

from sa_spec.models import Issue


def header(data: bytes) -> int:
    if len(data) < 100:
        raise Issue("shp_index")
    code, words = unpack_from(">i20xi", data)
    version, kind = unpack_from("<ii", data, 28)
    if code != 9994 or version != 1000 or words * 2 != len(data):
        raise Issue("shp_index")
    return int(kind)


def check_index(shp: bytes, shx: bytes | None) -> None:
    kind = header(shp)
    if shx is not None and (header(shx) != kind or (len(shx) - 100) % 8):
        raise Issue("shp_index")
    offset = 100
    index = 100
    number = 1
    while offset < len(shp):
        if offset + 12 > len(shp):
            raise Issue("shp_index")
        record, length = unpack_from(">ii", shp, offset)
        if record != number or length < 2 or offset + 8 + length * 2 > len(shp):
            raise Issue("shp_index")
        shape = unpack_from("<i", shp, offset + 8)[0]
        if shape not in (0, kind):
            raise Issue("shp_index")
        if shx is not None and (
            index + 8 > len(shx) or unpack_from(">ii", shx, index) != (offset // 2, length)
        ):
            raise Issue("shp_index")
        index += 8
        number += 1
        offset += 8 + length * 2
    if shx is not None and index != len(shx):
        raise Issue("shp_index")
