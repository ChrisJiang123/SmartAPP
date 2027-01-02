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
                # On Windows a reset inside Proactor's final socket.shutdown
                # can skip detaching the connection and strand wait_closed().
                # Only this desktop HTTP server needs a socket-only loop.
                loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "asyncio",
                http="h11",
            )
        )

        def parent() -> None:
            # Closing a Windows pipe can lag behind the shell's quit event.
            # Also honor EOF if the parent disappears without sending a final line.
            for line in sys.stdin:
                if line.rstrip("\r\n") == "shutdown":
                    break
            server.should_exit = True

        threading.Thread(target=parent, daemon=True).start()
        # Only the desktop host owns a persistent SQLite connection. Close
        # it before the parent observes a normal exit and copies the project.
        with app.state.service.db.desktop_session():
            sock.listen()
            print(origin, flush=True)
            server.run(sockets=[sock])


if __name__ == "__main__":
    main()
