"""Entering a command does not prove that an operation completed successfully."""

import sys

import pytest
from sa_spec.models import Reply
from sa_tools.registry import describe, execute, sample_files

from tools.check_inventory_calls import Observation, Route


@pytest.mark.parametrize(
    "reply",
    [
        Reply(error="grid"),
        Reply(choice={"key": "encoding"}),
        Reply(),
        None,
        {},
        Reply(error="params", outcome="unchanged"),
    ],
)
def test_K18_03_rejections_and_prompts_are_not_command_success(reply):
    claim = Route("buffer.py", "core/sa_data/parcels.py", "gis.buffer", "tests/test_gis.py")
    seen = Observation([claim])
    seen.response("execute", claim.command, reply)
    seen.record(claim.test, {claim.module}, seen.commands)
    assert seen.missing() == [claim]


def test_K18_03_check_metadata_identity_and_unrelated_commands():
    claim = Route(
        "smartgis/plan_templates.py", "core/sa_tools/description.py", "gis.buffer", "tests/test_plan.py"
    )
    seen = Observation([claim])
    seen.response("describe", claim.command, {"id": "gis.near"})
    seen.response("execute", claim.command, Reply(outcome="changed"))
    seen.record(claim.test, {claim.module}, seen.commands)
    assert seen.missing() == [claim]
    seen.response("describe", claim.command, describe(claim.command))
    seen.record(claim.test, {claim.module}, seen.commands)
    assert not seen.missing()


def test_K18_03_monitor_actual_return_and_clear_callback():
    seen = Observation([])
    monitor = sys.monitoring
    slot = next(i for i in (3, 4) if monitor.get_tool(i) is None)
    monitor.use_tool_id(slot, "check a registry reply")
    try:
        monitor.register_callback(slot, monitor.events.PY_RETURN, seen.returned)
        monitor.set_local_events(slot, execute.__code__, monitor.events.PY_RETURN)
        monitor.set_local_events(slot, describe.__code__, monitor.events.PY_RETURN)
        seen.active = True
        assert execute("gis.near", {}, []).error
        assert not seen.commands
        assert not execute("data.summary", {}, sample_files()).error
        assert seen.commands == {"data.summary"}
        describe("gis.near")
        assert seen.described == {"gis.near"}
        seen.active = False
        describe("gis.buffer")
        assert seen.described == {"gis.near"}
    finally:
        monitor.set_local_events(slot, execute.__code__, 0)
        monitor.set_local_events(slot, describe.__code__, 0)
        monitor.register_callback(slot, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(slot)
