"""Narrow tool surface. The model has no paths or write permissions."""

from typing import Literal

from mcp.server.mcpserver import MCPServer
from sa_tools.registry import describe

server = MCPServer("smartapp")


@server.tool()
def prepare_job(side: Literal["east", "west", "all"]) -> dict[str, str]:
    """准备周边地块查询。只选择方位，使用项目中已核对的距离和数据。"""
    command = describe("gis.near")
    return {"command": command["id"], "side": side}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
