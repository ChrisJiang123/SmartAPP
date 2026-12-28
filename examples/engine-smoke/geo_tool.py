"""一个假的地理工具，代表 SmartApp 的命令。真实实现在 sa_mcp。"""
import time

from mcp.server.mcpserver import MCPServer  # mcp >= 2

server = MCPServer("smartapp")


@server.tool()
def run_job(recipe: str, scale: int) -> dict:
    """执行一个已验证的工艺，返回成果和检查结果。"""
    time.sleep(3)  # 留出时间测插话和停止
    return {"outcome": "changed", "deliverable": "SUR-D01", "scale": scale, "contract": {"passed": 27, "failed": 0}}


if __name__ == "__main__":
    server.run()
