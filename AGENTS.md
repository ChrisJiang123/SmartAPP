# AGENTS.md — SmartApp

给在本仓库写代码的 Codex。规格在 `docs/spec/`，大任务在 `backlog/tasks.yaml`。

## 这是什么

**SmartApp：一个输入框。用户把数据拖进来，说要什么，拿到能直接交付的专业成果；要改，接着说。**

用来代替 ArcGIS、CASS、ENVI、MapGIS 这类软件。工作方式和 Codex、Claude 一样，但用户是没学过专业软件的人。

## 最重要的六条

1. **说一句就要看到新结果。** 用户说完修改，系统自己改参数、重算、检查、给新版本。任何要用户点“确认”“运行”才能继续的流程，都算没做完。
2. **界面极简。** 以 `docs/spec/05-ui.md` 和 `ui/prototype.html` 为准。控件只能来自 `ui/controls.yaml`，新增要用户批准。拿不准要不要加，就不加。
3. **不碰旧前端。** 旧 SmartGIS 的界面代码一行不搬，也不打开参考。只搬算法、读写器、检查规则、测试（`docs/spec/06-migration.md`）。
4. **能力做成命令，不做成按钮。** 用户不得不动手，说明对话有缺口：补说法、补命令，不补按钮。
5. **对话说人话，成果用行话。** 先说结论，不超过 3 句，不甩术语。
6. **一次一个大任务，连续做完。** 步骤之间不停、不汇报。做完的标准是任务卡里的验收对话全部跑通。

## 别搞混

- **你（Codex）** 是写代码的。**“对话引擎”** 是 SmartApp 里面的零件，用的是开源的 `openai/codex` 引擎，锁定版本。
- 引擎的配置只放在 `runtime/` 和 SmartApp 自己的数据目录。**绝不读写 `~/.codex`**，那是你自己的。
- 名字只有一个：SmartApp。包 id：`gis survey rs geology photo lidar insar hydro`。旧名字对照见 06 第 5 节。

## 每次开工

1. 读 `docs/handoff.md`、`docs/feedback.md`、`docs/questions.md`（没有就跳过）。
2. `python tools/check_spec.py --next`，再用 `--card Txx` 看任务卡。
3. 读步骤涉及的规格段落。按 `docs/spec/21-working-rules.md` 第 1 节推进。
4. 上下文快满时，提交、重写 `handoff.md`（≤ 40 行）、开新对话接着做。

第一次进仓库，先通读 `00-overview`、`01-architecture`、`03-conversation`、`05-ui`、`06-migration`。

## 硬约束（违反即返工）

- 大模型不下安全结论，不写限差，不在报告里手写数字。
- 限差、阈值必须有来源；没有就写 `TODO-EXPERT`，不判定。**不许凭记忆填写标准数值。**
- 所有能力都走命令注册表。对话、CLI、API、MCP 不许绕过。
- 正式成果只能来自已注册的工艺，并通过交付合同。
- 不静默：假定、丢弃、近似、降级都写进 `notices` 或 `losses`，并在对话里说出来。
- 坐标显式声明轴角色（E、N、H），不用裸的 x、y 传测量坐标。
- 不改用户原始数据；不移动实测点。
- 只有 `sa_runtime` 能接触对话引擎；只有 `sa_gateway` 能访问大模型。
- 对话引擎：关闭命令行、文件补丁、网页搜索、插件；工具多出一个就拒绝启动；配置无效就停止。
- GPL、AGPL、非商用组件不进安装包。新依赖先登记 `docs/licenses.md`。
- 不复制 CASS、MapGIS、ArcGIS 的符号和模板；不复制 Codex 桌面端、Claude、OpenGeodex 的代码、图标、截图、文案。
- 不修改 cityOS 仓库。旧 SmartGIS 仓库只读。
- 不为通过测试而修改黄金样例、参考答案、容差、门槛、题目。
- 真实客户数据、标准原文、密钥不进仓库。

## 完成的定义

- 大任务：验收对话全部通过，只用文字和选项，有截图或录屏；每步 `accept` 有证据。
- `covers` 的每个需求号都有测试，测试名含需求号（`-` 写成 `_`）。
- 快速测试和标准测试全绿；许可证扫描通过；`python tools/check_spec.py` 通过。
- 更新 `status` 和证据、`docs/progress.md`、`docs/handoff.md`。

## 遇到问题

- 要用户定的事：写 `docs/questions.md`（问题、选项、推荐、影响），先做后面不受影响的步骤，不停工。
- 同一个测试连续 3 次修不好：回退到绿色提交，记录尝试过程，先做别的步骤。
- 规格矛盾：不影响结果的写 ADR 自行处理；影响结果的写 `questions.md`。
- 不强推，不改写主干历史，不删除他人的分支。

## 代码约定

- Python 3.12+，类型完整，`ruff` + `mypy --strict`；前端 Vue 3 + TypeScript strict。
- 依赖方向见架构第 3 节，由 import-linter 检查。
- 领域名词用规格里的叫法：`pack`、`recipe`、`contract`、`jobspec`、`command`、`deliverable`。
- 用户可见文字集中放在语言文件里，按 05 第 4 节的话术写，不写死在代码中。
- 不允许 `if pack == ...` 分支；差异写进 `pack.yaml`。
- 注释说明“为什么”，不复述代码。

## 常用命令（T01.01 建立）

```
make test-fast      # 单元、契约、规则
make test           # 集成、往返、界面冒烟
make say TASK=T03   # 跑某个大任务的验收对话
make bench PACK=survey
make package        # 打 Windows 安装包
python tools/check_spec.py [--next | --card Txx | --render | --stats]
```
