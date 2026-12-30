"""Apply pinned file-index and ZIP checks to the five current scientific exports."""

import argparse
import hashlib
import io
import subprocess
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

from replay_professional import select
from replay_runner import run_generated
from replay_stored_versions import SOURCE, generate
from replay_template_exports import TEMPLATE, templates
from sa_spec.models import Json

from tools.replay_migrated import REVISION

SPEC = "core/sg_spec/plan_contract.py"
ENGINE = "smartgis/engine.py"
STORE = "smartgis/run_store.py"
HASHES = {
    SPEC: "34131191f96ac11103258b0478941ca8bd1b449779b7e9a68f4f4631d3f72588",
    ENGINE: "38ea6bce58ae794f582ebce47da9b61d5f03eab6cd116a1dbf3c98dd1bcb8da0",
    STORE: "3adca3f3e93ebedf3676dfc1ea229a178e9e847053c7388fedfc54cf30b63d10",
}


def pinned(name: str, raw: bytes) -> str:
    if hashlib.sha256(raw).hexdigest() != HASHES[name]:
        raise ValueError(f"归档摘要不符 {name}")
    return raw.decode("utf-8-sig")


def contents(data: bytes) -> dict[str, bytes]:
    with ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        assert names and len(set(names)) == len(names)
        assert not set(names) & {"manifest.json", "agent.json", "report.txt"}
        assert all(item.file_size > 0 for item in z.infolist())
        return {name: z.read(name) for name in names}


def verify_records(files: dict[str, bytes], index: Json) -> None:
    assert index == {
        name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in files.items()
    }


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {name: pinned(name, read(name)) for name in HASHES}
    required = {k: v[2] for k, v in templates(read(TEMPLATE)).items()}
    return "\n\n".join(
        [
            """from __future__ import annotations
import hashlib
import io
import json
import zipfile
from types import SimpleNamespace

import pytest

from replay_export_review import contents, verify_records
from replay_template_exports import COMMANDS, export

Problem=ValueError
zh_cn=SimpleNamespace(RUN_MISMATCH="mismatch")""",
            *select(sources[SPEC], ("canonical", "digest")),
            *select(sources[ENGINE], ("file_index", "pack")),
            *select(sources[STORE], ("_require", "_check_bundle")),
            f"REQUIRED={required!r}",
            CASE,
            generate(read(SOURCE)),
        ]
    )


# Wrap only for the old checker. Never include these metadata files in current downloads.
CASE = """
@pytest.mark.parametrize('goal',list(COMMANDS))
def test_original_file_index_and_checks(tmp_path,goal,subtests):
    files=contents(export(tmp_path,goal))
    expected=REQUIRED[goal]
    if goal=='raster_zonal':
        expected+=('zonal_balance.csv',)
    assert set(expected)==set(files)
    verify_records(files,file_index(files))
    plan={'specification':{'required_deliverables':list(expected),'goal':goal}}
    output={**files,'agent.json':canonical(plan),'report.txt':b'replay'}
    metadata={'plan':plan,'outputs':file_index(output),'delivery_review':{'files':sorted(expected)}}
    wrapped={**output,'manifest.json':canonical(metadata)}
    _check_bundle(pack(wrapped),metadata)
    for name,original in files.items():
        with subtests.test(name=name):
            changed=original[:-1]+bytes([original[-1]^1])
            for sample in (changed,original[:-1],b''):
                with pytest.raises(Problem,match='mismatch'):
                    _check_bundle(pack({**wrapped,name:sample}),metadata)
            with pytest.raises(Problem,match='mismatch'):
                _check_bundle(pack({k:v for k,v in wrapped.items() if k!=name}),metadata)
    with pytest.raises(Problem,match='mismatch'):
        _check_bundle(pack({**wrapped,'unexpected':b'123'}),metadata)
"""


def run(archive: Path) -> int:
    def read(name: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{name}"]
        )

    return run_generated(prepare(read))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
