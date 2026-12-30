"""A rejected batch is never the input for a later change or a source review."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_raster import images
from test_lineage import run
from test_raster_replacement import PROMPT


def test_K11_04_K07_03_K18_03_check_before_retry_then_keep_only_successful_sources(tmp_path):
    path = tmp_path / "复核与重试.smartapp"
    app = Service(Project(path))
    chat = app.db.create()
    control = list(images(2**53, 6, "uint64"))
    bad = list(images(2**56, 6, "uint64"))
    first = run(app, chat, PROMPT, control)["current"]
    assert first["version"] == 1
    for source in (bad, list(reversed(bad))):
        refused = run(app, chat, PROMPT, source)
        assert refused["current"] == first and not refused["pending"]
        assert refused["entries"][-1]["retainedVersion"] == 1
        app = Service(Project(path))
        review = run(app, chat, "核对本次对话")
        assert review["current"] == first
        last = review["entries"][-1]
        assert "retainedVersion" not in last and not last.get("problems")
        assert last["audit"]["versions"] == last["audit"]["batches"] == 1
    changed = run(app, chat, PROMPT, list(reversed(control)))
    assert changed["current"]["version"] == 2
    assert changed["current"]["stats"]["decrease"] == 1
    assert "retainedVersion" not in changed["entries"][-1]
    assert run(app, chat, "撤销")["current"] == first
