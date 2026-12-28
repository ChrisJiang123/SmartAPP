# 接力说明

2026-12-28　T01 待试用，继续 T02.01。先看 feedback.md 和 questions.md。
Windows 在仓库下运行 `.venv\Scripts\python.exe tools/dev.py test`，打包用 package。
项目源在 core/，前端在 ui/app/，预览和桌面分别在 ui/preview/ 和 ui/shell/。
0.0.11 用 Windows Codex 风格侧栏和输入框，保留地块查询、修改、历史、右侧地图。
安装复测结果和截图在 out/installed/，打包会更新该目录。只提交源码和文档。
HC-17 等用户真实试用。整窗控件超旧样板限制，见 ADR-003。T03 开工前需用户结论。
引擎用本机模拟模型通过契约测试，未独立抓包。HC-08 未用真实账户。HC-01 旧仓库只读。
T02.01 缓冲区切分和入口检查已到桌面，见 docs/migration/report.md。命令行、撤销重做、项目升级与血缘已有首批测试。
同名 SHP 文件组支持 UTF-8 / GBK 追问。已补追问后保留缓冲区计算的回归测试。
0.0.6 支持 CGCS2000 二维点正反算、加去带号、按有效范围建议中央经线、地图和 CSV。
已对账旧分带规则与 M0 中的 8 组点坐标，详见 docs/migration/report.md。0.0.7 加入 CSV 点表、原件哈希、连续追问与命令行回放。0.0.8 补足目标 EPSG 与中文带号，用实际点核对投影范围。0.0.9 可追溯指定版和当前版，切换地图预览不改当前版。
0.0.10 增加 TIFF 波段识别和逐层统计，T02.06 待复核。合成影像 15 组比对通过，详见 docs/migration/report.md。
0.0.11 增加单景 NDVI 与 GeoTIFF 导出。6 组跨库复测通过。下一步补项目权限边界或四参数解算。
更多输入格式、影像、四七参数解算、权限分级与清除还未完成。
0.0.5 首轮安装测试在等待输入框时窗口关闭，单独复测通过。避免同时跑多套桌面测试，重现时采集启动日志定位。
每次用 python tools/check_spec.py --next 和 --card T02 核对，改任务状态后 --render。
0.0.10 已同步远端，Windows CI 52312282785 通过。开工先检查 git status -sb。网络中断时保留本机提交，恢复后核实远端主干和 Windows CI，继续推送通过本机测试的版本。
只向 ChrisJiang123/SmartAPP 的 main 常规推送，排除密钥、试用数据和构建产物。
