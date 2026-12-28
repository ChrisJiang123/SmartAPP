# SmartApp 规格包 v2.0

2026-12-28。给 Codex 开发用，也给产品负责人验收用。取代之前所有版本。

**先看 `ui/prototype.html`（浏览器打开），再看 `KICKOFF.md`。**

## 目录

| 文件 | 内容 |
|---|---|
| `KICKOFF.md` | 发给 Codex 的提示词，按顺序用 |
| `AGENTS.md` | Codex 的规则，放仓库最外层 |
| `CHANGELOG.md` | 和 v1.1 比改了什么 |
| `ui/prototype.html` | 界面样板，五个状态都能点 |
| `ui/controls.yaml` | 界面控件白名单 |
| `docs/spec/00-overview.md` | 总纲：一个 app、8 个专业包、原则、指标、硬约束 |
| `docs/spec/01-architecture.md` | 技术架构，含对话引擎的选择和验证结果 |
| `docs/spec/02-core-prd.md` | 公共内核需求 |
| `docs/spec/03-conversation.md` | 对话、自主修正、修改、记忆、模型 |
| `docs/spec/04-deliverable-standard.md` | 专业交付标准 |
| `docs/spec/05-ui.md` | 界面和话术 |
| `docs/spec/06-migration.md` | 从旧 SmartGIS 搬什么、怎么搬 |
| `docs/spec/10` – `17` | 8 个专业包的需求 |
| `docs/spec/20-roadmap.md` | 开发路线，27 个大任务 |
| `docs/spec/21-working-rules.md` | Codex 怎么一个大任务接一个大任务地做 |
| `docs/spec/22` – `25` | 基准、许可证、标准、已定事项与风险 |
| `backlog/tasks.yaml` | 大任务清单，机器可读 |
| `backlog/TASKS.md` | 大任务清单，可读版（自动生成） |
| `examples/engine-smoke/` | 对话引擎验证样例，可直接运行 |
| `examples/`、`schemas/` | 工艺、合同、工单示例与格式定义 |
| `tools/check_spec.py` | 规格自检、看下一个大任务 |

`check_spec.py` 需要 `pyyaml` 和 `jsonschema`。
