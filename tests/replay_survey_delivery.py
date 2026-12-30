"""Check the current ZIP bytes with archive B's original survey consistency function."""

import csv
import hashlib
import io
from collections.abc import Callable
from copy import deepcopy
from zipfile import ZipFile

from replay_professional import DIGESTS, select
from sa_spec.models import Json
from test_survey import Q

HASHES = {
    "smartgis/delivery.py": "890861e6ea773fd150bb9057c18f67ae2b623998a827445ec88a36cdb9394001",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "core/sg_data/formats.py": "e4db232fc8ea10cea5ce47de1c3207b0c0d15318f5a680ee915902491559bd5f",
}


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    return "\n\n".join(
        [
            """import csv
import io
import math
from types import SimpleNamespace
from collections import Counter
from collections.abc import Mapping
survey_review=SimpleNamespace(verify=verify)""",
            *select(sources["core/sg_data/formats.py"], ("needs_escape", "csv_cell")),
            *select(sources["smartgis/formats.py"], ("output",)),
            *select(
                sources["smartgis/delivery.py"],
                ("_require", "_table", "_csv_identifier", "_metrics", "_survey"),
            ),
        ]
    )


def check(validate: Callable[..., object], reference: Json, groups: Json, raw: bytes) -> None:
    with ZipFile(io.BytesIO(raw)) as z:
        assert sorted(z.namelist()) == ["check_distribution.csv", "residuals.csv", "transform.json"]
        files = {key: z.read(key) for key in z.namelist()}
    # Only the input-column declaration was added to this fixture's transform.json.
    # Derive it from the fixture schema, never from the result being checked.
    original = deepcopy(reference)
    original["statistics"]["parameters"]["input_columns"] = {
        "source": {"east": "e", "north": "n", "height": "h"},
        "reference": {"east": "ref_e", "north": "ref_n", "height": "ref_h"},
    }
    validate(Q, original, files, groups)
    # Keep the summary and distribution intact. A single swapped identity must fail.
    rows = list(
        csv.reader(io.StringIO(files["residuals.csv"].decode("utf-8-sig"), newline=""), strict=True)
    )
    rows[2][0] += "-changed"
    out = io.StringIO(newline="")
    csv.writer(out).writerows(rows)
    try:
        validate(Q, original, files | {"residuals.csv": out.getvalue().encode("utf-8-sig")}, groups)
    except ValueError as error:
        assert str(error) == "inconsistent delivery"
    else:
        raise AssertionError("残差表点号改变后仍通过")
