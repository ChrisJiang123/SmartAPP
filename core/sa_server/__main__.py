import os
import socket
import sys
import threading
from pathlib import Path

import uvicorn

from sa_server.api import create_app


def main() -> None:
    if sys.argv[1:] == ["--mcp"]:
        from sa_mcp.commands import main as serve

        serve()
        return
    secret = sys.stdin.readline().strip()
    if len(secret) < 32:
        raise SystemExit(2)
    folder = Path(os.environ["SMARTAPP_DATA"])
    folder.mkdir(exist_ok=True, parents=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        project = Path(os.environ["SMARTAPP_PROJECT"]) if "SMARTAPP_PROJECT" in os.environ else None
        app = create_app(folder, origin, secret, Path(os.environ["SMARTAPP_UI"]), project=project)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                log_level="error",
                access_log=False,
                proxy_headers=False,
                ws="none",
                loop="asyncio",
                http="h11",
            )
        )

        def parent() -> None:
            sys.stdin.read()
            server.should_exit = True

        threading.Thread(target=parent, daemon=True).start()
        sock.listen()
        print(origin, flush=True)
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
