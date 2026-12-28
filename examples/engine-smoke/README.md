# 对话引擎验证样例

证明一件事：开源 codex 引擎可以当 SmartApp 的对话引擎，不需要 OpenAI 账号，也不需要任何 key。

```
npm install @openai/codex@0.180.0
pip install "mcp>=2"
python smoke.py
```

2026-12-28 在 Linux x64 上 11/11 通过。**Windows 上还没跑过，这是 T01.03 的第一件事。**

| 文件 | 作用 |
|---|---|
| `smoke.py` | 启动引擎并逐项检查 |
| `config.template.toml` | 引擎配置模板，正式版放到 `runtime/` |
| `models.json` | 模型登记示例。上下文长度等以智谱官方文档为准 |
| `mock_model.py` | 假的大模型，正式版换成 `sa_gateway` |
| `geo_tool.py` | 假的地理工具，正式版换成 `sa_mcp` |

## 已经知道的坑

1. **配置写错时引擎不会停**，会退回默认配置继续跑，并尝试连接 `github.com`。收到带 “Invalid configuration” 的 `configWarning` 就必须停止它。
2. 接口消息里没有 `jsonrpc` 字段；一行一条 JSON。
3. 工具要等 `mcpServer/startupStatus/updated` 变成 `ready` 才能用，太早发话，模型看不到工具。
4. 引擎自带几个无害的工具关不掉（读资源、看图、问用户、时钟）。`view_image` 会把图片发给模型，要由网关按 D2 拦截。
5. 模型没有登记在 `models.json` 里，引擎会用默认能力并告警。
6. 回退用 `thread/revert`，参数是 `beforeTurnId`。
7. 随包文件：Windows 包里 `codex.exe` 约 412 MB（压缩后小得多），另有语音、代码执行、搜索等附带程序。Linux 上只留主程序，本样例仍然全部通过；Windows 上要重新验证，再决定哪些不随包。
8. 结束进程时要结束引擎本体，不要只结束 npm 的启动脚本。
