"""Keep customer content in the project. Only an enumerated scope goes to the engine."""

import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from sa_agent.intent import Intent, parse
from sa_gateway.bridge import Bridge, standard_api
from sa_gateway.vault import Vault
from sa_spec.models import Issue, Json

from sa_runtime.engine import ASSETS, FROZEN, Engine, EngineError, configure, verify_tools


def executable() -> Path:
    if FROZEN:
        return ASSETS / "codex.exe"
    return (
        ASSETS.parent
        / "node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    )


def confirm_scope(
    folder: Path,
    side: str,
    authorize: Callable[[], str],
    provider: Callable[[Json, str], Json] = standard_api,
) -> None:
    def guard(tools: list[Json]) -> None:
        verify_tools(tools, {"prepare_job"})

    bridge = Bridge(ASSETS / "gateway.toml", folder / "outbound.jsonl", authorize, guard, side, provider)
    server = bridge.listen()
    try:
        with tempfile.TemporaryDirectory(
            dir=folder, prefix="runtime-", ignore_cleanup_errors=True
        ) as temp:
            root = Path(temp)
            configure(
                root, server.server_port, Path(sys.executable), ASSETS.parent / "core/sa_mcp/stdio.py"
            )
            engine = Engine(executable(), root, bridge.secret, lambda _: None)
            try:
                session = engine.start()
                engine.say(session, "prepare_job " + side)
                validated = False

                def complete(msg: Json) -> bool:
                    nonlocal validated
                    if bridge.rejected:
                        raise EngineError("rejected")
                    item = msg.get("params", {}).get("item", {})
                    if msg.get("method") == "item/completed" and item.get("type") == "mcpToolCall":
                        validated = (
                            item.get("tool") == "prepare_job"
                            and item.get("status") == "completed"
                            and item.get("arguments") == {"side": side}
                        )
                    return msg.get("method") == "turn/completed"

                done = engine.wait(complete, 60)
                if (
                    not validated
                    or not bridge.finished
                    or done["params"]["turn"]["status"] != "completed"
                ):
                    raise EngineError("incomplete")
            finally:
                engine.close()
    finally:
        server.shutdown()
        server.server_close()


class Planner:
    def __init__(self, vault: Vault) -> None:
        self.vault = vault

    def __call__(self, text: str, previous: Json | None, attachments: bool) -> Intent:
        intent = parse(text, previous, attachments)
        if intent.action != "query" or not self.vault.path.exists():
            return intent
        try:
            prefs = self.vault.get()
        except (ValueError, OSError) as exc:
            raise Issue("preferences") from exc
        if prefs["provider"] != "glm":
            return intent
        if not prefs["configured"] or prefs["policy"] != "D0":
            raise Issue("denied")
        try:
            confirm_scope(self.vault.path.parent, intent.query["side"], self.vault.authorize)
        except (OSError, ValueError, EngineError) as exc:
            raise Issue("gateway") from exc
        return intent
