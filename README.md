# SmartApp

Windows 桌面试用版。新对话里输入“用示例数据试试”，看到地图后说“改成 800 米”“只算东边那片”“把标题改成水源保护区”或“退回去”。也可以一次拖入地块面、水源点或线各一份 GeoJSON。水源是面时请用文件名标明“水源”。

本机按最近距离筛选地块，包含恰好落在边界的地块，汇总整块投影平面面积。蓝色虚线为近似示意。东侧以所有地块范围的东西中线和地块质心划分。未声明坐标系的 GeoJSON 按 WGS 84 经纬度读取。支持 CGCS2000 经纬度和三度带、WGS 84 经纬度和 UTM，同一批次不混用不同大地基准。预览和导出的 CSV 用于核对，目前没有正式交付合同。

## 0.0.7 新增

拖入逗号分隔的 CSV 点表，说“检查数据”或“转成经纬度”。可用 `点号,经度,纬度,EPSG` 或 `id,E,N,EPSG` 作首行，点号按文字保留前导零。坐标列为 X、Y 时需要确认方向，缺少坐标系时按原始资料输入编号。投影点的示例为 `001,500000,3320113.397845,4547`。也可以把 SmartApp 导出的点表拖回来，使用表里的目标坐标系。

支持 UTF-8、带 BOM 的 UTF-8、GBK、GB18030。每个点占一行。整表须使用同一坐标系，点号不可重复。遇到错误会给出行号，修正后重新拖入。与地块图层一起拖入，可做周边查询和缓冲区分析。

命令行用 `--input 点表.csv`，可按需指定 `--source-epsg 4547`、`--xy-order NE`（X 北、Y 东）或 `--xy-order EN`（X 东、Y 北）和 `--encoding gbk`。

## 0.0.6 新增

添加一份标注 CGCS2000 三度带的二维点图层，说“反算经纬度”。点号、经度和纬度会列在对话里，右侧地图的刻度以度表示。可直接导出 CSV，保留原始计算精度。点表按经度、纬度排列。输入本来就是 CGCS2000 经纬度时，直接列出原始点坐标。

- “转成 2000 坐标”会先问需要经纬度还是三度带。
- “转成 2000 三度带，加带号”会核对所有点。全部严格落在同一个有效分带内时给出中央经线供选择。也可以回复“114 度”或“第 38 带”。
- 跨带或压在边界上时不推荐中央经线。坐标系不明、带号不符、疑似轴序颠倒或单位用错时停止计算，原件和已有版本会保留。

命令行新增 `crs.geographic` 和 `crs.suggest`，分别用于经纬度转换和只读分带建议。转换参数传 `{"title":"经纬度点表"}`，建议参数传 `{}`。两者都接收一份点图层，不进行大地基准转换。

## 0.0.5 新增

拖入一份已标注 CGCS2000 的二维点图层，说“这批坐标转成 2000 三度带 114 度”。支持 GeoJSON 和 SHP 文件组。右侧显示点位与点号，左侧坐标明细可以导出 CSV。输入点表须声明 CGCS2000 经纬度或已支持的三度带投影。无空间参考和其他大地基准的输入会停止并提示核对。

默认东坐标不加带号。接着说“加带号”或“去掉带号”可直接重算。示例中 114° 对应第 38 带，无带号为 EPSG:4547，加带号为 EPSG:4526。不同坐标系的版本不能直接叠加比较。往返差仅用于核对转换计算，实测精度需另行评定。只导出点号、坐标、坐标系与计算说明，原始属性仍保存在项目输入快照中。

## 0.0.4 新增

支持把同名的 SHP、DBF、PRJ 一起拖进对话，若有 SHX 和 CPG 请一起添加。可与 GeoJSON 混用，最多两个图层。只读二维点、线、面，坐标系须能对应当前支持的 EPSG 编号。建议先说“这份数据有什么问题”。

有 CPG 时按声明的 UTF-8 或 GBK 读取。缺少声明时会尝试两种编码。两种都能读取且文字不同时，点选正确的样例后继续计算。命令行可用 `--encoding gbk` 或 `--encoding utf-8` 指定 SHP 的编码。中文属性若已损坏，请先核对原始数据。

## 0.0.3 新增

- 一起拖入地块和水源后可先说“这份数据有什么问题”，再接着说“我要那个缓冲区分析”。没有距离会追问。说“改成 800 米”重算，说“撤销”或“重做”切换版本。
- 普通查询统计整块面积。缓冲区分析先对水源缓冲区求并集，再按地块切分。接触边界但没有覆盖面积的地块不计入覆盖数。明细列出指定方位内所有地块的覆盖和剩余面积。圆弧以每象限 64 段近似，表格保留计算精度。
- 项目保存在应用用户数据目录下的 `projects/SmartApp.smartapp/`。首次启动会复制旧的 `project.smartapp` 数据库并保留原件。关闭应用后复制整个项目目录可备份。输入快照、哈希、历史和重做记录在 `project.db`，不依赖原文件位置。旧版项目只能从已有快照开始记录哈希。

## 本地开发

Windows x64、Python 3.12、uv 和 Node 22.13+。在仓库根目录运行

```powershell
uv sync --frozen --python 3.12
npm ci
uv run --frozen python tools/dev.py run
```

`python tools/dev.py test-fast` 检查依赖、许可、类型和单元测试。`test` 增加 Electron 窗口验收。`package` 生成未签名的用户级安装程序并在独立目录中安装复测。构建产物、窗口截图、校验值、测试项目和清单都留在本地。使用 Make 时可执行相应的同名命令。

开发环境可通过命令行复现。下列示例使用 PowerShell 7 和 Python 3.12。

```powershell
.\smartapp.cmd list
.\smartapp.cmd describe gis.buffer
.\smartapp.cmd run data.check --sample --params '{}'
$env:PYTHONPATH = "$PWD\core"
.\.venv\Scripts\python.exe -m sa_tools.cli run gis.buffer --sample --params '{"radius":500,"unit":"m","side":"all","title":"范围"}' --dry-run
```

指定本机文件用 `--input 地块.geojson 水源.geojson` 替换 `--sample`。参数可传对象数组批量运行。预演只校验参数和输入数量，实际执行将 JSON 输出到标准输出，不自动写入项目。

默认使用本机规则。可在左下角“设置”内选择智谱标准 API，输入密钥并按回车，密钥仅存 Windows 凭据管理器。“数据外发”选择“只发查询方位”后才启用，调用可能产生费用。当前云端只核对查询方位，不发送文件、原话和数值。模型配置在 runtime/gateway.toml，接口见[智谱开发文档](https://docs.bigmodel.cn/cn/update/new-releases)。未通过真实云服务验收。

## 规格包 v2.0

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
