"""Physical memory currently available for local reads, in bytes."""

import ctypes
import os
import sys


class _Status(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32),
        ("load", ctypes.c_uint32),
        ("total", ctypes.c_uint64),
        ("available", ctypes.c_uint64),
        ("total_page", ctypes.c_uint64),
        ("available_page", ctypes.c_uint64),
        ("virtual", ctypes.c_uint64),
        ("available_virtual", ctypes.c_uint64),
        ("extended_virtual", ctypes.c_uint64),
    ]


def available() -> int:
    if sys.platform == "win32":
        status = _Status()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError
        return int(min(status.available, status.available_virtual, status.available_page))
    try:
        pages = os.sysconf("SC_AVPHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
    except (ValueError, AttributeError) as exc:
        raise OSError from exc
    if min(pages, size) <= 0:
        raise OSError
    return int(pages * size)
