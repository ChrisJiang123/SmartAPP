"""Compare per-request and desktop WAL lifetimes using disposable projects."""

from collections import defaultdict
from contextlib import closing, nullcontext
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from sa_agent.work import Service
from sa_spec.models import File, Json
from sa_tools.project import Project
from test_change import pair
from test_ndvi import scene
from test_zonal import parcels
from test_zonal_lookup import ENVELOPES, ZONAL_ASK


def sample(
    groups: list[tuple[str, list[File]]], answers: dict[int, Json], active: bool, repeats: int
) -> list[float]:
    with TemporaryDirectory() as folder:
        db = Project(Path(folder) / "计时.smartapp")
        app = Service(db)
        with db.desktop_session() if active else nullcontext():
            with closing(db.connect()) as check:
                assert check.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
                assert check.execute("PRAGMA synchronous").fetchone()[0] == 2
            costs: dict[int, list[float]] = defaultdict(list)
            versions = {}
            for _ in range(repeats):
                for index, (words, files) in enumerate(groups):
                    start = perf_counter_ns()
                    key = db.create()
                    app.state(key, strict_result=True)
                    app.submit(key, words, files, seen=0, strict_result=True)
                    state = app.state(key, strict_result=True)
                    while state["busy"]:
                        app.wait_for_turn(key, follow_up=True)
                        state = app.state(key, strict_result=True)
                    db.chats()
                    costs[index].append((perf_counter_ns() - start) / 1e6)
                    data = state["current"]
                    assert data and data["version"] == 1
                    versions[key] = data
                    # Fresh projects generate independent dataset IDs. Compare
                    # those on reopen and the analysis across both lifetimes.
                    reference = answers.setdefault(index, data)
                    assert data["dataset"] and data.keys() == reference.keys()
                    assert all(data[k] == reference[k] for k in data if k != "dataset")
        assert not db.path.with_suffix(".db-wal").exists()
        assert len({v["dataset"] for v in versions.values()}) == len(groups) * repeats
        assert len(db.chats()) == len(versions)
        for key, version in versions.items():
            assert db.read(key, strict_result=True)["current"] == version
        return [round(median(row), 2) for row in costs.values()]


def main() -> None:
    groups: list[tuple[str, list[File]]] = [
        ("用示例数据试试", []),
        ("计算 NDVI", [scene()]),
        (ZONAL_ASK, [*pair(), parcels(ENVELOPES)]),
    ]
    answers: dict[int, Json] = {}
    for enabled in [False, True]:
        sample(groups, answers, enabled, 1)
    for enabled in [False, True, True, False, True, False]:
        print(enabled, sample(groups, answers, enabled, 20))


if __name__ == "__main__":
    main()
