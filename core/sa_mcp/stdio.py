"""Entry point for the isolated stdio interpreter."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sa_mcp.commands import main

    main()
