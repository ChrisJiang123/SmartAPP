# 后端测试对照清单

## 一次运行本页的对照工具

在本仓库的 Python 3.12 开发环境安装开发依赖和 [许可证说明](../licenses.md) 中的独立回读库 Rasterio、Pyogrio，执行 `python tools/replay_migration.py --archive "<只读仓库目录>"`。可在任意位置使用该脚本的绝对路径。旧仓库只供各项工具按固定版本读取，不需要切换其工作分支。无需输入用户项目、密钥或开启模型。

工具依次运行归档清单核实、固定用例复跑、参数与对话比对、专业数据回读、迁移入口和多种说法检查。各项使用独立 Python 进程。需要临时生成测试的脚本还会在独立目录内运行 pytest，清除外部用例筛选和优化选项。这样既能完整收集本组用例，也不会扫描公共临时目录里其他程序的文件。任一项失败时继续其他复核，总退出码为非零。标准错误输出保留详细日志。标准输出为 JSON，含版本、每项名称和退出码、汇总结果。退出码为空表示子进程未启动。只在本机保留日志。全部通过只表示列出的用例通过，未覆盖的情形和已知差异仍需另行核对。

## 逐项复核

[逐项依据](evidence.md) 与 [入口表](coverage.md) 逐行对应。汇总 JSON 的 `evidence` 数组分别列明复查方式、用到的检查组、本次是否全部通过、待决定事项和范围。复查组出错时，相关条目的 `checksPassed` 为假。清单有重复项、遗漏或缺少复查组时，汇总失败，不产生部分结论。

## 地块内部重叠的未决差异

`tests/replay_vector_geometry.py` 读取归档 B 中含 14 个几何错误和 7 组边界条件的原参数，核对三个源文件的摘要，再取旧版面积判别函数。失效几何按新文案核对具体位置和原因。原样例中的 NaN 不符合 JSON 语法，当前在文件解析时已拒绝，未获得原版给出的要素行号。

七组地块边界有六组一致。另一组的相交面积约为 5.24e-9 平方米。归档放行，当前拦截。旧判据未写入当前产品。详见 [待确认事项](../questions.md) 第 7 项。

汇总工具现在运行 28 组检查，输出 `contactReview` 指明待核实条目。默认检查能否复现已记录的结果。给汇总工具或本项脚本加 `--require-contact-parity` 时，要求地块判断完全一致。当前两者均应返回 1，不能据默认汇总的通过标志宣称所有新旧结果相同。

## 地理数据库目录

`python tests/replay_geopackage.py --archive <只读仓库目录>` 核实三个文件的摘要，使用归档 B 生成的地块和水源，按同一组参数计算缓冲区，取出覆盖面的 GeoPackage，再由 `data.gpkg_catalog` 核对目录。复跑原版 5 个目录检查函数，参数展开后为 16 项。包括 Pyogrio 写出的混合图层、同一坐标系不同内部编号、12 种登记错误、受损文件，以及图层和字段上限。对照范围限于目录，未复跑旧版服务接口。读取具体地块时，另核对归档 B 的图层选择测试与原分区算法摘要。用原生成器制作含引号的图层名与字段名、子集和另一投影三层数据。新增 22 项核对，其中选择参数 6 组、替换二进制几何 13 组，另核对逐行面积、大端序和第 1 行与第 3 行重叠。共 38 项。未迁移旧缓存与旧交付目录。

归档把 10 万个位置作为上限，按架构第 8 节，当前按内存核对。对原版超限用例以同一批坐标直接调用归档 B 的面积函数，逐行核对地块编号、整块面积、距离、覆盖与剩余面积。对同一矩形稀疏和加密两种输入分别核对。第 1 块覆盖面积分别为 157.19292251567708 和 157.19292251567376 平方米。不同顶点序列造成浮点尾差，逐份输入与对应的归档分区数值一致。此项没有改变输入、容差或原版上限，也不表示原版读表能接受超限输入。

## 测量点对表

`python tests/replay_survey_table.py --archive <只读仓库目录>` 固定归档 B 的点对读取器、表格读取器和编号校验器。使用 32 种列序、三种换行，核对正倒序两种输入的八列数值、原始列序、控制点与检查点分组及编号。另有 96 组错误记录，核对错误总数、前八个物理行号和列号。包含引号内换行与重复的源点和参考点。另用 32 种列序逐一核对角色拼写、空白、点号及坐标同时出错时首先报告的字段。本次指定 UTF-8、X 为东坐标、Y 为北坐标。未声明轴角色时先追问。旧窗口的一万条限制不带入，工作集检查另见 `test_survey_memory.py`。

## 附件传输核对

`python tests/replay_inputs.py --archive <只读仓库目录>` 核对原件读取算法与传输测试文件的摘要。按原解码器检查三份文件的 512 组长度、1 到 256 字节和两处分块边界附近六个长度、八种错误编码，以及解码长度不符的三种情形。逐个比对原件字节和分块解码结果。原测试中的单份和总计字节上限只在核对程序中使用。当前产品按可用内存核对批次，文件角色按注册命令匹配，不复用旧版确认流程。

## 五份归档样例

`python tests/replay_pinned_samples.py --archive <只读仓库目录>` 从与后端算法相同的固定提交读取两份评测题和三份点表、地块样例。五份输入摘要全部匹配后才开始转换。先核对点表错误行和修正后的缓冲区项目，再核对 12 组坐标的正反例和 150 条指令。运行结束后清理临时副本及生成的项目，只输出计数。若需要保留转换出的项目，仍可使用 `replay-samples` 指定新目录。

## 参数取值依据

`python tests/replay_parameter_records.py --archive <只读仓库目录>` 从归档 B 取出参数记录类型、来源判断和三项原版测试。另用七组请求比较半径取值、委托、重开后的修改、共用与独立的投影以及高程基准。已给出的参数逐一核实类型和值。旧模板没有明确距离时设为 300 米，当前先等用户给出距离或委托选择。当前保存原话与提供参数的轮次，不复用旧版置信度和确认流程。

## 五类方案的导出内容

`python tests/replay_template_exports.py --archive <只读仓库目录>` 从归档 B 读取原模板的输入角色、字段键和导出物文件名。按同一任务的参数用途对照当前命令说明，再用本机合成数据执行缓冲叠加、四参数、两期变化、按地块分区及单景植被指数。逐包检查 16 份原定文件和新版另增的分区对账表，检查文件名、非空内容和 ZIP 读回。具体数值与坐标的核对另见各项测试。未复用旧版默认值和输入数量上限。

## 导出文件逐项复查

`python tests/replay_export_review.py --archive <只读仓库目录>` 复查五份合成的任务结果。对 17 个实际文件逐个比对长度和摘要，在临时环境加入归档复查所需的方案、说明和清单，执行归档的压缩包检查。逐个改尾字节、截短、置空、漏放，再对每包多放一项。至少一项没被发现就失败。临时添加的三类元数据不进入用户结果。原检查函数只复核文件，不说明旧项目文件能直接打开。

## 连续撤销和重开

`python tests/replay_checkpoint_history.py --archive <只读仓库目录>` 从归档测试取半径和面积单位的交替修改、拒绝修改和独立前序版本场景。逐项对照原撤销表达式接受的 4800 种字面组合，包括全半角标点。用当前项目重开，核对撤销后的结果、重新执行记录和导出状态。另有 12 个拒绝样例，其中重复设置同一单位的结果见待决定事项 5。没有移植原项目存储方式和会话令牌。

## 地块编号选取

`python tests/replay_parcel_identifiers.py --archive <只读仓库目录>` 读取归档 B 的 GeoJSON 编号表达式和校验算法，按同一组字段给缓冲分析与两期分区统计各传一份合成输入。核实两处 id 的取值顺序、空值、布尔值、空白、前导零及缺项。有 4 项按预期存在差异，涉及只有编号列或 name 列的地块，详见待决定事项 6。未将其作为完全一致的结果计数。

## 区分检查与待决定事项

默认结果中的 `checksPassed` 表示已列的复查组和证据表能通过检查。`pendingReviews` 按事项编号汇总涉及的归档条目。证据表无法读取或核对时，该字段为 null，检查失败。要同时核对待决定事项是否已清空，可以追加 `--require-no-pending`。它会跑完所有检查，再按清单判断是否返回失败。可以和 `--require-contact-parity` 同用。两者都不代表真实数据试用验收。

## 对话版本与写入回退

上面的导出文件复查也读取归档 B 的 test_run_store.py。比对文件摘要后，只提取故障参数，按现有项目格式改写检查。在 32 个错配名称中采用 15 个，覆盖结果、文件、引用、输入、参数和摘要。其余 17 个列在 tests/replay_stored_versions.py 的 OUTSIDE，涉及旧方案、状态、表头和打包规则，未按当前作业库重演。错配时检查历史、审计和对应下载。对来源损坏的情形，另用一次单独附加的输入检查相邻批次仍能下载。另按原 4 项写入故障核实整笔回退与恢复写入。两版的复用机制不同，未断言相同作业共用编号。

## 投影范围与日界线

同一条 replay_projection_guide 命令另对照归档 B 的反算与范围检查。核实四份文件的摘要后只取反算、范围判断和原边界样本常量。以 EPSG 登记矩形生成 187 个投影各一组范围内和范围外的点，通过 data.check 读取。用两个方向核对两种墨卡托投影的边界和越界点，以及 EPSG:3832 日界线两侧。旧范围检查在该投影会将绝对值为 38,500,000 米的两个东坐标反算到有效范围，当前入口先按椭球长半轴与圆周率之积检查东坐标，拒绝这两点。见待决定事项第 8 项。此处比较单点范围判断，未运行旧版服务或规划器。

## 记录范围

[盘点清单](inventory.md) 中需要迁移的条目提供了 58 个测试文件线索。另从坐标、数据读写、测量、影像和交付检查中选取 20 个相关文件。归档 B 共计 78 个文件、533 个测试函数。按文件、类和测试名逐个核对。A 中 269 项在 B 中均能找到，其中 86 项语法树有变动，另有 264 项是 B 新增的测试。统计不展开参数组。

左列是归档 B 的文件名，右列指向本仓库 tests 目录下可运行的相关测试。此表用于定位测试。实际复算结果与未核实的差异见[迁移报告](report.md)。没有把同名文件、函数总数或相关测试通过当作原版全部断言已通过。

可用 `python tools/check_backend_tests.py` 检查本地对应关系。有本机只读归档时，加 `--archive <仓库目录>` 可从盘点记录中读取两个固定提交，核对清单内的测试函数和数量。再加 `--changes` 可逐项查看变动与新增。检查会比较测试函数体、装饰器、默认参数和同步或异步声明，忽略排版、注释及测试签名上的类型标注。外部辅助函数、夹具和类级配置的变动不在比较范围内。该检查不执行归档代码，语法树相同也不能证明结果一致。

单独运行 `python tools/replay_migrated.py --archive <仓库目录>`，可以复跑归档 B 中的 test_buffer_contract.py、test_survey_basis.py、test_ndvi_table.py、test_core_revision.py、test_core_formats.py、test_unit_parsing.py、test_core_projection.py、test_core_zones.py、test_crs_declarations.py、test_json_fields.py、test_band_labels.py 和 test_projection_contract.py。工具从固定提交读取这十二个文件，逐个核对 SHA-256，全部匹配后才在临时目录执行。仅改导入路径，使用本仓库的实现。保留原来的用例、断言、参考值和子用例。任一文件内容不符时，整组停止。test_core_formats.py 会自行启动隔离解释器。临时目录中按原测试的目录关系放入当前格式模块和所需的规格文件，原有两个格式模块入口现在指向同一个实现。其他文件仍按表中入口逐项核查。

运行 `python tools/replay_parameters.py --archive <仓库目录>` 可按固定摘要读取归档 B 中 test_distance.py、test_radius_declarations.py、test_area_units.py 和 test_pair_parameters.py 的部分参数组。只读取文字和预期数值，不导入归档代码。首次发起带附件的请求共 262 句。其中 44 句的操作和列入核对的数值相符，215 句拒绝，3 句追问。原测试要求不直接计算的句子单独统计拒绝和追问。三句追问包括两种距离并列以及两种范围下的第 33 波段，实际图层存在性须在附件预检时另查。该项没有重跑旧版的参数表单、回填、项目保存或交付断言。

另用 `python tools/replay_parameters.py --archive <仓库目录>` 从固定版本读取距离、半径声明、面积单位、两期参数、投影角色、附加条件、测量声明和分区计划八份测试中的语句。仅核对首轮参数、追问和拒绝，22 条冲突语句同时核对原文关键词与原因。与上面的原版测试复跑分开计数。

开发环境运行 `python tests/replay_questions.py --archive <仓库目录>` 复核投影、测量声明和重开后的补答。将项目根目录和 core 加入 PYTHONPATH。程序只读取三份固定归档中的字面量，输入文件在测试中合成。逐项核实 91 组对话，34 组在第一次提问后重开，11 组整句完成，46 组拒绝。不把它们计入原版整套复跑。

### 补充核对

`tests/replay_professional.py` 单独复跑归档 B 的 test_professional.py，未计入下表的 78 份文件。该文件含 9 个测试函数，展开参数后共 27 项。与前面的整套导入路径替换分开计数。

在包含项目开发依赖、Rasterio 和 Pyogrio 的独立环境中，将项目根目录和 core 加入 PYTHONPATH，运行 `python tests/replay_professional.py --archive <只读仓库目录>`。程序比对六个文件的固定摘要，提取生成合成输入所需的函数、常量和原测试。临时目录在复跑后释放。

原来的计划编译替换为归档示例中的参数。原点表按生成函数中明确的东、北次序读取。三个计算入口调用当前命令注册表，适配参数及输出字段，保留所有测试体、参数组和原容差。检查重复水源的去重面积、空覆盖层、坐标方向、GeoPackage 回读、两期变化和差值 TIFF、带概览的 COG、独立检查点误差与异常输入。未覆盖计划编译、原客户端或正式交付审查。普通开发环境只运行 test_professional_replay.py 检查适配层。

用项目开发环境将项目根目录和 core 加入 PYTHONPATH，执行 `python tests/replay_balance.py --archive <只读仓库目录>`。比对归档 B 的 test_buffer_balance.py 及两个合成数据生成文件的摘要。前四个测试函数展开七项，保留原测试体和容差。经对话生成缓冲区，在重开的项目中下载指定版本，再核对完整 CSV。适配层按原版的四位面积小数、三位百分数和前 100 行预览映射当前明细，汇总使用未舍入值。

第五个函数原本还检查旧计划、复用、清单和报告格式。这里只取原问法、样例与面积断言，单列为一项改写的重开和下载测试。共七项原测试加一项改写，未复跑旧存储协议。首次核对发现填充内环时顺序不同，0.0.235 已恢复输入顺序，保留以前 SmartApp 版本的距离顺序。

在有 Pyogrio 的独立开发环境运行 `python tests/replay_difference.py --archive <只读仓库目录>`。将项目根目录和 core 加入 PYTHONPATH。程序核实归档 B 的 test_uncovered.py 和合成数据生成文件的固定摘要。从中复跑三个原函数的 17 个用例，包括 11 种不支持的请求、5 种地块形状及一次从经纬度点表计算米制差集。计划入口转接当前解析器，执行入口转接 gis.buffer，明确原点表的 x 为经度、y 为纬度，使用原读取器断言回读当前 GeoPackage。

本次没有复跑另外三个依赖旧项目存储、交付清单或计划复用的函数。三种图层请求和只要求面积的说法，另在 tests/test_uncovered_requests.py 中按现有项目接口核对。

在安装了 Rasterio 的独立开发环境运行 `python tests/replay_index.py --archive <只读仓库目录>`。将项目根目录和 core 加入 PYTHONPATH。先核对归档 B 的 test_ndvi.py、test_ndvi_contract.py 两份文件的固定摘要，再将计算入口转接 rs.ndvi。保留原合成数据、读出器、参考值、容差及报错断言。完成前者八个函数的 17 项和后者三个函数的 5 项，并核对后者另一个函数的 8 组跨窗口像元、均值和越界数。该函数涉及旧 Store 的部分没有复跑，旧清单、缓存和报告不能据此判为等价。test_ndvi_roundtrip.py 沿用相同的四组位置和两种波段顺序，以当前接口独立核对八份项目重开、撤销重做、统计表和 GeoTIFF 的下载结果。

在安装了 Rasterio 的独立开发环境运行 `python tests/replay_change.py --archive <只读仓库目录>`，将项目根目录和 core 加入 PYTHONPATH。核对 test_change_contract.py 和合成影像生成函数所在的 raster.py 两份固定摘要。复跑前者五个原函数的 12 个用例，保留原输入、参数和断言。11 项经 rs.change 执行，直接读出当前结果、像元表和两份影像，或核对实际报错。另 1 项直接检查有效性分区函数对负数的拒绝。

在带 Rasterio 的独立开发环境运行 `python tests/replay_band_guide.py --archive <只读仓库目录>`，将项目根目录和 core 加入 PYTHONPATH。按摘要读取归档 B 的 test_band_guide.py，复跑 7 个完整函数的 29 项测试，另有 2 个函数中针对波段判读的 12 组断言。保留原合成影像、原始标签、波长及统计要求。识别入口接 rs.bands，指数计算接 rs.ndvi。禁止读取像元的断言改为监视当前的 samples。没有复跑旧 Store、计划存档及报告部分。

同一独立环境运行 `python tests/replay_raster_validity.py --archive <只读仓库目录>`。程序逐一核对归档 B 的 test_raster_validity.py 及两份合成样例生成文件。复跑该测试文件中 5 个函数，分别经过 rs.change、rs.zonal 执行，使用原读取器核对导出影像。未复跑依赖旧项目清单和交付检查的另外 2 个函数。

运行 `python tests/replay_plane.py --archive <只读仓库目录>` 核对 68 组平面控制网。只读取归档 B 中经摘要校验的数值、点组、序列化与检查函数。使用本地生成的米制坐标，核对两组原点、旋转和尺度、高程平移、凸包、逐点有符号残差、外推距离、最大值及均方根误差，并核对当前导出包。另将新包的两张 CSV 与原始点组一起交给归档 B 的 survey_review.verify，复核控制范围、检查点逐行内外关系、距离和残差。每组再改变最后一条距离一个浮点间隔，核实归档校验器会拒绝。旧抽样规则仅用于核对临时数据，当前结果仍保留所有点。进一步将当前导出的三份原始文件和归档解算记录交给原版 `delivery._survey`，按输入的六个字段名补入新版的列名映射。每组再只改残差表第二个点的编号，验证无法通过原检查。未运行旧版坐标检查、存储或写出函数。

运行 `python tests/replay_pair.py --archive <只读仓库目录>`，需开发环境独立安装 Rasterio。用归档 B 的 image 生成双波段影像，读取其网格及定标函数作为参照。46 组包含选错波段、单位、比例、偏移、原点、前后期描述和是否附地块。只核对固定投影的两个位置，不执行旧版投影规划、存储和确认流程。预检只记录描述是否存在和是否一致，不保存用户自定义的描述原文。

在安装了 Rasterio 的开发环境运行 `python tests/replay_zonal.py --archive <只读仓库目录>`。核对两份合成数据生成文件和 test_zonal.py 的摘要，复跑其中 10 个完整函数，按参数展开为 20 项。用原断言读回分类影像，把现有 zonal_balance.csv 按旧总表的逻辑名称交给断言。覆盖情况按当前逐地块状态计数。没有比较旧版的工艺版本号、报表文本或存储方式。

用 `python tests/replay_point_table.py --archive <只读仓库目录>` 对照归档 B 的 CSV 转码、点表选列和编号规则。分别核对三个源文件的摘要，只取后端读表逻辑。四种编码、三种换行和四列全排列共 288 组，逐一比较点数、范围、额外列数和三列文本的长度与摘要。转码摘要以 GBK 和 GB18030 原读取器为准，UTF-8 输入按去文件头标记的原文复核。另有 48 组错误表核对总数和前八行的原始行列。未比较错误文案或旧版交互。

同一脚本复核 100 组指定编码的点表和同名点表。84 组按换行、编码、表类型与 7 个点号交叉，其中 72 组核对已读文字、长度、摘要和不同 UTF-8 读法，6 组验证 GBK 不能表示的点号，6 组确认解码通过也不接收重复控制点。其余 16 组核对错误的文件头或损坏字节。上述共 436 组，不包含旧版按缓存标识复用结果的流程。

用 `python tests/replay_projection_guide.py --archive <只读仓库目录>` 复跑归档 B 的投影建议。保留 7 个完整测试函数和另 1 个函数中与计算有关的段落，展开共 34 项。点表通过 data.check 读入，地块通过 data.parcel_check 核对几何、范围、编号和源声明。原样例地块没有附加属性，因此不把属性填充情况当作投影条件。比较候选、分带范围、半径、登记异常及缓存恢复。首个函数的旧版计划审批编号断言未执行。

| 归档 B | 函数数 | 当前相关测试 | 核查范围 |
|---|---:|---|---|
| test_area_units.py | 7 | test_area_display.py、test_area_roles.py | 整块与覆盖面积的显示换算和未舍入量 |
| test_band_binding.py | 5 | test_reviewed_bands.py、test_band_recovery.py、test_band_evidence.py | 核对层号、产品编号与复核原话，复核标签冲突及互换，手动覆盖条件见迁移报告 |
| test_band_guide.py | 15 | test_bands.py、test_band_preview.py、test_product_band_words.py、test_band_guide_replay.py | 波段顺序、统计与手动选择，区分产品代码与文件层号 |
| test_band_labels.py | 4 | test_band_labels.py、test_band_sources.py | 元数据和光谱用途冲突 |
| test_bench_coordinates.py | 5 | test_replay_coordinates.py、test_replay_context.py | 坐标正反例及拒绝原因 |
| test_bench_nlu.py | 8 | test_replay_nlu.py、test_replay_fields.py、test_replay_assumptions.py | 参数、来源、静默假设与原始语句 |
| test_buffer_balance.py | 5 | test_buffer_balance.py、test_partition.py、test_balance_replay.py、test_buffer_input_order.py | 缓冲并集和逐地块切分、内环、顺序及完整明细 |
| test_buffer_contract.py | 6 | test_buffer_archive.py、test_coverage_export.py、test_buffer_parts.py | 交切、相切、带孔和多部件图层，边界与汇总回读，工艺合同待办 |
| test_buffer_delivery.py | 3 | test_buffer_archive.py、test_uncovered_review.py、test_layer_binding.py | 输出回读和版本错配 |
| test_change_contract.py | 5 | test_change_validity.py、test_pixel_table.py、test_change_direction.py、test_change_band_export.py、test_change_answer.py、test_change_replay.py | 有效像元分类、临界值、两个掩膜的窗口边缘、两期定标来源和导出标签 |
| test_change_delivery.py | 3 | test_change_source_check.py、test_change_readback.py、test_change_example.py | 计算、定标、分类、示例影像与归档回读 |
| test_coordinate_extent.py | 4 | test_layer_bounds.py、test_point_extents.py、test_registered_grid.py、test_web_vector_extent.py、test_vector_mercator.py、test_mercator_inputs.py、test_extent_recheck.py、test_vector_preflight_roles.py | 单层和多层检查时分别声明源坐标系与计算投影，核实东坐标边界、跨日界线、原图层和计算投影。对已保存的地块，打包前按当前规则复算。旧系统的缓存键及下载方式未沿用 |
| test_coordinate_review.py | 4 | test_crs_roles.py、test_survey_unverified.py | 双重用途声明及测量基准 |
| test_core_formats.py | 5 | test_formats.py、test_identifier_delivery.py、test_collection_roles.py | 数据结构、重复字段与编号往返 |
| test_core_projection.py | 5 | test_projection_preflight.py、test_plane_oracle.py、test_grid_origins.py | 投影、位置和东坐标边界检查 |
| test_core_revision.py | 6 | test_radius_guidance.py、test_area_display.py、test_revised_units.py、test_single_revision.py | 65 条距离与面积单位修改或拒绝，另测修改后直接导出 |
| test_core_zones.py | 4 | test_six_degree.py、test_projection.py | 三度带与六度带 |
| test_crs_declarations.py | 4 | test_vector_directions.py、test_vector_reference_names.py | 坐标系声明、方向和名称 |
| test_crs_prompt.py | 10 | test_crs_phrases.py、test_buffer_guide.py、test_projection_example.py | 常见说法、推荐条件及示例点标记 |
| test_crs_roles.py | 7 | test_crs_roles.py、test_vector_directions.py | 源和计算投影分开处理 |
| test_csv_contract.py | 10 | test_csv_points.py、test_site_columns.py、test_csv_previews.py、test_point_digests.py、test_site_reader_limits.py、test_point_replay.py | 列角色、编码和点号判读样例 |
| test_csv_reading.py | 9 | test_csv_readings.py、test_original_row_positions.py、test_csv_reading_notice.py、test_pair_reading.py、test_decoding_replay.py、test_csv_encoding_diagnosis.py | 引号、空行、源表位置与选择编码后仍可按另一种编码无损读取的提示 |
| test_csv_report.py | 5 | test_csv_readings.py、test_identifier_delivery.py、test_attachment_errors.py | 读入说明、错误总数和原始行列 |
| test_delivery.py | 6 | test_coverage_export.py、test_identifier_delivery.py、test_portable_windows.py | 交付预检和项目副本，旧交付包格式不兼容 |
| test_delivery_inputs.py | 3 | test_encoded_batch.py、test_layer_binding.py、test_input_snapshot.py、test_project_sources.py、test_input_steering.py | 附件角色、版本、输入记录及 ZIP 来源，接续修改与进度回调之间的输入隔离 |
| test_delivery_review.py | 14 | test_ndvi_source_check.py、test_change_source_check.py、test_zonal_source_check.py、test_survey_review.py | 同网格异景、错序、分区归属和拟合检查 |
| test_distance.py | 12 | test_radius_request.py、test_radius_alternatives.py、test_delegated_buffer.py | 距离与授权使用预设的说法 |
| test_formats.py | 13 | test_formats.py、test_parcel_ids.py、test_identifier_sources.py、test_archive_csv_header.py | 编号、动态表头、字段作用域、来源计数与默认位置 |
| test_geojson_fields.py | 6 | test_geojson_roles.py、test_formats.py | 嵌套及重复字段 |
| test_geopackage.py | 6 | test_geopackage.py、test_gpkg_parcels.py、test_gpkg_memory.py、test_gpkg_replay.py | 目录、选择与按内存预估 |
| test_grid_metadata.py | 2 | test_grid_metadata.py、test_pair_replay.py、test_strip_grid.py、test_grid_diagnostics.py、test_pair_band_records.py、test_tiff_reference.py、test_projection_keys.py | 网格登记、异常原因、块布局和每期定标来源 |
| test_grid_zones.py | 5 | test_projection_preflight.py、test_layer_bounds.py、test_zone_rasters.py | 分带与登记范围，影像预检及输出投影和像元 |
| test_identifier_delivery.py | 3 | test_identifier_delivery.py、test_coverage_export.py、test_coverage_reimport.py | 文本编号、表格转义、第 101 行错误拦截、覆盖面下载后按原号重导与完整表格比对 |
| test_input_contract.py | 5 | test_file_encoding.py、test_encoded_batch.py、test_input_lengths.py、test_input_file_replay.py | 逐块核实长度，复测 256 种原件长度、8 种非法编码及三件套 512 组大小。批次按可用内存复核，未沿用旧固定上限。旧版角色和样例选择机制不同，未计作逐项一致 |
| test_input_roles.py | 6 | test_archive_choices.py、test_geojson_roles.py、test_cross_sample.py | 文件角色、声明顺序及跨任务使用示例波段 |
| test_json_fields.py | 2 | test_formats.py、test_geojson_roles.py | 逐对象检查同名字段 |
| test_ndvi.py | 23 | test_ndvi.py、test_raster_review.py、test_raster_preview_grid.py、test_partial_band_requests.py、test_ndvi_replay.py、test_ndvi_refusal.py、test_ndvi_inspection.py | 单景指数、角色补答、掩膜、分母、中心抽样与原网格导出核对 |
| test_ndvi_contract.py | 4 | test_ndvi_archive.py、test_ndvi_source_check.py、test_ndvi_example.py、test_ndvi_replay.py、test_ndvi_roundtrip.py | 逐像元对账、示例的波段顺序及统计包 |
| test_ndvi_delivery.py | 3 | test_ndvi_source_check.py、test_raster_review.py | 写出前后独立核对 |
| test_ndvi_table.py | 2 | test_pixel_table.py、test_ndvi_archive.py、test_pixel_report.py | 有效性分区与百分比、六项中文对账 |
| test_pair_contract.py | 4 | test_pair_grid.py、test_pair_inspection.py、test_zonal_inspection.py | 核对两幅影像网格和校准，可同时核对地块坐标系、编号、重叠及原始输入摘要。重新计算时复核实际输入，不使用旧确认令牌 |
| test_pair_inspection.py | 14 | test_pair_inspection.py、test_grid_metadata.py | 先核对再计算 |
| test_pair_parameters.py | 5 | test_replay_fields.py、test_origins.py、test_change_direction.py、test_pair_values.py、test_pair_evidence.py、test_pair_questions.py、test_pair_prompt_checks.py | 绝对差阈值、变化方向和波段原话复核 |
| test_parameter_sources.py | 7 | test_origins.py、test_replay_fields.py、test_survey_origins.py | 保留原话和当前文件证据，不导入旧模板 |
| test_parcel_contract.py | 5 | test_parcel_geometry.py、test_parcel_parts.py、test_parcel_example.py、test_geometry_reasons.py | 几何部件、孔洞、原始环序、合成地块来源及顶点错误原因 |
| test_parcel_integrity.py | 2 | test_parcel_parts.py、test_parcel_ids.py、test_parcel_geometry.py | 覆盖与未覆盖几何完整性 |
| test_parcel_selection.py | 9 | test_gpkg_parcels.py、test_gpkg_geometry_diagnosis.py、test_selected_parcel_replay.py、test_gpkg_layer_retry.py | 按选择图层和字段定位异常 |
| test_plan_constraints.py | 6 | test_radius_guidance.py、test_area_roles.py、test_analysis_conditions.py | 统计条件、范围、波段用途及来源 |
| test_plan_revision.py | 7 | test_revision_export.py、test_revised_units.py、test_parallel_history.py | 交替修改与撤销，重复指定单位时保留记录，差异待确认 |
| test_plan_templates.py | 6 | test_cli_catalog.py、test_command_descriptions.py、test_template_exports.py | 命令参数说明和默认值，不导入旧方案 |
| test_projected_crs.py | 8 | test_layer_bounds.py、test_projection_preflight.py、test_plane_oracle.py、test_registered_grid.py | 带号、中央经线、东偏移量与登记单位 |
| test_projection_contract.py | 7 | test_buffer_guide.py、test_crs_advice.py、test_projection_report.py | 图层范围、投影建议及实际计算投影核对 |
| test_projection_guide.py | 19 | test_buffer_guide.py、test_six_advice.py、test_projection_registry.py、test_incomplete_registry.py、test_projection_guide_replay.py | 缓冲范围、候选编号与登记范围 |
| test_radius_declarations.py | 7 | test_radius_alternatives.py、test_radius_guidance.py | 多距离候选和不能使用的表述 |
| test_radius_request.py | 5 | test_radius_request.py、test_delegated_buffer.py、test_radius_tokens.py | 单位、半径委托和距离边界 |
| test_raster_validity.py | 7 | test_change_validity.py、test_pixel_table.py、test_change_metrics.py、test_validity_replay.py | 双期有效区、变化率分母和有效性表复核 |
| test_revision_checkpoints.py | 9 | test_parallel_history.py、test_visible_turns.py、test_version_branches.py、test_restore_checks.py、test_preview_verification.py、test_buffer_site_labels.py、test_undo_phrases.py、test_checkpoint_replay.py | 核对恢复目标、旧版预览、前后对比记录及相同半径下的不同缓冲对象 |
| test_run_store.py | 5 | test_layer_storage.py、test_project_audit.py、test_parallel_history.py、test_layer_record.py、test_lineage_files.py、test_rename_layer.py、test_version_identity.py、test_source_upgrade.py、test_saved_chat.py、test_bundle_readback.py、test_export_review.py | 回滚、复用、并发、改标题、原件登记升级、对话记录及图层复核 |
| test_site_columns.py | 8 | test_site_columns.py、test_site_row_details.py、test_site_example.py | 编号和坐标列选择及示例标注 |
| test_site_csv.py | 6 | test_csv_points.py、test_site_row_details.py | 原始点表读取 |
| test_source_records.py | 6 | test_origins.py、test_gis_origins.py、test_projection_origins.py、test_delegation_evidence.py、test_origin_timeline.py、test_radius_evidence.py、test_buffer_role_evidence.py、test_parameter_record_replay.py | 授权、同值修改、版本轮次、投影角色、半径原文与改名依据 |
| test_survey_basis.py | 5 | test_survey_requests.py、test_survey_unverified.py、test_basis_parts.py | 测量基准疑问、原话顺序与补充 |
| test_survey_contract.py | 4 | test_survey_closed_form.py、test_survey_bundle.py、test_survey_review.py、test_survey_parameters.py、test_survey_radial.py、test_plane_replay.py | 倒序列、全表两组高程、直角旋转解析解与逐点有符号残差，保留归档浮点间距检查 |
| test_survey_csv.py | 8 | test_survey_fields.py、test_pair_examples.py、test_original_row_positions.py、test_survey_reader_limits.py、test_survey_example_origin.py、test_survey_table_replay.py、test_pair_role_fields.py | 核对源表顺序、点对样例、读入范围及行列位置 |
| test_survey_declarations.py | 9 | test_survey_requests.py、test_survey_unverified.py、test_survey_attribution.py | 高程基准、转换方法和源点与参考点投影声明 |
| test_survey_delivery.py | 1 | test_survey_review.py、test_survey_bundle.py、test_survey_delivery_replay.py | 复核与导出 |
| test_survey_distribution.py | 7 | test_survey_distribution.py、test_hull.py、test_spatial_parameters.py、test_survey_small_distances.py、test_survey_check_replay.py | 点组分布、三维位置、参数符号和微小外推距离 |
| test_survey_epsg.py | 5 | test_survey_code_boundaries.py、test_survey_extents.py、test_survey_reentry.py、test_planar_code_evidence.py | 投影代码、单独重填、基准年份与点组 |
| test_survey_projection.py | 8 | test_survey_extent_fields.py、test_survey_extents.py、test_pair_columns.py、test_survey_closed_form.py | 轴顺序、参考范围和两组原表列映射，保存后重新核对 |
| test_survey_prompt.py | 5 | test_survey_requests.py、test_survey_origins.py | 请求解析与来源 |
| test_uncovered.py | 6 | test_uncovered.py、test_uncovered_review.py、test_uncovered_requests.py、test_difference_replay.py | 差集回读、面积、图层请求及空图层 |
| test_unit_parsing.py | 6 | test_area_roles.py、test_radius_request.py、test_area_display.py、test_balance_report.py | 非距离量、距离和面积单位、五项面积核对 |
| test_vector_declarations.py | 8 | test_vector_reference_names.py、test_vector_directions.py | 坐标系和角色补充 |
| test_vector_inspection.py | 18 | test_parcel_check.py、test_parcel_geometry.py、test_gpkg_geometry_diagnosis.py、test_geojson_geometry_fields.py、test_parcel_contact.py、test_overlap_read_failure.py、test_vector_geometry_replay.py | 地块编号、几何和范围预检 |
| test_zonal.py | 20 | test_zonal_oracle.py、test_zonal_limits.py、test_global_validity_request.py、test_zonal_observations.py、test_zonal_replay.py | 像元中心与边界所有权，全图有效性分区与地块变化统计分开处理 |
| test_zonal_contract.py | 4 | test_zonal_windows.py、test_zonal_coverage.py、test_zonal_six_classes.py、test_window_order.py | 窗口和地块覆盖率，复核原 6 列 2 行分区的六类像元和边界归属。另核对顺序读入与 24 种顺序下的窗口去重 |
| test_zonal_delivery.py | 3 | test_zonal_source_check.py、test_change_readback.py | 分区归属与表格复核 |
| test_zonal_plan.py | 10 | test_zonal_requests.py、test_zonal_gpkg.py、test_zonal_shp.py、test_zonal_projection.py、test_parcel_code_evidence.py | 分区语句、米制投影和地块投影原话，核对与阈值相同的编号 |
