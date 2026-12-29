"""Reject ambiguous binary input before decoding attachments or logging their digests."""

import base64
import re
from io import DEFAULT_BUFFER_SIZE
from pathlib import PurePath

from sa_spec.models import File, Issue

from sa_data import memory

_SYMBOLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_BODY = re.compile(r"[a-zA-Z0-9+/]+")


def decoded_size(text: str) -> int:
    """Return the exact byte count without decoding or copying the input."""
    if not text or len(text) % 4:
        raise ValueError("base64")
    padding = 2 if text.endswith("==") else int(text.endswith("="))
    end = len(text) - padding
    # RFC 4648 section 3.5 requires unused low bits of the final symbol to be zero.
    if padding and text[end - 1] not in _SYMBOLS[:: 1 << (2 * padding)]:
        raise ValueError("base64")
    if not _BODY.fullmatch(text, 0, end):
        raise ValueError("base64")
    return len(text) // 4 * 3 - padding


_ERRORS = {
    ".csv": "csv_encoding",
    ".tif": "raster",
    ".tiff": "raster",
    ".zip": "zip_invalid",
    ".gpkg": "gpkg_input",
    **dict.fromkeys((".shp", ".dbf", ".shx", ".cpg", ".prj"), "parts"),
}


def check_batch(files: list[File]) -> None:
    """Check the initial allocation for multi-file binary reads, before decoding."""
    if len(files) < 2:
        return
    total = largest = 0
    for file in files:
        reason = _ERRORS.get(PurePath(file.name).suffix.lower())
        if reason is None:
            continue
        try:
            total += decoded_size(file.content)
        except ValueError as exc:
            raise Issue(reason) from exc
        largest = max(largest, len(file.content))
    # The decoder converts one ASCII string at a time to bytes. Domain-specific
    # checks for expanded archives, raster blocks and geometries still apply.
    try:
        if total and total + largest > memory.available():
            raise Issue("batch_memory")
    except OSError as exc:
        raise Issue("batch_memory") from exc


def _decode_exact(text: str, expected: int) -> bytes:
    raw = base64.b64decode(text, validate=True)
    if len(raw) != expected:
        raise ValueError("base64")
    return raw


def decode_blocks(text: str) -> bytearray:
    """Keep only a small slice of ASCII input alongside the decoded payload."""
    result = bytearray(decoded_size(text))
    view = memoryview(result)
    offset = 0
    width = 4 * DEFAULT_BUFFER_SIZE
    for start in range(0, len(text), width):
        expected = min(width // 4 * 3, len(result) - offset)
        block = _decode_exact(text[start : start + width], expected)
        view[offset : offset + len(block)] = block
        offset += len(block)
    return result


def binary(text: str) -> bytes:
    return _decode_exact(text, decoded_size(text))
