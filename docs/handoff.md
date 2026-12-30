# 接力说明

2026-12-31　T01 待试用，T02 待复核，T43 完成历史标定复查。先看 feedback.md 和 questions.md。
Windows 在仓库下运行 `.venv\Scripts\python.exe tools/dev.py test`，打包用 package。
项目源在 core/，前端在 ui/app/，预览和桌面分别在 ui/preview/ 和 ui/shell/。
0.0.376 用 Windows Codex 风格侧栏和输入框，保留地块查询、修改、历史、右侧地图。
安装复测结果和截图在 out/installed/，打包会更新该目录。只提交源码和文档。
HC-17 等用户真实试用。整窗控件超旧样板限制，见 ADR-003。T03 开工前需用户结论。
引擎用本机模拟模型通过契约测试，未独立抓包。HC-08 未用真实账户。HC-01 旧仓库只读。
T02 五组验收及截图见 out/installed/index.html。复核范围见 docs/tasks/T02-report.md 和 docs/migration/report.md。
T02.08 独立试验记录在本机 out/T02-08/，HC-15 尚未定。依赖不合入主程序。
数据入口覆盖点、面、影像、目录和 ZIP。默认写入先询问，保留策略关闭。解算见 docs/migration/helmert.md。
坐标抵偿仅支持明确算法的椭球高及代表纬度，其他方法和正常高待核实。命令行和对话共享命令。
两台 Windows 运行机接续合成项目。replay-samples 重建样例，可拖入项目或用 --project。桌面安装测试保留 120 秒限制。
两个归档有 269 项同名用例，86 项有差别。复核依据、测试名、实际限制见 docs/migration/test-matrix.md 和 report.md。
47 个条目中 43 项实现均核对对话入口。三种说法按 23 组附件、5 组已有项目操作复查。
待决定事项第 5 项重复单位，第 6 项缺少显式编号，第 7 项极小重叠，第 8 项太平洋投影东坐标超界。
安装版保留每版 review 目录与 12 张验收图。打包可带 --cases <归档题目> --previous <早期记录>。
打开对话时核实统计，隐藏错配结果，可撤回。异常数值和字符阻止重开，见 ADR-005。
同一事务复查对话、版本、命令、附件、图层和重做顺序。单独下载时核对来源。失败时按回执恢复草稿。
开发环境 tools/replay_migration.py --archive <只读目录> 共 28 组。详见 docs/migration/evidence.md。
--require-contact-parity 要求地块边界判断完全一致。--require-no-pending 因四项待定会返回非零。
关窗测试跟踪本次桌面和服务退出，同一项目反复重开。早期偶发超时未确定原因，见 docs/tasks/T28-report.md。
T29 分区和多波段输入减少重复计算。小型缓冲区合成样例耗时有升有降，详见 docs/tasks/T29-report.md。
T30 核对无数据值、重复定位标签。旧版可能将真实零值当作空白，或误用第一份像元大小。
0.0.340 说“核对本次对话”按历史版本和时段复查影像标签。普通查看和下载保留旧结果，见 docs/tasks/T31-report.md。
T32 输入提示随新附件和待确认信息更新。T33 按有效波段复核大整数读入精度，见 docs/tasks/T32-report.md 和 T33-report.md。
T34 核对原始波段整数，T35 保留可用地图并缩短失败说明。见 docs/tasks/T34-report.md 和 T35-report.md。
T36 先看完整的新影像。查看旧版不切换编辑目标，见 docs/tasks/T36-report.md。
T37 相减舍入可能误计一格，T38 核对历史差值。T39 图例与图头留白，T40 同网格显示类别差异。
T41 查询和试跑跳过计算模块。T42 所选层数值与换图复查见 docs/tasks/T42-report.md。
0.0.374 T43 按旧版所选层核对原件标定。下一步检查改名、跨版本下载与重做。
0.0.375 T43.02 换层、改名和撤回后按版本复核。地块显隐后立即刷新地图命中判断。后续核对安装版显示与下载。
0.0.376 T43 七份跨版本合成对话和多波段下载复查见 docs/tasks/T43-report.md。关窗再现连接重置。仅桌面本机 HTTP 服务改用 Selector 循环。
按 README 的 replay-nlu 命令回放外部题目。--require-all 在还有未覆盖时应返回 1。
T03 等待 HC-17。未获结论前继续按 docs/spec/21-working-rules.md 第 4 节查找并改进可以独立处理的问题。
0.0.5 首轮安装测试在等待输入框时窗口关闭，单独复测通过。避免同时跑多套桌面测试，重现时采集启动日志定位。
每次用 python tools/check_spec.py --next 和 --card <任务编号> 核对，改任务状态后 --render。
0.0.375 已同步远端，Windows CI 52819395206 通过。开工先检查 git status -sb。网络中断时保留本机提交，恢复后核实远端主干和 Windows CI，继续推送通过本机测试的版本。
只向 ChrisJiang123/SmartAPP 的 main 常规推送，排除密钥、试用数据和构建产物。
