"""Archive B used scalar magnitudes in check rows and vector magnitudes for statistics."""

import base64
import hashlib
import json
import sqlite3

import numpy as np
import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_survey_bundle import session, unpack


def export(app, key):
    return execute("survey.archive", {"version": 1}, [], workspace=ProjectRef(app.db.path, key))


def magnitudes(rows):
    residual = np.array([complex(r["deltaE"], r["deltaN"]) for r in rows])
    return [float(abs(r)) for r in residual], np.abs(residual)


def test_K18_03_check_rows_and_csv_match_archive_without_rounding_statistics(tmp_path):
    app, key, record = session(tmp_path / "复核.smartapp")
    checks = [r for r in record["rows"] if r["role"] == "check"]
    scalar, vector = magnitudes(checks)
    assert [r["horizontal"] for r in checks] == scalar
    assert record["stats"]["maxCheckHorizontal"] == float(max(vector))
    assert record["stats"]["checkRmse"] == float(np.sqrt(np.mean(vector**2)))
    receipt = export(app, key).result
    raw = base64.b64decode(receipt["archive"], validate=True)
    assert hashlib.sha256(raw).hexdigest() == receipt["sha256"]
    assert [float(row["radial_m"]) for row in unpack(raw)[1]] == scalar


def test_K01_05_older_vector_magnitudes_in_export_stay_exact(tmp_path):
    app, key, _ = session(tmp_path / "旧测区.smartapp")
    with sqlite3.connect(app.db.path) as db:
        record = json.loads(db.execute("SELECT result FROM versions WHERE num=1").fetchone()[0])
        record.pop("residualFormat", None)
        _, lengths = magnitudes(record["rows"])
        for row, length in zip(record["rows"], lengths, strict=True):
            row["horizontal"] = float(length)
        db.execute("UPDATE versions SET result=? WHERE num=1", (json.dumps(record),))
    receipt = export(app, key).result
    raw = base64.b64decode(receipt["archive"], validate=True)
    assert [float(row["radial_m"]) for row in unpack(raw)[1]] == list(lengths[4:])
    assert export(app, key).result == receipt


@pytest.mark.parametrize("change", ["$.residualFormat", "$.rows[6].horizontal"])
def test_K01_05_reject_unknown_format_or_tampered_length(tmp_path, change):
    app, key, _ = session(tmp_path / "残差.smartapp")
    with sqlite3.connect(app.db.path) as db:
        db.execute("UPDATE versions SET result=json_set(result,?,42) WHERE num=1", (change,))
    assert export(app, key).error == "integrity"
