"""An old-style envelope is built only in tests. The actual deliverables stay unmodified."""

import hashlib
import io
from zipfile import ZipFile

import pytest
import replay_export_review as replay
from sa_data.result_archive import bundle


@pytest.mark.parametrize("path", list(replay.HASHES))
def test_K18_03_verify_all_digests_before_extracting_code(path):
    expected = list(replay.HASHES)
    with pytest.raises(ValueError, match=path):
        replay.pinned(path, b"untrusted")
    assert list(replay.HASHES) == expected


def test_K18_03_envelope_never_overwrites_or_replaces_an_export():
    files = {"图.tif": bytes(131072) + b"a", "检查.csv": b"ok"}
    assert replay.contents(bundle(files)) == files
    index = {k: {"bytes": len(v), "sha256": hashlib.sha256(v).hexdigest()} for k, v in files.items()}
    replay.verify_records(files, index)
    for bad in [{}, dict(index, unknown=index["图.tif"]), {**index, "检查.csv": index["图.tif"]}]:
        with pytest.raises(AssertionError):
            replay.verify_records(files, bad)
    for name in ["agent.json", "report.txt", "manifest.json"]:
        with pytest.raises(AssertionError):
            replay.contents(bundle({**files, name: b"old metadata"}))
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr("same", b"one")
        with pytest.warns(UserWarning, match="Duplicate"):
            z.writestr("same", b"two")
    with pytest.raises(AssertionError):
        replay.contents(buffer.getvalue())
