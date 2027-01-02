# 后端迁移对账

截至 2027-01-03，按 [清单](inventory.md) 分批核实。用本机合成输入，不上传原始数据或运行目录。

## 复核范围与限制

[按条目核实依据和限制](evidence.md)。复查组成功表示所列检查完成，原算法、原测试、原样例与当前入口的检查分别列明。

下表列出截至 0.0.328 已经执行的检查。完整记录按版本先后排列，早期的“待核”表示当时的进度。T02.01 已提交复核。四项差异见[待决定事项](../questions.md)第 5 至 8 项。

| 检查对象 | 已经核对的内容 | 如何复查 |
|---|---|---|
| [迁移清单](coverage.md) | 47 项各有代表测试。同一用例内观察到对应模块运行及注册命令成功返回，模板项检查命令说明。 | `python tools/check_inventory_calls.py` |
| 三种说法 | 23 组附件操作、5 组已有项目操作。每组用三句话分别执行。比较相同附件的参数、回答和命令返回内容，单独核对显式版本。 | `python -m pytest -q tests/test_command_equivalence.py` |
| [归档测试](test-matrix.md) | B 版的 78 份文件含 533 个测试函数。12 份可只改导入路径后复跑。其他文件按当前接口逐项核实。 | `tools/check_backend_tests.py` 和 `tools/replay_migrated.py` |
| 缓冲区 | 保留内环、相切和多部件。7 项原面积案例及 1 项改写，另有 17 项差集及语句复跑。新版本按地块原顺序，旧项目已存结果按距离。 | `tests/replay_balance.py` 和 `tests/replay_difference.py` |
| 独立读回 | 补充核对归档 test_professional.py，9 个函数展开 27 项，使用独立环境的 Rasterio 和 Pyogrio。 | `tests/replay_professional.py` |
| 植被指数 | 从归档 B 的两个文件复跑 22 项完整用例，另有 8 组跨窗口数值断言。使用 Rasterio 回读。另在当前项目核对重开、统计包和均值。未运行旧 Store。 | `tests/replay_index.py` 和 `tests/test_ndvi_roundtrip.py` |
| 波段判读 | 原始合成影像，29 项完整用例和 12 组波长及多标签判读。 | `tests/replay_band_guide.py` |
| 两期变化 | 复跑 12 项变化和 5 项有效性测试。分开核对掩膜、临界值、分类表与有效性分区。 | `tests/replay_change.py` 和 `tests/replay_raster_validity.py` |
| 四参数 | 归档数值算法与当前命令及下载包对照。68 组共 1068 个检查点，逐行核对误差和分布，保留原有统计口径。 | `tests/replay_plane.py` |
| 两期地块预检 | 同时核对两期网格和地块编号、几何及投影。预检不读影像像元，收到波段和阈值后重读文件并计算。 | `tests/test_zonal_inspection.py` 和 `tests/test_zonal_preflight_chat.py` |
| 地块统计 | 两期输入 46 组，复跑 10 个归档测试函数共 20 项，含逐行比对 2000 块地的明细。未观测区分四类原因。 | tests/replay_pair.py 和 tests/replay_zonal.py |
| 入口与说法 | 43 条实现逐项核实对话入口，跨 20 个命令，23 组共 69 轮。测试资产和命令说明另查。 | tests/test_inventory_dialogues.py |
| 点表摘要 | 分别核实原文件、UTF-8 文本和点号、东、北三列文本的摘要。查看来源时不列出无关字段值。 | tests/test_point_digests.py 和 tests/desktop.mjs |
| 点表解析 | 对照归档 B 读表器，核对 288 组有效点表和 48 组有误点表。 | tests/replay_point_table.py |
| 投影建议 | 分带、缓冲半径、登记和外接框共 34 项。登记不完整时不给出候选。 | tests/replay_projection_guide.py |
| 地块相交 | 核实索引和相交检查中断的提示、重叠顺序及行号。 | tests/test_overlap_read_failure.py |
| 重叠判定 | 核实 14 项无效几何和 7 组地块相交。其中一组判断不同，见 [待确认事项](../questions.md) 第 7 项。 | tests/replay_vector_geometry.py |
| 坐标表与同名点表 | 核对双重解码提示、转码和原文摘要，重开时重新计算。 | tests/test_csv_reading_notice.py、tests/test_pair_reading.py |
| CSV 编码 | 另加 100 项，共 436 项读表核对。不同编码读出的文字可能不同。 | tests/replay_point_table.py |
| 地理数据库 | 目录 16 项和选择后读取 22 项。对超过归档顶点上限的边界，按同一顶点序列核对归档计算函数。 | tests/replay_geopackage.py |
| 点对表格 | 32 种列序，分组和六个分量、错误位置与原角色检查共 320 组。 | tests/replay_survey_table.py |
| 附件读入 | 逐份核对解码后的大小和内容，共 785 组。 | tests/replay_inputs.py |
| 四参数导出 | 68 组下载包交给归档校验器，逐个核对文件，并修改一条编号检查能否拒绝。 | tests/replay_plane.py |
| 地块编号 | 缓冲和分区共 24 组，只有“编号”或 name 时两种任务各有两项不同。 | tests/replay_parcel_identifiers.py |
| 安装试用 | 核实安装包和 12 份截图，复跑归档题目并区分完成与拦截。 | tools/test_install.py、tests/installed_benchmark.py |
| 试用记录 | 同一题目集的两次结果、最慢一组和待定规则，独立预览 A4 一页。 | tests/test_trial_timing.py、tests/test_trial_brief.py |
| 项目读写 | 打开时核对版本，隔离损坏记录。在项目写入事务内复查结果、命令和对话。 | tests/test_live_version.py、tests/test_project_json.py、tests/test_project_commit.py |
| 事务回读 | 写入后复查附件、源摘要、图层及重做队列，发现异常则回退。 | tests/test_input_commit.py、tests/test_commit_layers.py、tests/test_redo_commit.py |
| 独立下载 | 核对指定版本的输入、命令、格式和内容。按当前项目结构复现部分历史作业故障。 | tests/test_layer_delivery.py、tests/test_download_sources.py、tests/replay_stored_versions.py |
| 保存失败 | 区分记录不符、无法写入及并发更新。回执与输入对应。 | tests/test_unsaved_chat.py、tests/test_unsaved_correction.py、tests/desktop.mjs |
| 投影适用范围 | 187 种投影各核实范围内外两点，另对照日界线与墨卡托边界。 | tests/replay_registered.py、tests/test_pacific_extent.py |
| 导出复核 | 五类任务、17 份实际文件，核实 73 项损坏情形。 | tests/replay_export_review.py |
| 撤销修改 | 4800 种字面组合、独立前序版本和 12 项拒绝样例。重复设置面积单位存在已知差异。 | tests/replay_checkpoint_history.py |
| 解析与补答 | 8 份归档中 456 组输入，另将 3 份归档中的 91 组对话用于检查直接计算、错误拦截及重开后补答。 | `tools/replay_parameters.py` 和 `tests/replay_questions.py` |

使用 `python tools/replay_migration.py --archive <只读仓库目录>` 一次运行 28 项开发核对。结果中的 pendingReviews 单列尚需决定的规则。追加 --require-no-pending 时，清单上仍有待决定事项也会返回失败。地块内部重叠仍有一组判断差异，追加 --require-contact-parity 可按新旧结果完全一致的要求复核。详情见[后端测试对照清单](test-matrix.md)。需要归档的脚本均用 Python 执行并加 `--archive <只读仓库目录>`。复查时使用开发环境，设置 `PYTHONPATH` 包含仓库根目录和 core 目录。归档版本见[盘点清单](inventory.md)。

47 条是代码迁移记录，多条记录可以共用同一命令。三种说法对照的是当前软件内的结果。迁移对账还需逐项复核历史数据和数值差异。重复指定面积单位的版本行为和缺少显式编号时的策略见[待确认事项](../questions.md)。正式交付合同仍待实施。

## 历次复核记录

| 能力 | 当时的结果 | 证据与范围 |
|---|---|---|
| 中文米制距离、闭合环、面积换算 | 部分迁入 | test_gis.py 验证多种单位、相切与未闭合的边界。尚未逐条复跑历史用例。 |
| 缓冲区逐块切分 | 一组对账通过 | 归档 B 的 buffer_geometry.partition，关闭剩余面导出。对 sample_files() 生成的 164 个地块，逐一跑 50、500、800、1000 米。逐块总面积、覆盖、剩余和汇总的四项面积与原实现相等，缓冲并集拓扑相等。见本机 .run/buffer.json、test_partition.py。 |
| 入口预检 | 首批可用 | test_inspect.py 对 GeoJSON 做只读检查。字段、空值、坐标、越界、重复编号、地块面重叠均有覆盖。无法解析几何时先报告阻断原因。 |
| SHP 点线面 | 首批可用 | test_shp.py 覆盖中文路径、中文属性、GBK 和 UTF-8、CPG 与缺件。桌面测试复现 GBK 的“水源”恰能按 UTF-8 解成“ˮԴ”，选择正确样例后接续查询。编码冲突测试使用按 UTF-8 无法解码的 GBK“地块”。可信 CPG 和两种编码之外的情形仍需核对。 |
| CGCS2000 三度带 | 点图层首批可用 | test_projection.py 和 tests/desktop.mjs 覆盖 EPSG 4513 至 4554 各适用范围的中心点、114° 中央经线、相同基准带号切换、12 组异常坐标输入、缺少基准、重复点号、命令行、对话及 CSV。保留原坐标，用 PROJ 计算并反算，按 EPSG 适用范围检查。 |
| 经纬度反算与分带建议 | 0.0.6 首批通过 | test_geographic.py 验证经纬度反算、带界、跨带、缺少坐标系、追问与重启。归档 B 的 test_core_zones.py 仅替换导入路径后，4 项测试与 25 个子用例均通过。 |
| 历史坐标检查 | 部分对账 | 归档 B 的 bench/coordinates/m0-12.jsonl 中 8 组适用于 CGCS2000 点转换。把每组的有效值与错误值作为单点传入，逐组核对是否拦截及原有提示关键词，均符合。0.0.7 已将其中 3 组 CSV 样例按原数值写成带表头点表，重新经过读取器逐条核对。缺带号、米值当成度、经纬倒置均拦截且提示符合要求，对应的正确输入均通过。证据为本机 out/csv-legacy.json。测量表路径尚未核对。3 组 Web 墨卡托和 1 组测量参考点尚未执行。证据为本机 out/coordinate-legacy.json。 |
| CSV 点表 | 0.0.7 首批 | 归档 B 的 csv_reading 和 site_columns 给出单行 1024 字符、最多 64 列、列名 80 字符的边界。test_csv_points.py 覆盖原件哈希、编码、重复点号、错误行号、轴向、源坐标系、重启接续、缓冲区和命令行。桌面回归使用上一步导出的经纬度 CSV。暂限每行一条记录，尚未对账所有原始表格。 |
| 直接指定投影与带界 | 0.0.8 首批 | 42 个三度带投影分别取登记范围相对两角向内 0.001° 的两点，旧包围盒规则全部误报。改用实际点逐个核对后正反算与入口预检全部通过，每组再混入一个带外点，均拦截。该距离是构造样例的位置，不是业务容差。test_crs_phrases.py 覆盖 62 句有效说法、17 句拒绝用例、2 组连续对话和全部 42 个登记经线及假东移。可执行说法集只用于当前点投影，不能替代归档 150 句多业务测试。 |
| 成果来源 | 0.0.9 首批 | project.lineage 以同一次只读事务遍历版本祖先，每个输入集重算一次哈希。test_lineage.py 覆盖撤销重做、分支、追问接续、源数据不一致、历史版本和只读命令行。desktop.mjs 切换三版预览后继续修改。只核对项目内的副本和原件摘要，不验证外部文件的后续变化。 |
| TIFF 波段识别 | T02.06 待复核 | 从归档 B 迁入 band_labels 和 test_band_labels，4 项测试和 26 个子用例通过。test_bands.py 验证显式查询编号、层号、波段用途、中心波长与手填冲突等。读取使用 tifffile。已知层号时不读像元，缺少标签时逐块统计。未覆盖大影像全链路、定标或指数计算。 |
| 单景 NDVI | 0.0.11 首批 | test_ndvi.py 和 desktop.mjs 覆盖定标、单独空值、共同无效、掩膜、相消、越界指数不截断、非整块边界、追问、重开、版本历史和文件导出。输出以 SHA-256 索引存入项目，读取时再核对内容。 |
| 平面四参数 | 0.0.12 首批 | 参考归档 survey_points 和 survey，八列点对按明确的东、北、高角色读取。test_survey.py 核对求解结果、独立检查、重复点、越界、外推距离、输入原件、命令行和跨重启追问。当前仅支持共同投影与同一高程基准的平面相似变换及常数高程平移。 |
| Web 墨卡托 | 0.0.13 首批 | test_web_crs.py 验证双向转换、适用区域、超界绕回、点表与地块计算。归档坐标样例有效输入 12/12 通过，无效输入 12/12 拦截，含提示内容 11/12 达标，地块错误带号提示待细化。 |
| 图层带号检查 | 0.0.14 对账 | 复测归档 M0 坐标 12 组，逐项检查有效数据产出、无效数据拦截、指定中文提示，12/12 通过。地块带号错误补充源文件与投影编号，test_layer_bounds.py 覆盖加带号与免带号两类。 |
| 单景影像检查 | 0.0.15 首批 | data.check 复用影像读取、掩膜、分块统计及 NDVI 网格检查。test_raster_check.py 涵盖单波段检查、交错和分离存储、无投影、带号不符、全空层、命令行与连续对话。适用网格仍限北向上无旋转的受支持米制投影。 |
| 指令回放 | 0.0.16 首批 | 对照归档 M0 150 句，NDVI 21 句的角色、层号、缺项和补充句匹配。30 条负例均拒绝执行。未涵盖的 99 句不计入通过数。test_vegetation.py 另测重启、错误层号重试和不支持的复合要求。 |
| 两期影像变化 | 0.0.17 首批 | 迁入同网格双时相差值与绝对差分类。按归档公式合成 512 × 384 两期影像，用 Rasterio 1.5.2 读回验证网格、空值、逐像元分类和差值。阈值 5、20、22、35、40、41 的变化像元数依次为 42048、42048、42048、37035、20295、0。13 句归档参数匹配。按地块统计、旧版统计表列名和格式对账待办。 |
| 带投影声明的缓冲分析 | 0.0.18 首批 | 区分输入与计算编号。核对文件声明、米制投影、带号、面积单位和修改后的来源。test_declared_buffer.py 和桌面回归覆盖跨重启补答、指定投影和连续修改。归档中 27 条非复合矢量指令的半径、坐标系与指定单位匹配，15 条复合指令待核。 |
| 未覆盖地块 | 0.0.19 首批 | 复用原有缓冲并集与面积平衡检查，SQLite 内存生成 GeoPackage 的 uncovered 多面图层，读回逐条核对。用独立 Pyogrio 0.13.0 核对 EPSG:4547 和 EPSG:32650 的普通面、带洞面、多片面和空层共 8 例。字段为 parcel_id、area_m2，修改时间按固定纪元归一化。补测 15 句复合缓冲指令。 |
| 分区变化统计 | 0.0.20 首批 | 按地块编号排序，像元中心落在公共边界时只归属首个地块，记录共享中心数量。覆盖无交集、无中心、仅共边、无有效像元和有效观测。test_zonal.py 核对重叠、分块、追问、修改和导出。暂限 GeoJSON 面图层。 |
| 测量与 150 句回放 | 0.0.20 首批 | 已支持直接询问平面和高程误差，拒绝冲突基准。归档 150 句参数解析与合成对话均已核对，详见[方法与局限](replay.md)。 |
| 变化图与地块联动 | 0.0.21 首批 | test_zonal.py 检查带孔多面、范围外地块和边界接触。desktop.mjs 检查地块与表格行双向高亮和图层开关，截图 change-zonal、change-plain。 |
| SHP 地块变化统计 | 0.0.22 首批 | test_zonal_shp.py 检查中文文件名、编码歧义、重启接续、PRJ 冲突、缺件、混组、逐件哈希和 CLI。桌面截图 change-shp。 |
| 两期影像参数来源 | 0.0.23 首批 | test_origins.py 验证全角数字、重启、追问、撤销后分支、旧追问接续、错引拦截及重读时二次校验。桌面截图 change-origins。 |
| NDVI 逐层依据 | 0.0.24 首批 | test_band_sources.py 覆盖一层手填、显式编号、重启续答、先识别再计算、换影像和标题修改。桌面截图 ndvi-origins。 |
| 拖入 Windows 文件夹 | 0.0.25 首批 | desktop.mjs 用 Chromium 拖入包含中文子目录的本地文件夹，核对与逐文件添加的结果一致。遇到未支持成员、同名 SHP 组件跨目录、双时相或超出附件数量时整批拒收。截图 folder。 |
| ZIP 只读导入 | 0.0.26 首批 | test_archive.py 检查 ZIP 追溯、成员哈希、CLI、缺件、重名、编码问答、路径与容量限制。桌面截图 zip-sources。内存上限沿用 TIFF 分块预算，10 份文件沿用单轮附件上限。 |
| 桌面文件写入权限 | 0.0.27 首批 | test_write_access.py 与 write-access.cjs 核对旧配置、权限、异常配置、目录重定向、拒绝写入和日志。desktop.mjs 用隔离的项目和下载目录实际保存 CSV，并核对行数、终态和路径。 |
| 当前项目本机记录清除 | 0.0.28 首批 | test_records.py 核对数据库、WAL、事务回滚、重放确认和未授权路径。首轮因桌面禁止页面跳转，数据库已清空时原视图还在。已改为主动丢弃窗口内的预览和历史，再启动一次确认无旧记录。 |
| 本机记录保留期 | 0.0.29 首批 | test_retention.py 覆盖过期和未过期对话、共享结果、换项目、无效配置与关闭。桌面截图 retention，已在隔离目录核对重启后保留设置和关闭流程。 |
| 三维四参数和布尔沙七参数 | 0.0.30 首批 | 三种约定的参数与独立检核见 [解算对账](helmert.md)。此版范围检查只用源投影平面。 |
| 平面与三维外推分列 | 0.0.31 首批 | 精确方向测试、三角面穷举、末位差、退化、检核点平面内且三维外。见 tests/test_hull.py 与 [解算对账](helmert.md)。 |
| 平面与三维解算的参数来源 | 0.0.32 首批 | tests/test_survey_origins.py 验证拒绝的约定不参与追溯、同投影不同角色、旧追问和改写记录的拦截。桌面版截图为 helmert-origins。 |
| 点表投影及追问来源 | 0.0.33 首批 | tests/test_projection_origins.py 验证 62 句、接续追问和原始坐标系一致性，桌面回归见 projection-origins。 |
| 发送前只读附件摘要 | 0.0.34 首批 | tests/test_attachment_summary.py 对账 30 组干净样例和 15 组异常或歧义。样例为 10 组 GeoJSON、7 组点 CSV、4 组含 SHP 输入、4 组 TIFF、2 组同名点表、3 组 ZIP。未验证全部外部数据。桌面截图为 attachments。 |
| 缓冲覆盖面积的显示单位 | 0.0.35 首批 | 从归档 B 的 area_units 和 revision 迁入单位提取与单项修改。原 test_area_units.py 的 12 条单位与半径解析和 25 条拒绝用例已逐句核对。tests/test_area_display.py 覆盖分支、半径和单位保持，桌面核对 CSV 表头与明细。 |
| 同名点表预检和范围 | 0.0.36 首批 | tests/test_survey_check.py 核对两组坐标范围、同名点分布、源点投影声明、ZIP 内存导入和项目重启。桌面核对检查阶段无拟合版本。 |
| 按输入范围与半径核对缓冲投影 | 0.0.37 首批 | 参考旧后端 projection_guide 的适用范围检查，重写 CGCS2000 三度带和 WGS 84 UTM 唯一候选筛选。tests/test_buffer_guide.py 与桌面 buffer-projection 覆盖多图层、边界、指定优先与选后计算。 |
| 周边地块与缓冲区参数来源 | 0.0.38 首批 | tests/test_gis_origins.py 核对来源、同编号不同角色、旧版和篡改。桌面 buffer-origins 与安装后 150 句回放通过。 |
| WGS 84 点表 UTM 正反算和分带核对 | 0.0.39 首批 | tests/test_utm.py 逐带核对 120 个 EPSG 编号，保留 0.1 毫米验收限，检查错带、跨半球、坐标轴、缺失声明、来源及 CLI。桌面 utm-south 核对负纬度和文本编号。 |
| GeoJSON 重复字段、要素属性与 CSV 文本编号 | 0.0.40 首批 | 适配归档 B 的 core/sg_data/formats.py 与 unique_object。替换导入及兼容入口后 4 项逻辑测试通过，另用隔离解释器验证无 GIS 运行时导入。tests/test_formats.py、桌面 duplicate-fields 复查。 |
| EPSG 角色、竞争编号与转换可用性 | 0.0.41 首批 | 归档 B 的 crs_roles.py 适配至 sa_crs/roles.py。替换导入后 4 项声明位置与歧义测试通过。tests/test_crs_roles.py 和桌面 crs-roles 另覆盖全角原话、倒序补答及转换缺失。 |
| 缓冲半径备选、单位补答和范围核对 | 0.0.42 首批 | 归档 B 的 radius_request 与 buffer-union-intersection/2 模板。复核 18 组其他尺寸、29 组未明确、24 组冲突及 6 组越界，均未生成方案。5 组缺单位均追问。tests/test_radius_request.py 及桌面验证。 |
| GeoPackage 只读目录预检 | 0.0.43 首批 | 归档 B 的 geopackage.py 目录读取与预算。tests/test_geopackage.py 检查内部键、WAL、残页、错列、定义漂移、中文路径和混合图层。桌面 gpkg-catalog 查字段，未读取要素。 |
| GeoPackage 地块图层及编号选择 | 0.0.44 首批 | `test_gpkg_parcels.py` 对照面积与编号，检查无效几何、字段、图层、坐标系、原件及 CLI。桌面选层、选编号、查来源和导出均使用合成数据。 |
| 按 GeoPackage 地块统计两期变化 | 0.0.45 首批 | `test_zonal_gpkg.py` 对照相同分区的变化计数、边界归属与来源，补测 CLI 和重开修改。桌面逐行核对变化面积及编号。 |
| GeoPackage 编号错误后重选 | 0.0.46 首批 | `test_gpkg_parcels.py` 覆盖多次重选、错误行号、跨重启恢复和原话保留。桌面 gpkg-retry 核对只在成功后创建第 1 版。 |
| 本次分析的 CSV 点表列选择 | 0.0.47 首批 | `test_site_columns.py` 对照等价点图层及 CLI 输出，覆盖选列、轴和单位冲突、重开、投影及多层 GeoPackage。桌面 site-columns、site-sources 核对选项与文件来源。 |
| ZIP 内点表与地块选项的命令行复现 | 0.0.48 首批 | `test_archive_choices.py` 检查 CLI 与对话结果一致、原件哈希、无展开文件、缺少目标以及存在多份目标时的拦截。 |
| 原始编号、空值和顺序编号 | 0.0.49 首批 | `test_parcel_ids.py` 对照归档 B 的 parcel_ids，保留对中文编号的兼容。重号诊断不回显编号，桌面 parcel-id-conflict 核对纠正前不创建版本。 |
| 地块环线、拓扑与重叠定位 | 0.0.50 首批 | `test_parcel_geometry.py` 对照归档 B 的 parcel_geometry 和 test_parcel_contract，检查四种内外环方向、1600 平方单位总面积、孔内邻块、共享点边、大端无包络、空部件和异常提示。 |
| 地块逐要素预检 | 0.0.51 首批 | tests/test_parcel_check.py、桌面 gpkg-parcel-check，单一地块图层只读核对，不改原件和当前成果 |
| 投影选择与歧义处理 | 0.0.52 首批 | tests/test_crs_advice.py、桌面 projection-choice，含 CGCS2000、南北半球 UTM、原始坐标追问和重开复算 |
| 自定义三度带与加常数 | 0.0.53 首批 | tests/test_custom_projection.py 和桌面 custom-projection。1649 点相对显式 PROJ 管道最大平面差为 0 毫米，最大往返差约 0.00000224 毫米。数值复核不代表实测精度 |
| 全图有效性统计与面积复核 | 0.0.54 首批 | tests/test_pixel_table.py、ndvi-validity 和 change-validity。核对局部缺失、零分母、边缘分块、整数计数、全图占比和 CSV 一致性 |
| GeoTIFF 写出回读 | 0.0.55 首批 | tests/test_raster_review.py。另用 Rasterio 1.5.2 对 6 份单景图和阈值 5、20 的两期结果逐像元核对，分类及差值一致。回读针对编码后的 TIFF，尚未覆盖全部交付合同 |
| 项目复制后核对各版数据 | 0.0.56 首批 | tests/test_project_audit.py、chat-audit。验证复制项目、分支损坏、文件缺失、撤销与重做、保留追问及用户取消，早期缺少来源时单列 |
| 归档点表与地块样例转换 | 0.0.57 首批 | tests/test_replay_points.py，桌面 csv-buffer-source。A、B 样例相同。本地归档 B buffer_geometry 与重开项目的 20 行总面积、覆盖、未覆盖逐项相同，合并几何拓扑相等，四项汇总最大差 0。覆盖 15 块，356572.23 平方米。 |
| 点表实际读取记录 | 0.0.58 首批 | tests/test_csv_readings.py、tests/test_archive_choices.py，桌面 site-sources、csv-buffer-source。验证 UTF-8 BOM、GB18030、自选列、北东顺序、坐标追问、重开改名、摘要篡改拦截。 |
| GeoPackage 面范围与登记信息核对 | 0.0.59 首批 | tests/test_gpkg_extents.py、桌面 gpkg-extent。归档 B 读取函数与新版比较 2800 组二维面和多面，含两种头与 WKB 字节序，解码几何一致。1600 组范围过小、倒序或无穷值均提示，其他 1200 组无误报。 |
| 平面控制范围与逐检查点复核 | 0.0.60 首批 | tests/test_survey_review.py、桌面 survey-residuals 和 helmert-residuals。以归档 B survey_review.verify 核对 35 组，5632 个控制点、8205 个检查点均一致，含一组一万行乱序点表。旧版预览抽样仅用于对账，新版保留全部行。 |
| 影像分区窗口与像元归属检查 | 0.0.61 首批 | tests/test_zonal_windows.py 和 test_zonal_oracle.py。另对 100 组随机影像打乱 5227 个分块的次序，逐像元独立计算 3651958 个像元的六类归属，结果一致。逐块重复提交均已拦截，未影响有效块。 |
| 地块分区的面积覆盖率、有效率与变化率 | 0.0.62 首批 | tests/test_zonal_coverage.py、桌面 change-zonal。以解析矩形和行列号独立分类 3039840 个像元，再用归档 B zonal 和 zonal_table 生成 45 份对账表，270 行、所有列与当前导出的 zonal_balance.csv 逐字节相同。 |
| 未覆盖面写出回读及面积一致性 | 0.0.63 首批 | tests/test_uncovered_review.py。外部回读发现完全覆盖地块有约 3.64×10⁻¹² 平方米的减法尾差，且无交集时重复切分改变顶点顺序。按归档 B 取实际差集面积，无交集保留原面。验证 5 种半径、每种 164 个地块，逐行和四项汇总与归档 B 一致。GDAL 3.12.4 重读 10 个文件共 577 个面，含 4 个空层，面积差为零。 |
| 覆盖面图层与未覆盖面切换 | 0.0.64 首批 | tests/test_coverage_export.py 与桌面 coverage，包括仅相切的空图层、覆盖与剩余面互补、命令行、不同项目对话和版本的下载隔离、参数追溯与撤销。GDAL 3.12.4 核对 20 份文件，含 5 份空图层，917 个面的编号、有效性和面积一致。 |
| 属性缺字段和空值的要素定位 | 0.0.65 首批 | tests/test_field_summary.py 和 test_attachment_summary.py，覆盖缺字段、空值、字段顺序变化、数值 0、布尔假、空白字符串和中文点表。桌面 zonal-area 验证滚动后的编号位置和汇总宽度。首测发现纵向滚动条占用约 10 像素未被扣除。固定预留滚动条位置，复测汇总宽度 351.56 像素，滚动区 352 像素，首列横移为零。 |
| 对话版本树与撤销分支 | 0.0.66 首批 | tests/test_version_branches.py、桌面 version-tree，覆盖已撤销修改、分叉、重做、带追问的空项目、损坏的父版本以及 CLI 复现。 |
| CGCS2000 三度带、六度带互转 | 0.0.67 首批 | tests/test_six_degree.py，对 22 个六度带坐标系核对逆算、坐标轴及前缀。桌面 six-degree 核对换带、导出、来源、去掉带号和换回三度带。三度带和六度带的重合登记区域共做 248 组双向换带，6200 个点与从原经纬度直接用 PROJ 投到目标坐标系的结果相比，最大平面差 0.00000781 毫米，最大往返差 0.00000746 毫米。比较的是计算差异，不代表野外测量精度。 |
| 按请求带宽建议中央经线 | 0.0.68 首批 | tests/test_six_advice.py，覆盖 22 个六度带投影、登记范围与数学分带不完全重合的边缘、跨带和跨基准。桌面 six-choice 验证请求和选择分属两轮，允许重开后补答。发现 EPSG:4547 中央经线上的点逆算为 114.00000000000001°，可能被误判在第 20 带内。并用度值和弧度往返后的界线做严格内含检查。20 组带号及免带号的三度带中央经线样例均不再推荐六度带。逐一复测 2000 个带界点，并修复答错六度带号后原件无法继续使用的问题，重开可更正。 |
| 两期影像空间对齐和波段一致性 | 0.0.69 首批 | tests/test_pair_grid.py 和桌面 pair-grid 对照归档 B pair_grid，拒绝不匹配的输入时不读像元。以 Rasterio 1.5.2 及 GDAL 3.12.2 读取 18 份合成 GeoTIFF，两两组合的 324 组中 96 组网格不合、188 组定标不合、40 组通过，其中 6 组另有描述差异提示。 |
| 两期影像只读预检 | 0.0.70 首批 | tests/test_pair_inspection.py 与桌面 pair-inspection。CLI 和对话共用注册命令。核对原始哈希、两期顺序、未知参数、重开、接着计算及保留原成果，预检与计算阶段使用相同错误码。选择层和补充阈值的原句分开追溯，避免套用上一版层号。 |
| SHP 中文文件组溯源和附件入口验收 | 0.0.71 首批 | tests/test_shp_encoding.py 和桌面 shp-gb18030，核对中文扩展字、同名文件组、ZIP、显式编码、CPG 冲突、两种编码的相同解码与歧义追问。 tests/test_shp_readings.py、桌面 shape-source，覆盖 CPG、自动解码、用户指定、分区计算、重开、接着修改及记录不一致的拦截。 tests/test_attachment_replay.py 和 test_attachment_summary.py。通过桌面接口逐一检查 30 组正常输入，逐层比对格式、数量、EPSG 和范围，未报异常。另 15 组缺陷输入均检出指定问题。重开项目后仍可补答并计算。 |
| 参数来源和投影预检 | 0.0.72 首批 | tests/test_cli_preflight.py 与 test_cli.py，覆盖转义后同名、第二个任务的重复半径、无效编号、不存在的中文路径、无附件的样例与有效读取选项。test_replay_fields.py，外部 150 句回放中 120 份成果 316 个标注字段全部匹配，均有用户来源。20 次补答对应 25 项缺失字段，全部来自第二轮。另核对布尔值与数字、转义重复键、错误默认来源和提前取值。tests/test_projection_preflight.py 对 12 组无效输入检查进度仅到首步。另测带外换带请求、正常阶段顺序。地块查询和缓冲区各以两种输入顺序核对源带号错误，在建立图层转换前终止。 PROJ 对照 248 次转换共 6200 点，最大平面差 0.00000781 毫米。另核对 2000 个分带边界点。 |
| 查看各版地图参数 | 0.0.73 首批 | test_branch_params.py 与桌面 version-tree，核对 900 米和 850 米两个分支、两类图层、投影与影像参数。 |
| 检查点最大残差与误差复核 | 0.0.74 首批 | tests/test_survey_peaks.py、survey-residuals 与 helmert-residuals。对照归档 B survey.analyze_points 的 max_xy_m 和 max_abs_z_m，复核残差分量、长度、分组 RMSE、检查点最大值，不据此判定达标。 归档 B 的复数模长与此前 hypot 在 90 组算例有 30 组最大值末位不同，最大差 1.11×10⁻¹⁶ 米。按归档方式对照 4455 个检查点后，90 组的平面和高程最大值、RMSE 四项逐一相等。 |
| 平面四参数检查包 | 0.0.75 首批 | tests/test_survey_bundle.py 与桌面 survey-archive。对照归档 B 的 survey 和 delivery 字段，核对来源、残差正负号、转义后的点号、控制点与检查点分离、客户端及跨对话访问。 在 0.0.73 安装版生成 40 份不同残差的项目记录，迁移后核对 160 条检查点记录，旧版计算的残差长度和原始记录完全相同。 |
| 默认参数逐项复核 | 0.0.76 首批 | tests/test_replay_assumptions.py 和 docs/migration/replay.md。验证未要求的额外输出、错用范围、未经证明的坐标系或单位等情形。 |
| 植被指数与统计文件 | 0.0.77 首批 | tests/test_ndvi_archive.py 和桌面 ndvi-archive，归档 B ndvi 的 14 列顺序、两种输出一致性、损坏来源、统计或影像时拦截。 |
| 地块叠加结果打包 | 0.0.78 首批 | tests/test_buffer_archive.py 和桌面 buffer-archive。归档 B vector 的五列顺序、精度和公制单位。核对虚假面积、篡改文件、跨版本、撤销、重做与显示单位切换。 |
| 标题修改与跨工艺历史重开 | 0.0.79 首批 | tests/test_portable_history.py、桌面标题修改与撤销。复制关闭的项目到另一中文路径，重开后逐一撤销并重做地块、影像、坐标和测量共十版，对比全部数据、来源，另建分支后复查三类包的摘要。仍为同机测试。 |
| 压缩包记录与版本核对 | 0.0.80 首批 | tests/test_archive_references.py 包含跨工艺引用、不存在的版本、错误行数、布尔值与计数混用、摘要格式、原文件意外进入对话及已分叉记录。 |
| 影像出图和图层目录核对 | 0.0.81 首批 | tests/test_catalog_request.py 对照命令行核对 4 种说法、不匹配的源坐标系、歧义数字及未读取要素行。 tests/test_t02_requests.py 和 tests/desktop.mjs 另核对植被指数出图原句、补答及拒绝复合要求。 |
| 波段灰度预览与对话入口 | 0.0.82 首批 | tests/test_command_phrases.py 逐条核对 78 种说法调用的命令、执行结果和版本记录。另核对两条不能直接按网页坐标处理的请求。 tests/test_band_preview.py 核对分块、无效值与透明区域，桌面 band-stats 图核对各层实际绘制像元数。 |
| 可用半径和越界说明 | 0.0.83 首批 | tests/test_radius_alternatives.py。对照归档 B 的距离和面积用例。20 个有效长度、5 组追问和 12 组显示单位符合原值，46 个歧义或错误长度及 25 个违规面积要求均未执行。其中“一公里和两公里”保留现有追问，归档拒绝，均未产生结果。未沿用旧模板坐标系默认值。 另用桌面测试核对四行缩略图的完整显示和列对齐。 |
| 坐标样例回放项目 | 0.0.84 首批 | tests/test_replay_coordinates.py 另用全组合成输入验证。以归档 B 的坐标回归集逐组发起对话，核对正确值的输出坐标系、原数据摘要、错误值对应的诊断要点及版本不变。重开后按 12 条对话分别核对。未将归档用例或结果项目提交。 |
| 对话与命令行对账 | 0.0.85 首批 | tests/test_cli_catalog.py 与 tests/test_cli_project_read.py，26 条命令的命令行结果与对话实际调用完全相同。含原件字节、重复批处理、预检、读取活跃事务日志、异常退出时清理及复制期间发生修改时拦截。权限测试见 tests/write-access.cjs，撤销重做见 tests/test_portable_history.py。 |
| 命令参数与输出说明 | 0.0.86 首批 | tests/test_command_descriptions.py 遍历注册表，核对必选字段、可选默认值及说明。资源信息列出影响因素，尚不能预测运行时间与所需磁盘容量。 |
| 逐项核对迁移清单 | 0.0.87 首批 | [逐项对照](coverage.md)与 tests/test_migration_evidence.py。核对每条被选中的记录恰有一行，目标模块、注册命令和回归测试都存在。仅检查对应关系，仍须分别复核算法结果。 |
| 将回放保存为项目 | 0.0.88 首批 | tests/test_replay_project.py 另用合成样例覆盖计算失败、核对失败、已有目录和未指定保存位置。归档 B 的 150 条外部指令回放 120 项完成，30 项拦截，项目重开逐项核对。 |
| 本机记录的保留设置 | 0.0.89 首批 | tests/test_record_settings.py，隔离项目覆盖同名字段、转义后字段冲突、无效天数、重开与保留真实确认流程。 |
| 核对版本记录里的命令 | 0.0.90 首批 | tests/test_action_lineage.py。核对各分析类型及改标题前后，阻止错误命令、脱离父版本改名、原始批次变化、统计被改写。从 UTM 和 Web 墨卡托回到原始 WGS 84 经纬度时，输出坐标系和输入相同。新记录保留命令名，旧记录按原有网页投影提示区分。 |
| 自定义投影比例因子 | 0.0.91 首批 | tests/test_custom_scale.py 与桌面 custom-scale。按 [PROJ 横轴墨卡托参数](https://proj.org/en/stable/operations/projections/tmerc.html) 使用中央经线比例因子，独立比较直接管道结果和扣除加常数后的坐标缩放。未根据高程推算比例因子。 |
| 成果回读与旧记录清理 | 0.0.92 首批 | tests/test_change_readback.py 模拟压缩包内 6 个成员分别丢失、截短或内容改变，并独立检测公用 CSV 写出顺序出错。测试覆盖有分区及无分区结果，未改变既有表头。 tests/test_clear_storage.py 对分支、待答和已撤销记录逐项检查，覆盖数据库空闲页、日志和本机临时目录。 |
| 安装后旧名检查 | 0.0.93 首批 | tests/test_installed_names.py 验证嵌套函数、资源、文件路径及缺失后端等情形。Windows CI 扫描打包前界面，本机另查实际安装目录。 |
| SHP 图形与索引一致性 | 0.0.94 首批 | 依据 [Esri Shapefile 技术说明](https://www.esri.com/library/whitepapers/pdfs/shapefile.pdf) 的表 1、2 和 17，tests/test_shape_index.py 复现错误头部、记录编号和偏移问题。只处理记录连续且可对应的文件，不自动修复或重排。 |
| 早期 SmartApp 项目升级 | 0.0.95 首批 | tests/test_project_upgrade.py 核对新提交的日志页、关闭后不在原件旁创建日志、识别损坏库与缺字段、异常清理及恢复重试。另用安装后的独立进程重开合成项目，未在其他物理机器上实测。 |
| 检查数据后按样例选择 | 0.0.96 首批 | tests/test_inspect_choices.py 以 UTF-8 和 GBK 两种实际编码核对重开后补答、检查记录和原件不变。桌面证据 inspect-choice、inspect-again，已纳入 T02 对话截图清单。 |
| 地图旁的数字与单位 | 0.0.97 首批 | tests/desktop.mjs 的 result 截图中核对半径、地块个数和面积，检查文本未改变，数值与单位各自位于同一行。 |
| 本机桌面试用记录 | 0.0.98 首批 | tests/test_checkpoint_page.py 核对缺失截图、异常验证记录及每组对话的入口。T02.02 CLI 与撤销、T02.05 附件和入口预检、T02.06 波段识别按各项 evidence 复核。当前范围不等同于全部旧能力迁移完成。 |
| 回归集补充参数检查 | 0.0.99 首批 | tests/test_replay_context.py 和 docs/migration/replay.md。保留原 316 项参数对照，新增 18 项独立标注和 26 项原话检查，另核对 278 个默认来源。仅反映归档回归集。 |
| 指定抵偿面椭球高和代表纬度 | 0.0.100 首批 | tests/test_surface_scale.py 与桌面 custom-surface。方法参考 [NOAA NGS 的低变形横轴墨卡托算例](https://geodesy.noaa.gov/PUBS_LIB/NGSRealTimeUserGuidelines.v1.1.pdf#page=141)，使用 EPSG:4490 椭球参数，按 k₀ = 1 + h / R 计算，R 为给定纬度的高斯平均曲率半径。独立按两主曲率半径、PROJ 比例及直接管道复核。仅为明确选择此近似方法的项目提供计算，不作规范适用性结论。 |
| 平面四参数独立复核 | 0.0.101 首批 | tests/test_plane_oracle.py 比较 512 组带扰动的合成数据。合计 3584 个参数值，最大相对差约 1.72 × 10⁻¹⁰。另用安装程序的服务复查 32 组。 |
| 清除前再次核对项目文件 | 0.0.102 首批 | tests/test_clear_identity.py 验证内容相同的数据库副本替换原件、硬链接共享及一次性确认。另在临时项目复核现有清除和保留策略测试。 |
| 指令回放验收汇总 | 0.0.103 首批 | tests/test_replay_quality.py 验证样本不足、无标注、分类遗漏和错误默认项均无法通过。对照归档的 150 项，334 项独立标注均匹配，26 项引文另计，638 项来源均可归类。详见 docs/migration/replay.md。 |
| 像元有效性统计逐项对账 | 0.0.104 首批 | 对 1 至 14 个像元的全体计数分布，以归档 B 的 ndvi_table.partition、rows 和 change_table.validity 为对照。按类别位置对应编码，核对像元数、百分比及两期覆盖面积。单景 27,132 组和两期 2,380 组完全一致，无有效像元时分别拦截 11,627 组和 679 组。tests/test_grid_partitions.py 从像元类别序列独立生成同一集合。 |
| 地块覆盖面积核对表 | 0.0.105 首批 | tests/test_buffer_balance.py 覆盖四种面积单位与全部、东侧、西侧三种范围，复核两组面积关系。桌面 area-unit 拍摄平方公里与平方米两列。 |
| 五份归档样例的项目转换 | 0.0.106 首批 | 归档 A 与 B 的三份点与地块文件字节相同，另外两份来自 B。三份项目重新打开后分别有 1、12、150 条对话。tests/test_replay_samples.py 检查移位、失败清理、禁止写入输入目录和覆盖。 |
| 成果表中的特殊编号 | 0.0.107 首批 | tests/test_identifier_delivery.py 对照归档 B 检查四种公式前缀、已有引号、前导零及中文逗号引号。在第 101 行注入错误编号和重复编号均被拦截。另核对两张检查点表和项目重开。 |
| 从 Windows 打开移过来的项目 | 0.0.108 首批 | tests/test_open_project.py 验证已提交的 WAL、目录完整性、数据库结构、设置隔离和独立修改。tests/write-access.cjs 核对导出路径，桌面 moved-project 画面验证清空默认记录后仍能从另一目录重开并续改。 |
| 查看完整的距离范围 | 0.0.109 首批 | 桌面 revision 和 revision-narrow 用比例尺核对水源南北跨度加两侧 800 米距离均在图幅范围。未改变空间结果、面积口径或坐标。 |
| 分区像元归属核对 | 0.0.110 首批 | 归档 B 的 384 × 512 合成影像按 50 列 40 行分割。1,969 块有共同有效像元，31 块只有无效像元。逐块切片比对，并核对导出表的 2,001 行。另测 257 列小区和四区共角的唯一归属。 |
| 跨运行机项目回放 | 0.0.111 首批 | 按 K01-01、K01-04、K01-05 构造全新合成项目。只在 CI 的两个作业间传递该项目，不写入仓库。tests/test_portable_windows.py 已在本机不同进程核对传输与损坏拦截。跨运行机以 reopen 作业结论为准。 |
| 坐标系说法和选项回放 | 0.0.112 首批 | tests/test_crs_roundtrip_requests.py 逐句使用既有词表。51 句直接转换，11 句先追问再按选项转换。逐一核实坐标系、输入来源、历史以及相对 PROJ 的 0.1 毫米上限。另见 tests/test_projection_preflight.py、tests/test_replay_coordinates.py。 |
| GeoPackage 面的字节顺序 | 0.0.113 首批 | tests/test_gpkg_binary.py 对照八种组合，以 data.check 检查图层，并核对地块查询与缓冲区的全部地块几何、编号和面积行。源文件的比对摘要不变。 |
| 跨机重开 | T02.03 | [Windows 作业 52415047726](https://github.com/ChrisJiang123/SmartAPP/actions/runs/52415047726) 的第二台运行机重开合成项目，核对输入摘要、指定版本压缩包、重做、续改及对话审计。仅限自动测试环境。 |
| 导出、本机设置和 ZIP 错误恢复 | 0.0.114 首批 | tests/desktop.mjs 逐个核对五种编号在对话表格中不变，直接导出的 CSV 可还原，见本机 csv-identifiers 截图。 tests/test_preference_fields.py 覆盖普通和转义重名、写权限、联网许可和凭据操作，tests/write-access.cjs 验证拦截并保留旧版有效设置。 tests/test_preference_recovery.py 用四种损坏配置核对读取无写入、不用模型、重置后能做本机查询。桌面回归核对重名写权限的提示、恢复和选择后的落盘值。 tests/test_archive_recovery.py 复现首次解压报错后对话未结束，覆盖五类异常、重开、替换附件与再修改。 |
| 面积修改与覆盖包 | 0.0.115 首批 | tests/test_area_roles.py 覆盖长度误填、多条件修改、原版本与撤销。归档 B 的单独半径指令和面积单位指令可识别，明确附带打包的五条另行核对。 tests/test_revision_export.py 检查五种边改边导出、下载、重开、回退、打包错误及额外条件拒绝。归档 B 的 test_core_revision.py 中 8 条半径修改、12 条面积修改、45 条应拒绝的指令按原参数和导出标记核对，详见本机 out/revision-0118.json。 |
| 数字边界与双波段核对 | 0.0.116 首批 | tests/test_grid_metadata.py 复建归档 B 的长方形像元样例，对照 DN 与 K 两层的空间范围、定标、相互独立的结果。无效参数在开图前拒绝，越界和定标等错误核对实际内存流已关闭。不保存原影像中的描述文本。 tests/test_survey_code_boundaries.py 核对归档 B 中五种有效声明和三十个不完整或含糊的声明，另测全角、制表符、断开编号与追问后改正。仅核对当前对话中的参数，未导入旧方案。 tests/test_numeric_boundaries.py 核对 17 种不应执行的拆分、6 条有效句，以及修改现有结果和预检后的接续。 |
| 压缩影像与原图取景 | 0.0.117 首批 | tests/test_strip_grid.py 检查 64 个三度带和六度带，另核对定义矛盾及坐标舍入造成的零宽高。对归档 B 投影网格核对程序逐一输入三度带 4200 组边界，252 组通过、3948 组拒绝，结果一致。见本机 out/registered-grid-0122.json。 依据 [TIFF 6.0 第 13 至 15 节](https://www.itu.int/itudoc/itu-t/com16/tiff-fx/docs/tiff6.pdf#page=57) 校验每个块。tests/test_tiff_lzw.py 覆盖字典重置、变长码、长度错误、两种字节序和波段组织。独立使用 Rasterio 1.5.2 生成 28 份影像，逐像元核对植被指数，778316 个位置均匹配。原图和对账摘要只在本机，见 out/lzw-0123.json。 按 [TIFF 6.0 NewSubfileType](https://www.itu.int/itudoc/itu-t/com16/tiff-fx/docs/tiff6.pdf#page=36) 区分原图、缩略图与掩膜，tests/test_tiff_overviews.py 覆盖顺序改变、两期比较、波段统计及异常目录。用 Rasterio 独立生成 8 份 GTiff、COG 样例，覆盖 LZW、Deflate 和有无掩膜，逐像元核对 851992 个位置，639479 个有效值及其余无效位置均吻合。本机摘要见 out/pyramid-0124.json。 |
| 变化率和单景波段来源 | 0.0.118 首批 | tests/test_change_validity.py 复核 257 × 513 边缘窗口、内部掩膜与声明空值、分区汇总、无共同观测及百分数运算顺序。归档 B 的 512 × 384 合成样例中，共同有效 190332 个，仅前期无效 1200 个，仅后期无效 5076 个。按 8 个阈值分别计算，分类图和差值图逐像元核对均一致。摘要见本机 out/raster-0125.json。 tests/test_band_phrases.py。对照归档 B 的 test_ndvi.py，6 条完整说法全部对应原层号，35 条拒绝或缺参样例在匿名双层影像上均未生成结果。区别在于层号按实有波段数核对，不套旧表单的 32 层上限。缺参时可按文件标签推断或追问。原四层样例用 Rasterio 独立生成，46080 个位置与直接计算逐项一致，44368 个有效。本机记录 out/bands-0126.json。 tests/test_index_windows.py 复核跨块和全空窗口。另用归档代码产生的 COG，按原测试中整数定标参考和绝对容差 1e-12 检查 131841 个位置，66121 个有效像元最大绝对误差小于 1.78e-15，见本机 out/integer-0127.json。 |
| 大图层和同名点 | 0.0.119 首批 | tests/test_survey_extents.py 复核归档 B 的最后一行轴颠倒、源参考同时异常、相同分带有无带号、跨日界线经度判断。核对 10000 对点的末行异常。边界错误逐组统计，错误点示例按输入顺序。 按架构第 8 节移除 2000 行旧限制。tests/test_gpkg_memory.py 覆盖第 2001 行坏几何、跨批重复编号和内存不足。使用 [Windows 可用内存查询](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/ns-sysinfoapi-memorystatusex)。从 2000 到 32768 个合成矩形，六次单独进程从已读入附件解码，耗时 0.032 至 0.500 秒，峰值工作集增量约 4.0 至 30.1 MiB。按数据库字节数的四倍加每行 4096 字节做初步预算，对复杂几何和后续叠加不保证上界。见本机 out/gpkg-memory-0128.json。 tests/test_survey_memory.py 核对第 10001 行数据的轴异常与有效拟合。按架构第 8 节移除行数上限，以每行 4096 字节加每字符 4 字节估算内存。7 个独立进程从已读附件进行平面拟合，范围 2000 至 65536 对，耗时 0.025 至 0.868 秒，峰值工作集增量约 4.5 至 59.3 MiB。本机 out/pairs-memory-0129.json。仅测合成平面点，预算用于预检。 |
| 大表与地图显示 | 0.0.120 首批 | tests/desktop.mjs 核对 640 个测量点、289 个转换点的首尾和中间记录、全表导出、三类地图符号和缩略图配色。长表同时渲染不超过 32 行。另查 500 米与 800 米缓冲范围、地块数量及面积。 |
| 点表错误定位 | 0.0.121 首批 | tests/test_survey_fields.py 交叉验证两种轴序、预检和拟合。对照旧版 test_survey_csv.py 的七种乱序缺陷，另测溢出、引号、混合大小写、两侧重复坐标与错误条数。 tests/test_site_row_details.py 对照归档点表的失效案例，核对自选列、两种轴序、两条坐标命令和缓冲命令，出现问题时不保留部分结果。 GBK 点表在三种换行方式下均按原列号定位，私有列名与数据值不会出现在问题清单。 |
| 同名点原表、基准与独立检查点分布 | 0.0.122 首批 | tests/test_original_row_positions.py 按归档 test_csv_report.py 的顺序复测八种同名点错误。对照 2,000 行普通点和 10,000 行同名点错误，显示前八条，每条只计一次，不回显数据值。 tests/test_survey_unverified.py 对照归档 test_survey_prompt.py 的 12 种缺项说法和 12 种冲突或不支持的声明，覆盖已附参数、补答冲突、先选轴序、重启和复用上版点表。再次答复的参数按轮次记录原话。 另对照 test_survey_declarations.py 的 8 种高程转换、28 种不受支持的高程及 58 种投影声明，全部拒绝。9 种待核实声明均识别出缺项。12 组高程句式与 2 组共同投影均提取原值。 tests/test_survey_distribution.py 使用归档 test_survey_distribution.py 的矩形、斜边、外推、检查点参考偏移和 802 点算例。复核面积、分布、最远距离及误差。保留全部记录和输入顺序，未沿用旧版的截取和置顶方式。另测三种说法、八种不支持的复合要求及重开项目。 tests/test_survey_extent_fields.py 对照归档 test_survey_projection.py 的单点颠倒情形，覆盖控制点与检查点、源与参考、两种轴序、带或不带前缀的 16 种组合。源点预检与拟合中的提示一致。未声明轴序时保持追问。 |
| 地块投影核对和附件解码 | 0.0.123 首批 | tests/test_vector_reference_names.py 核对中文与全角名称、两类大地基准以及追问后的参数来源。另逐句回放 test_vector_declarations.py 的 9 种无效声明和 31 种歧义声明，均未执行。两种 CGCS2000 声明与六个距离位置组合均保留正确数值。 tests/test_file_encoding.py 复测归档 test_input_roles.py 的九类异常和十一种原始长度。对点表、栅格和压缩包变更编码但保持实际字节相同，核对拒绝结果和原有项目历史。 tests/test_encoded_batch.py 复测三份文件的总量与 Base64 补位，核对两期中任一份编码错误均不解码首份。用模拟内存测试恰好够、少一个字节和读取可用量失败。估算范围限于解码所需的二进制字节和最大一份 ASCII 副本，不承诺整次作业的内存上限。 |
| 大幅面影像和大型地块数据的内存预检 | 0.0.124 首批 | tests/test_raster_memory.py 覆盖单边 16385、33 波段、可用内存不足和读取失败。独立构造 4097 × 4097 合成双波段影像，289 个计算窗口，逐像元核对指数、分类、差值共 50356227 个位置。见本机 out/raster-memory-0129.json。估算不包含所有临时对象和压缩器开销。 tests/test_gpkg_large.py 覆盖目录指纹、地块数、内存不足和无法测量。另用 75,563,008 字节合成文件，复核一层地块和三个要素，结果在本机 out/gpkg-memory-0130.json。仍需容纳原始输入、解码结果及 SQLite 副本，不保证任意大小的文件都能导入。 |
| 多波段影像和有效范围的分块读取 | 0.0.125 | tests/test_internal_mask.py 交叉验证条带、瓦片、波段交错和分平面存储，覆盖缺少末块及两期不同掩膜。用 8 份 GDAL 样例对照 851,992 个位置，再对合成 2,049 × 1,025 影像的 2,100,225 个位置逐个比对，含 1,800,191 个有效值。见本机 out/mask-memory-0131.json。 tests/test_sample_blocks.py 对四类存储组合按实际字节数及少一字节核对预检结果。另对交错存储的第 33 波段和分平面存储的第 1,025 波段分别计算两期变化，各有 65,536 个像元增加。本机对账见 out/band-blocks-0132.json。 |
| 分区统计、重名字段与变化阈值 | 0.0.125 | tests/test_zonal_requests.py 按归档分区计划核对 3 种语序、9 种附加要求和 8 种损坏的坐标系代码。含全角字符及空格的波段说法在项目重开和修改阈值后仍可追溯。 tests/test_geojson_roles.py 对三类数据在预检和计算入口分别验证 21 种字段冲突与 15 种属性错误。重开后又提交 4 份字段冲突的分区，原结果不变，换回有效数据后新版本按阈值重算。 tests/test_change_direction.py 逐一复核 4 组共 28 个像元的导出差值和类别。每组有 4 个变化像元，合计 15 平方米。5 种不可用阈值被拒绝。有效像元的差值溢出时中止，已遮蔽的像元仍按缺测处理。 |
| 纠正植被指数波段 | 0.0.125 | tests/test_band_recovery.py 覆盖首次层号越界、单个与成对波段冲突、重开、换图，以及仅查询波段时避免误计算。 |
| 保留原标注和复核后的波段用途 | 0.0.125 | tests/test_reviewed_bands.py 覆盖明确核对的三种说法、否定句、遗漏层号、重复层号和冲突标签。重新打开、改名并导出第 1 版后，分别回读 GeoTIFF 元数据和压缩包说明。对照同一影像，互换后均值 −0.125，再按原标注计算均值 0.125。归档允许直接手动替换，本版要求明确说明已核对，暂不覆盖缺失或相互矛盾的标签。 |
| 植被指数的层号与依据 | 0.0.125 | tests/desktop.mjs 在识别文件标注后逐行核对两种波段，再提交与原件标注互换的层号。先检查未产出结果，再按明确复核的要求计算并显示原层号和实际层号。见安装后画面 ndvi.png 与 band-review.png。 |
| 压缩包和多份附件摘要 | 0.0.126 | tests/test_summary_dialogue.py 在两种请求下各核对 3 种说法，确认通过 data.unpack 和 data.summary 读取，后续地块查询仍可使用原件。重开后逐组检查同包中的影像、点和损坏的文件。多幅影像只允许查看摘要，对话、命令和再次使用待处理附件均拒绝推断先后顺序。 本地用 5 份迁移样本重跑，3 个项目均可重开，12 个正常与 12 个应阻止的请求符合预期，另有 150 个对话全部重开。仅在本机保留 out/rehearsal-0130.json。 |
| 命令行按任务核对压缩包中的影像顺序 | 0.0.126 | tests/test_archive_summary_cli.py 用同包两景影像和一份表格覆盖 3 类输入选项和 2 种批次顺序。核对预演不读文件、清点成功、普通解包拒绝推断时相、批次状态及原件字节。 |
| 缓冲半径需要核实时的回复 | 0.0.126 | tests/test_radius_guidance.py 按归档 B 的 test_radius_declarations.py 逐组复核 18 条非半径尺寸、29 条待核实、24 条冲突和 6 条越界说法，均不生成计算结果或半截候选。三类提示各重开再更正，核对原话轮次、后续误用直径保留地块结果和有效修改。 |
| 只把缓冲半径交给 SmartApp 选择 | 0.0.126 | tests/test_delegated_buffer.py 复核归档 B 的 test_distance.py 中 6 种明确授权、8 种坐标系不明、12 种冲突和补答。300 米来自归档 plan_templates.py 的缓冲半径，只作探索预设。重开对话保留参数来源，按提示选取预设后保留原点表列、双投影和显示单位，手动更正后按原话标注。 另按原 test_core_revision.py 检查 8 条半径和 12 条面积修改及 45 条拒绝用例，解析结果符合预期。归档 test_plan_revision.py 拒绝重复指定同一面积单位，当前 test_area_display.py 要求保留本轮和撤销路径，这一差异待确认。 |
| 长字段的中文编码样例 | 0.0.126 | tests/test_encoding_context.py 复测相同英文前缀造成两个选项看起来一样的问题。两种输入各测 8 个长度，核对样例、原件字节、重开选取 GBK 和继续修改。桌面 encoding-long 在 840 像素窗口核对两种读法均可见，选择后返回地块。 |
| 两个坐标系分别用在哪里 | 0.0.126 | tests/test_vector_directions.py 对照归档 B 的 test_crs_prompt.py，核对 5 种编号顺序、单侧用途与全角写法，保留 CSV、面积单位和导出要求。另测两种投影方向均可、重开再补半径，以及编号、基准、额外操作和输入长度冲突。 按归档 B 的 test_vector_declarations.py 逐句核实 9 条无效与 31 条不明声明，都没有执行或给出方向候选。 |
| 按版本核对地图文件 | 0.0.127 | tests/test_layer_binding.py 用同一对话中的另一版完整文件替换记录，分别核对 NDVI、两期变化和 GeoPackage。检查对话、查看来源和下载均拒绝错换，原版仍可下载。另查改标题、撤销分支、没有附加记录的旧对话。这项检查用于发现存储不一致，不提供签名或身份认证。 |
| 复用已有图层前检查文件 | 0.0.127 | tests/test_layer_storage.py 复核 NDVI 图、两期变化包和未覆盖地块图层。先在隔离项目中损坏一个字节，再从其他对话生成相同文件，核对原版本、重做栈、输入批次和提示。恢复原字节后能继续，新版复用文件且只保存一份。 |
| 对话和命令行的输入核对 | 0.0.127 | tests/test_migration_routes.py、tests/test_cli_catalog.py 将 47 个清单条目连接到已验证的入口。26 个分析与历史命令分别跑三种说法，加上 6 个摘要和清点请求，共 84 条。每条用同一份输入执行预演及重复批次，比较返回字段与原件字节。这里核对当前版本各入口的一致性，归档算法另见各项对账。 |
| 在检查记录中核对同名点 | 0.0.127 | tests/test_pair_examples.py 按归档 B 的 test_survey_csv.py 核对重排列名、轴顺序、每种角色的头两条记录，分布问题保留例子。对照 CLI 和原件字节，核对显式预检不拟合、继续解算仍用全表。桌面 pair-examples 核对四行样例和源点坐标。 |
| 定位多部件地块中缺失的面和内环 | 0.0.127 | tests/test_parcel_parts.py 参照归档 B 的 test_parcel_integrity.py，测试两种字节序的 12 组不完整几何，按行定位空面、空内环和未闭合坐标。核对覆盖及未覆盖文件中的空子面、空内环、等面积缺件或位置偏移共 8 项。 |
| 按主键顺序查找有问题的地块 | 0.0.127 | tests/test_gpkg_geometry_diagnosis.py 参照归档 B 的 test_parcel_selection.py。对调写入顺序与主键顺序，逐个比对两种字节序、八类损坏几何。另核对缺失和重复编号后改选主键，检查、距离筛选及缓冲均不显示异常地块的原始坐标。 |
| 核对超过十万个位置的地块 | 0.0.128 首批 | tests/test_boundary_memory.py 将归档 B 的 100000 个位置上限改为分段核对的批量大小。与五点矩形比较整块查询结果、面积和距离，核对分段处的损坏位置、内环、分离面以及内存不足与未知。Windows 进程构面工作集增量按 100000、100005、250004、450004 个位置实测，分别约 180.4、180.7、181.2、172.2 字节/位置。按每位置 256 字节和每环 4096 字节估算，后者沿用 GeoPackage 逐行工作区，证据见本机 out/boundary-memory-0128.jsonl。不能代表全部拓扑或进程峰值。 |
| 按原始波段逐窗复核植被指数 | 0.0.129 | tests/test_ndvi_source_check.py 对照归档 B 的 test_ndvi_delivery.py 和 test_delivery_review.py。对 257 × 257 网格逐窗核对，注入同网格异景、波段反序、边缘改值、掩膜、统计错项、类型、错位等 17 种计算错误，另测写出器原地修改值、原点、定标、单位或公式。核对失败不生成版本，重新计算可继续。复用已解码的原始波段，不构成独立解码验证。 |
| 按时相顺序核对变化图 | 0.0.129 | tests/test_change_source_check.py 对照归档 B 的 test_delivery_review.py 以及 test_change_delivery.py。第二个波段数组被复用前先按 256 × 256 分窗计算对照值，保存类别和有效差值的顺序摘要。覆盖反转时相、改变阈值、换样本、调整像元而保留汇总、错置缺测等 17 类异常和两幅输出的 6 种写出故障。另核对分区入口、失败后保留原版本和再次计算。复用原始解码结果，不验证传感器时间。 |
| 逐块核对变化面积 | 0.0.129 | tests/test_zonal_source_check.py 对照归档 B 的 test_zonal_delivery.py。反序输入 257 个地块，分隔在两扇计算窗口两侧的增加和减少像元分别归属 P255、P256。另按像元中心对已投影地块逐条带反查，检查编号、共边、缺测、统计、覆盖和几何。注入 17 种明细错配，再互换相邻地块的计数行，全图总数不变时也会停止保存。沿用同一套投影和面积公式。 |
| 防止同时修改同一对话 | 0.0.130 | tests/test_parallel_history.py 对照归档 B 的 test_revision_checkpoints.py。用两个独立的服务实例在写入点交错提交，核对两次撤销或重做只消耗一步、改名与计算冲突时不追加版本或影像、只改变待补答文件时不丢失问题。不同对话独立保存。 |
| 保留过期窗口中的消息 | 0.0.130 | tests/test_visible_turns.py 用两个本地接口验证拒绝过期撤销、正确续做、无效计数和未提供计数的兼容调用。桌面 changed-window 由第二个服务实例撤销，核对界面更新、草稿恢复和按 Enter 重新发送。 |
| 归档后端测试对照清单 | 0.0.131 首批 | [测试索引](test-matrix.md) 列出来自迁移条目的 58 份测试文件和 20 份相关后端测试。用 tools/check_backend_tests.py 在本机只读核对 A、B 两个快照的函数名，B 中共 533 个函数，A 中同名文件未发现只属于 A 的测试名。tests/test_backend_index.py 核对路径、数量、空文件、旧函数遗漏和本地测试引用。这组统计不代表原测试执行结果。 |
| 分析范围、面积口径和波段用途 | 0.0.132 首批 | test_analysis_conditions.py 按归档 B 的 test_plan_constraints.py 对照 44 条语句，其中 9 条支持、22 条提示冲突、13 条拒绝。另核对波段用途原话、范围与导出参数和两个冲突并存。安装回放中核对 9 次计算与 22 次拒绝后的版本。 |
| 面积单位重复提示与连续修改 | 0.0.133 | test_revised_units.py 以归档 B 的 test_core_revision.py 中 20 条修改、45 条拒绝为参照。另从默认显示和明确指定亩两种状态起步，交替修改半径与面积单位，重开后核对来源、撤销和平方米导出。安装后核对 5 次重复指定、12 次交替修改、2 份面积表。与旧版差异仍在 docs/questions.md 第 5 项，未改变现有撤销约定。 |
| 防止投影候选的名称和编号错位 | 0.0.133 | tests/test_projection_registry.py 对照归档 B 的 test_projection_guide.py 和 test_projection_contract.py，增加同基准跨带、南北半球编号互换、过期和登记范围错位。损坏项不进入缓存，恢复后重新查表。对 21 个 CGCS2000 三度带和 120 个 UTM 带逐一核对。 |
| 影像分带与适用范围 | 0.0.133 | test_registered_grid.py 复查归档 B 的 test_projected_crs.py 经纬度与参数异常。补测四类投影各 18 种损坏参数，另查非分带投影和跨日界线。用 EPSG 4491 至 4554 登记范围中点生成 64 幅 2×2 影像，在安装环境核对原编号、像元面积、指数均值和像元回读。 |
| 预设半径的原话与来源 | 0.0.134 | test_delegation_evidence.py 对照归档 B 的 test_source_records.py，核对完整授权、后续选项、投影追问、重开与同值修改。保存前及项目审计时复查原话、轮次及预设，不为旧项目补造授权。桌面测试 delegated-radius 核对来源展示。 |
| 切换对话时保留草稿和附件 | 0.0.134 | tests/desktop.mjs 在同一个项目中往返两段对话，检查未发送的文字、文件、返回的地图、延迟的发送失败和重发后的清空。截图 return-draft。 |
| 用键盘查找和打开历史对话 | 0.0.134 | tests/desktop.mjs 创建两条带全角数字的查询，用半角数字筛选并在候选间移动，确认输入法选词不会跳转、回车打开对应地图、无匹配时按 Esc 返回原草稿。桌面截图 search-keyboard。 |
| 直接复跑归档后端测试 | 0.0.135 首批 | tools/replay_migrated.py 对照归档 B 固定提交，保留 test_core_zones、test_crs_declarations、test_json_fields 和 test_band_labels 的全部断言。仅改模块导入，14 个测试及 70 个子用例通过。test_migrated_suites.py 检查文件不匹配、模块替换和失败状态。其余 74 份文件未由该工具执行。 |
| 定位影像坐标问题 | 0.0.136 首批 | tests/test_grid_diagnostics.py 比对 12 类网格错误在 data.summary、data.check 和 rs.ndvi 的提示，检查两期核对和变化计算是否指出前期或后期。保留 grid 错误码，不更改影像。安装版回放 12 个单景和双景对话。 |
| 核对变化阈值和波段序号 | 0.0.137 首批 | tests/test_pair_values.py 复核归档 B 的 test_pair_parameters.py 中 33 个异常表达和 6 个有效组合，覆盖整幅与按地块统计。旧表单限定 32 层，当前按文件实有波段检查。绝对差阈值按归档 plan_templates.PAIR_THRESHOLD 原范围核对，先验十进制再转浮点数，拒绝跨字段拼接。安装版 8 次异常修改保留原图和波段原话，修正后生成第 2 版。 |
| 查看历史图和继续改图 | 0.0.138 首批 | tests/desktop.mjs 在桌面端延迟第 1 版的返回，依次检查查看第 2 版、关闭、改成第 4 版和切换对话。迟到的失败提示留在原请求范围内。中文输入法选词时按 Esc 不关闭地图。画面见 history-preview。 |
| 检查参数引用的消息和版本 | 0.0.139 首批 | tests/test_origin_timeline.py 检查两个同值版本、改名、撤销、重做和独立分支。安装版单独建立三版合成项目，把阈值的依据改成之后的同文消息，或把改名版本的依据改成早期同文消息。查询来源和项目核对共拦截 4 次，恢复后再次核对通过。 |
| 复核影像参数引用的原话 | 0.0.140 首批 | tests/test_pair_evidence.py 覆盖全角、空格、单次多条消息、错位和截短的数字。解析与审计共用参数表达式和原文位置。在独立安装项目中取消阈值数字或改引波段原话，项目核对与查看来源均识别出 2 类问题，恢复后通过。 |
| 拖入点表就能看到错误数量和位置 | 0.0.141 首批 | tests/test_attachment_errors.py 对照归档 B 的 test_csv_report.py，按原列顺序复现 GBK 点表 5 处、逆序同名点表 8 处错误。沿用原报告的 8 条上限。安装版核对 4 份合成附件，共 2022 条错误记录。验证不回显单元格内容、不创建对话、响应禁止缓存。 |
| 优先通过点号辨认点表编码 | 0.0.142 首批 | tests/test_csv_previews.py 对照归档 B 的 test_csv_contract.py，检查前面有纯数字编号的点表、手动指定编号列、逆序同名点表和较长字段。单个选项的样例不超过 60 个字符。安装版在第三个中文点号处选择 GBK，读取 7 个点位，诊断内容未带出相邻坐标列和备注。 |
| 检查同名点的坐标量级和点号长度 | 0.0.143 首批 | 沿用归档 B 的 survey_points._coordinate 与 core/sg_data/formats.check_id，分别检查六列绝对值小于 1e8、点号为 1 至 80 个可打印字符。tests/test_survey_reader_limits.py 测试边界两侧、逆序表头和最接近上限的可表示值。安装版检查 12 个坐标边界和 1 个超长编号，全部按原行列定位。 |
| 识别归档中的测量示例 | 0.0.144 | tests/test_survey_example_origin.py 覆盖逐字段改动、调换行列、重新打开、改名、旧下载兼容和来源不一致。仅提交归一化摘要。安装版按归档 B 的 survey_points.sample 生成 4 份本机输入，原表及重排表均识别为示例，修改检查点后均不匹配原样例。各包均读回 5 个检查点。原表与重排行列的高程均方根误差完全相同，平面均方根误差因求和顺序相差约 2.48×10⁻¹¹ 米，未改变判定限差。 |
| 平面参数与残差方向 | 0.0.144 | tests/test_survey_parameters.py 覆盖 36 个参数、中心位置和残差方向的异常用例，含数值相差一个浮点间隔、缺项、类型错误和非有限值。安装版按原表、重排及改动检查点等 4 份输入核对复算提示、检查包和地图。未用本次一致性检查判断测量精度是否达标。 |
| 复核地心转换和空间点位 | 0.0.144 | tests/test_spatial_parameters.py 按三平移一尺度、位置矢量法和坐标框架法分别验证，注入错误旋转、平移、尺度、预测值、三维位置和残差。复算与主解算共用最小二乘内核，从原始点表重建输入，另按分量式检查预测值。安装版 3 个模型各跑两组，检查点移动 0.2 米时参数不变，改名、撤销后保留原结果。 |
| 投影原点与边界逐带核对 | 0.0.145 | tools/replay_migrated.py 新增固定归档 B 的 test_core_projection.py。只替换导入，合计 5 份、19 个测试和 121 个子用例通过。tests/test_grid_origins.py 逐一核对 64 个分带的一侧开区间、相邻浮点数和错配的中央经线。安装版按 64 个投影各生成一张 4 像元影像，指数均值与像元面积对上。 |
| 保持距离和候选值的原文边界 | 0.0.145 | tests/test_radius_tokens.py 覆盖中文数字、全角小数、半公里、缺单位和多个候选，验证完整距离仍可紧邻点表或导出要求。安装版拦截 8 句被拆开的距离，保留原地图，正常指令生成覆盖面并可撤销重做。 |
| 进度读取失败后自动恢复 | 0.0.146 | tests/desktop.mjs 在真实计算时中断一次进度读取，模拟延迟的旧对话错误、停止失败和新对话打开失败。核对输入、地图与版本，4 条请求只提交 4 次。 |
| 地图全屏时搜索对话和编辑草稿 | 0.0.146 | tests/desktop.mjs 检查全屏地图、Ctrl+K、Ctrl+B、窄窗、遮罩和地图切换。按实际可用宽度核对输入框高度，确认内容不丢失。截图见 draft-resize。 |
| 连续提交与并发更新 | 0.0.146 | tests/test_followup_order.py 核对同一窗口刚保存一轮时接续第二条修改。一次性回执只在本次服务中使用。跨会话、跨窗口、重复、超前和不匹配的记录仍会被拦截。桌面测试先发改成 500 米再仅保留东侧，检查地图和表格。 |
| 缓冲区面积核对文本 | 0.0.147 | tests/test_balance_report.py 复核 4 种单位及默认值、5 项原始面积、微小交集和单位词所在位置。归档 test_unit_parsing.py 只改导入，六份共 25 项、154 个子用例通过。安装版按两种半径和四种单位读回 40 项，撤销重做后文本一致。 |
| 定位 GeoJSON 字段冲突 | 0.0.147 | tests/test_collection_roles.py 和 test_geojson_roles.py 检查转义后同名、嵌套属性及不同输入角色。安装版 7 次分区重复字段错误均指明地块文件，保留原地图。固定归档 test_core_formats.py 保留隔离进程的导入检查，格式读写共同使用当前模块。7 份合计 30 项和 160 个子用例通过。 |
| 一句话修改后准备成果包 | 0.0.147 | tests/test_single_revision.py 对照归档 B test_core_revision.py，另测句号分隔、直接导出和多项修改冲突。安装版 6 条指令逐包读回版本、摘要、图层和表格，撤销、重做与审计通过。八份归档测试合计 36 项、225 个子用例通过。 |
| 植被指数的中文像元表 | 0.0.148 | tests/test_pixel_report.py 覆盖最后一个不完整分块、标签和数值改动、旧项目下载。9 份归档测试共 38 项和 233 个子用例通过。安装版核对 21 个单景结果的 126 行中文计数和比例，导出包重新读回。 |
| 记录待核实基准的原话 | 0.0.148 | tests/test_basis_parts.py 按原句位置保留全角字符、标点、两个待核实项和补答轮次。安装版 12 组待核实陈述均按原文记录，并按明确回复完成试算。10 份归档测试共 43 项、248 个子用例通过。 |
| 核对历史后端测试中的变动 | 0.0.149 | tests/test_archive_deltas.py 覆盖同名方法、局部函数、异步声明、参数、装饰器和断言。两份只读归档的 269 个同名测试中 86 个语法树不同，另有 264 个新增。签名类型标注不参与比对。外部辅助函数或夹具变化不在统计内，不能据此认定数值或行为一致。 |
| 微小外推距离和残差保持可见 | 0.0.149 | tests/test_survey_small_distances.py 在矩形凸包外放置检查点。按实际坐标计算，从 1e-7 米到 100 米共五组，核对对话、命令提示和项目重开。安装版同样核对这五组，桌面测试查看高程均方根误差、带符号残差和外推距离。未更改数值算法或容差。 |
| 核对缓冲区覆盖和剩余范围 | 0.0.150 | tests/test_buffer_parts.py 验证嵌套集合、相切、带孔、重复点、空侧和重叠线段。安装版沿重叠线段切开矩形，重新读回覆盖与剩余图层，验证两块余面和覆盖面能拼回原地块。归档 B 的 buffer_geometry.partition 与当前实现按 4 个半径、3 种方位和 3 种导出方式核对，共 36 组、3936 条逐块记录、1494 条 GeoPackage 面记录。面积、编号顺序及几何拓扑相符。与上一实现逐字段比对这 36 组的结果也一致。复跑 11 份历史测试，49 项和 258 个子用例通过。 |
| 核对前后两期影像的定标来源 | 0.0.150 | tests/test_pair_band_records.py 检查两期两层、各字段独立性、原始描述保密、缺失比例或偏移及重开后接续计算。与归档 B 的 pair_grid.describe 相比，出于本机隐私约束仅传出描述是否存在和是否相符。安装版互换缺失字段分别检查预检和续算中的前后期提示。 |
| 翻看之前的消息时保留阅读位置 | 0.0.151 | tests/desktop.mjs 延迟读取进度，打开一段多版地图的对话，向上滚动并输入草稿。在第 6 版结果出现后核对滚动位置和草稿内容，第 7 版验证重新跟随。 |
| 按原话复算缓冲半径 | 0.0.151 | tests/test_radius_evidence.py 核对全角、中文、半公里、带空格的单位、换行的投影补答以及 17 项错误引用。提取和复核共用十进制换算。安装版独立合成项目修改三种引文，查看来源与核对对话均拒绝，恢复原文后再核对通过。 |
| 区分同一投影编号在两组测量点中的用途 | 0.0.152 首批 | tests/test_survey_attribution.py 覆盖同编号互换、只留数字、全角输入、转换约定和高程名称。安装版另在独立合成项目中分别调换来源和截短引文，核对对话与查看来源均拦截，恢复记录后可通过。 |
| 处理中途修改时保留每次提交的文件和原话 | 0.0.153 首批 | tests/test_input_snapshot.py 在进度回调中调整附件顺序、改名并清空调用方列表，核对缓冲、两期预检、两期比较和摘要输出。另在挂起时更改调用方对象和返回的进度，核对最终项目中的文件及原句，确认连续提交独立保存 ZIP 路径、共用不可变的原文内容。 |
| 连续发送多条地图修改 | 0.0.154 首批 | tests/test_queued_corrections.py 和 test_followup_order.py 逐轮核对接收位置、回执唯一性和跨窗口冲突。桌面测试暂缓返回请求，排入半径、范围、标题三项修改，逐轮确认已保存后再返回，核对第 4 版地图及输入框。安装版通过 8 次提交，重启后旧回执失效。 |
| 核对地块编号来自哪一列 | 0.0.155 首批 | tests/test_identifier_sources.py 对照要素 id、三个属性字段和顺序编号。数据检查保留缺列与空值诊断，缓冲区、附近查询和分区统计披露后备字段。安装版附件摘要核对 10 个输入。归档 B 只取 id 和属性 id，当前读取器也支持编号和 name，处理差异列入待确认项。 |
| 用两期原始像元复核变化面积、变化率和覆盖率 | 0.0.156 首批 | tests/test_change_metrics.py 按归档 B test_raster_validity.py 的 6 像元例子比对 100 平方米、33.33% 和 50%。另外让表格和 CSV 一起出错，双期与分区两条路径共 18 例拦截。安装版重开 40 个变化项目结果，用像元 CSV 重算三项指标。 |
| 下载时核对保存版本的统计数据 | 0.0.157 首批 | tests/test_layer_record.py 覆盖三类图层。改写参数、分类、指标和面积后，下载与项目核对拦截异常版本。旧版文件回执可以重开后改名。安装版重启后，统计被改写的版本返回 409，第一版文件字节不变。该检查检测项目内记录不一致，不替代外部签名。 |
| 查看来源时核对图层文件 | 0.0.158 首批 | tests/test_lineage_files.py 对照缺失、内容改变和同图改名，核对两期、植被指数和矢量三类历史。安装版读回三版来源后，用合成项目模拟第二版文件受损，当前追溯受阻，仍能追溯第一版。 |
| 核对归档示例点的编号和坐标 | 0.0.159 首批 | tests/test_site_example.py 独立构造点对，检查编号、东坐标或北坐标变化不误认。安装版只读归档 B 的目标点定义，两种顺序和两种列映射合计 4 组，核对改半径和导出后的提示。仓库仅存目标点规范化摘要。 |
| 区分示例地块和示例目标点 | 0.0.160 首批 | tests/test_parcel_example.py 用独立构造的地块验证顺序、环向、编号、边界和分区包说明。安装版按 20 块和 5 块归档样例重建几何，复核正序与倒序。8 份缓冲包和 2 份分区包按输入角色标注。 |
| 标明哪一期影像与示例数据一致 | 0.0.161 首批 | tests/test_change_example.py 对照单独使用、交换时序、改名和跨版本追溯。安装版用归档 B 的两期生成算法重建像元，核对正反顺序和单像元改变后共 4 组的来源说明及下载。仅保存规范化像元摘要。 |
| 识别归档植被指数示例影像 | 0.0.162 首批 | tests/test_ndvi_example.py 在两种波段存储方式下逐层改变一个像元，不把局部匹配当作完整示例。无标签先追问，错误层号停止。安装版核对两种存储顺序和单像元变更的 4 个结果及成果包说明。 |
| 识别跨任务使用的示例波段 | 0.0.163 首批 | tests/test_cross_sample.py 核对蓝光、绿光、红光和近红外四层的前后期角色，另测局部一致不影响整幅示例判定。安装版用 8 组两期输入核对差值正负、来源和成果包说明。 |
| 保留连续发送失败的消息 | 0.0.164 首批 | 桌面测试暂缓第一次应答，排入另一条消息并切换对话。断网返回后逐条核对两套附件、未发送的第三条文本和对话记录，避免覆盖、混用及自动重发。 |
| 投影和测量点表保留示例标记 | 0.0.165 首批 | tests/test_projection_example.py 使用独立合成点替换参考摘要，核对 CSV、GeoJSON 两种来源和五条命令，单个点变化时停止标记。桌面测试用标明示例的响应核对预览和导出表的 2 个投影点及 8 个同名点。 |
| 改标题前核对图层 | 0.0.166 首批 | tests/test_rename_layer.py 覆盖植被指数、两期分析与缓冲结果的统计改动、重复字段及文件变动。另检查更名不得夹带其他修改。安装版在统计损坏后拒绝更名，撤销后从正常版本继续，下载文件与原版相同。 |
| 说明分带建议和实际投影是否相同 | 0.0.167 | tests/test_projection_report.py 核对范围副本、单独外扩目标范围、登记或转换故障及显式投影。安装版选择 EPSG:3857 和 32650 分别复测，均保留用户选择。新纳入归档 B 的 test_projection_contract.py，保留原断言，12 份共 60 项及 258 个子用例。 |
| 定位原图层里的错误坐标 | 0.0.167 | tests/test_geometry_reasons.py 核对多面内环的原始编号、异常数值、复合线与多点的具体位置。预览、数据检查及缓冲命令返回同一说明。安装版按两轴各测试布尔、文本和过大整数，不回显输入值或编号。 |
| 撤销和重做时核对目标版本 | 0.0.168 | tests/test_restore_checks.py 核对三类图层、两种恢复方向、输入损坏和无效的重做编号。恢复失败时保留原记录和重做顺序，还原文件后可重试。安装版两次拒绝恢复已损坏的两期统计，之后从完好版本继续修改。 |
| 保留正在编辑的下一条消息 | 0.0.168 | 桌面自动化在拖入文件并输入新文字后检查侧栏示例、回填编辑与撤销。记录请求附件数量，核对输入框和文件名不变、编辑时不混入待发文件。 |
| 多附件与小窗口输入 | 0.0.168 | tests/desktop.mjs 用十个长中文文件名、十行文字复测 1366×768、980×580 和 760×540 三种窗口。逐一检查地图、对话、附件、输入和发送区域，滚至末项并移除，核对余下文件数与草稿。截图为 compact-attachments.png。 |
| 核对历史地图和对比图层 | 0.0.168 | tests/test_preview_verification.py 复测统计、文件、重复字段、输入损坏及无效编号。所选版本损坏时不返回预览。只有对比版本缺失或损坏时，保留所选地图并取消对比。安装版验证旧地图可打开、损坏统计被拒绝，以及大编号返回未找到。 |
| 项目版本编号与来源一致 | 0.0.168 | tests/test_version_identity.py 覆盖三个保留字段、有无历史命令记录的项目、写入回滚和错误的重做目标。安装版注入三处冲突，普通对话仍按原记录定位，历史预览、追溯和改名均未采用混入的编号。 |
| 接住连续两次拖入的文件 | 0.0.169 | 桌面测试在同一次事件处理中连续拖入地块和水源，等待两批附件都读取完成后核对文件名与顺序。按回车后检查第 1 版地图及 73 个地块的结果。 |
| 读取附件时切换对话 | 0.0.169 | 桌面测试暂缓读取地块文件，切换对话并成功加入水源文件，分别在返回原对话之前和之后结束读取。逐个核对两处草稿文字及附件名，并确认读取中不能发送。 |
| 缩短桌面回归的准备时间 | 0.0.169 | tests/desktop_inputs.py 与合并前的 25 组结果逐项比对，23 组内容完全一致。ZIP 内文件逐字节相同，多图层 GeoPackage 的记录仅建表时间不同。一次本机测量，准备阶段由约 17.5 秒缩至约 0.8 秒，安装版桌面测试时限仍为 120 秒。 |
| 分批添加同名文件时核对目录 | 0.0.169 | tests/desktop.mjs 在实际目录和单文件之间交叉拖入 SHP 和 DBF，检查两个方向、切换对话、大小写重名和整批拒绝。移除附件后再分两次加入同组文件成功。 |
| 在选择波段时检查影像位置 | 0.0.170 | tests/test_zone_rasters.py 对照归档 B 的 grid_zones。7 组错误东坐标分别用于单景、两期和分区，含仅右边界越界。EPSG 4547 和 4526 下逐像元读取 6 份输出，复核每格 50 平方米，指数 0.5 或差值 40。重开后模拟投影复核失败，原版仍可读取。安装版用 7 种冲突核对选层前后的提示。SmartApp 保留波段预览，按版本保存重复计算。 |
| 打开对话时拖入文件 | 0.0.170 | tests/desktop.mjs 暂缓新建响应，分别模拟失败、切换到其他对话和正常打开。核对输入框与发送状态、两个对话的文字和附件，在原对话找回先前草稿。 |
| 重开项目时核对附件记录 | 0.0.171 | tests/test_project_sources.py 在文件和来源列表中分别加入重复字段、转义重名、嵌套成员名和损坏的 JSON，核对读取、审计、追溯、继续修改和失败升级。安装版重开 4 个异常批次，版本接口拒绝读取，继续修改没有新建版本。 |
| 打开项目时保留原件核对依据 | 0.0.171 | tests/test_source_upgrade.py 核对早期三表结构、升级失败回滚后重试、复制时拒绝异常清单和打开时保留缺失记录。安装版重开两个对话，缺失的原件记录仍为空，该对话的预览和修改被拦截，另一对话成功生成第 2 版。 |
| 遇到无法读取的对话时保留草稿 | 0.0.171 | tests/test_saved_chat.py 覆盖重复字段、转义键、嵌套重名、损坏的 JSON 和形状错误。读取、发送和停止接口返回 409。安装版重开后核对损坏记录内容不变，另一条对话仍能修改。桌面测试模拟读取和发送的冲突，核对切换前后的文字和附件。 |
| 切换数据时重置地图图层 | 0.0.171 | tests/desktop.mjs 从第 1 版连续改到第 5 版。对比滑杆拉到最右侧，再修改半径，检查新旧结果各占一半。在同一批数据上保留隐藏操作。重新拖入后核对 3 层全选，修改后仍可对比。 |
| 同名点的完整高程范围 | 0.0.172 | tests/test_survey_closed_form.py 对照归档 B 的完整倒序列和末行异常。两种表头分别核对中心、旋转、尺度、平移、四个检查点的残差、分布与外推距离。保留归档浮点间距检查，修改一个检查点后参数不变。桌面核对两组范围，未声明投影时不拟合。 |
| 同名点原表列对应关系 | 0.0.172 | tests/test_pair_columns.py 复测两种 X、Y 顺序、反序列和大小写、七参数明确列名、修改标题与重开。替换列对应关系后阻止下载，旧版不补写字段。安装后重读 17 个回放包和 2 个解析解包。 |
| 按实际调用核对迁移清单 | 0.0.173 | 调整 14 条实现或测试指向。执行 733 项代表测试，47 项清单均在单个通过的用例中同时进入所列模块和命令。旧方案模板只检查命令说明，其他条目检查执行。包含预期拦截，不等于所有归档输出已逐字节相同。 |
| 记录两期影像的定标依据 | 0.0.174 首批 | tests/test_change_band_export.py 复核两种顺序、地块分区、阈值相邻的两个浮点数、负比例和改阈值后重开。按归档 B 的 257 × 513 网格核对两个掩膜、6 个窗口和 8 个无效像元。安装后从 40 份压缩包读回 80 份 GeoTIFF 的两期来源、比例、偏移及阈值。 实测紧凑布局中地图入场动画一度越过 1366 像素窗口右缘，改成原位淡入，沿用原有三档窗口边界断言。 |
| 分开历史地图与当前版地块统计 | 0.0.175 首批 | tests/desktop.mjs 在同一项目的两期地块统计中改阈值、打开第 1 版、分别移动光标到地图和第 2 版统计行，再回到第 2 版核对编号。修复前可复现错行高亮，修复后独立桌面测试通过。 |
| 区分栅格预览和原图 | 0.0.176 首批 | tests/test_raster_preview_grid.py 独立解码 PNG，逐格核对横图、竖图、单行和 1024 像元边界的颜色与透明度，并对照完整 GeoTIFF。桌面用 2048 × 36 网格检查单处变化，改阈值后回到预览尺寸提示。安装后复测两种漏显和非整倍植被指数网格。 |
| 先说明地块内的变化面积 | 0.0.177 首批 | tests/test_change_answer.py 用同一组全图变化 200 平方米的影像，分别核对地块内 100 平方米、零变化和缺少观测。另查长文件名、三句以内、调整阈值和撤销恢复。桌面检查首句和全图表头，安装后复测三种地块范围。 |
| 核对影像内的两处坐标系声明 | 0.0.178 首批 | tests/test_tiff_reference.py 对照 [OGC GeoTIFF 1.1 第 7 章](https://docs.ogc.org/is/19-008r4/19-008r4.html) 检查目录版本、类型和地理坐标系标记。用 CGCS2000 和南北半球 UTM 核对显式基准，复测重复键。安装后核对三幅正确声明的影像，另在指数、两期预检和变化计算中检查九处冲突。只对照已支持的投影，未增加自定义坐标系解析。 |
| 补问两期影像缺少的参数 | 0.0.179 首批 | tests/test_pair_questions.py 复测全图和分区、补答错误、项目重开、快速连发、换附件、撤销及每项原话来源。对照归档 B 的 test_pair_parameters.py，保留对不完整数字和错误条件的拦截，不代填阈值。安装后分别以两种顺序补答，重启再完成四次计算。桌面截图见 pair-ask-limit.png。 |
| 中途换文件 | 0.0.180 首批 | tests/test_input_steering.py 在保存前替换输入，复测三次连发、换附件后再修改、波段和阈值来源及项目重开。桌面重开同类项目并检查回填，截图见 interrupted-files.png。安装后重开带中断记录的项目、改标题并撤销。 |
| 让影像缩略图与右侧地图保持一致 | 0.0.181 首批 | tests/desktop.mjs 对 2∶1、1∶2、3∶1 三幅地面范围核对画布的非透明边界和原色数。修改前，2×2 指数网格的三种色值在缩略画布中出现 1608 种颜色。修改后只剩原三色。安装版另查三幅网格的坐标范围和预览数据。截图见 thumb-wide、thumb-tall 和 thumb-change。 |
| 核对影像投影细节 | 0.0.182 首批 | tests/test_projection_keys.py 按 [OGC GeoTIFF 1.1](https://docs.ogc.org/is/19-008r4/19-008r4.html) 读取 3077、3080 至 3083 及 3092，按参数编号查本机 EPSG 定义。复测单项、偏移顺序、重复、越界、非有限值和单位。安装版以 CGCS2000 和南北半球 UTM 核对三组一致及十八组后期冲突。仅处理支持的米制网格，不解析用户自定义投影。 |
| 先核对影像再追问 | 0.0.183 首批 | tests/test_pair_prompt_checks.py 对照归档 B 的 test_pair_parameters.py。旧版固定最多 32 层，当前根据内存预算和文件实际层数核对。只有一层的两期影像不能使用第 33 层。33 层影像可补答阈值继续计算，安装后核对全图 108 个变化像元和地块内 32 平方米，另查网格不齐和层号错误。 |
| 复测归档里的参数原话 | 0.0.184 首批 | tests/test_archive_parameters.py 复查语句来源、预期数值和拒绝执行归档表达式。固定归档的 44 句符合预期数值和动作，215 句拒绝，3 句追问。安装后用合成图层回放 44 句并逐项核对列入对照的参数。只覆盖首次请求及所列参数。详见[测试清单](test-matrix.md)。 |
| 核对迁移命令是否成功 | 0.0.185 首批 | tests/test_returned_commands.py 覆盖报错、追问、返回内容不完整及说明编号不符。提高核对要求后，原有 47 项中只有 46 项符合。tests/test_csv_points.py 增加两种编码下含引号与逗号的点表预检，核对列名、坐标范围和原件，安装后在对话中复查。再次运行 tools/check_inventory_calls.py，735 组用例通过，47 项都有同一用例的成功返回与模块调用记录。 |
| 多点水源保持分离 | 0.0.186 首批 | tests/desktop.mjs 使用同一对端点构造多点、两个独立点和一条连线，检查缩略图上两个端点和中点的颜色。安装后同样三种输入返回原几何类型，100 米查询仅在线状水源时选中中间地块。 |
| 先核对分区地块的投影单位 | 0.0.187 首批 | tests/test_zonal_projection.py 对照归档 B 的 test_zonal_plan.py。对两种经纬度编号，分别验证整句、缺一项参数和单独补答。在真实经纬度多边形上核对命令拒绝，文件声明不一致时保留原先的冲突提示。安装后再核对两次直接填写、两次重开后补答及正确补答的版本与来源。 |
| 复查输入约束和冲突说明 | 0.0.188 首批 | tools/replay_parameters.py 用固定提交内容和文件摘要复查 456 组首轮输入。62 组操作与预期数值一致，388 组拒绝，6 组追问，差异 0。tests/test_archive_scopes.py 核查 22 条附加条件的说明匹配规则和分区样句的字面替换范围。安装版另跑新增的 18 条有效对话和 22 条冲突对话。未将旧交互的覆盖参数、重复提交和再次编译断言计入。 |
| 先说要比较的影像，分步补齐参数 | 0.0.189 首批 | tests/test_pair_no_numbers.py 用四种说法核对分开、合并、颠倒顺序、错误补答、单波段和连续发送。重开后检查每个数值的原话和轮次。安装版复查 8 组对话。归档 B 的 456 组参数现在有 62 组相符、387 组拒绝、7 组追问，差异 0。其中按地块统计变化面积但缺波段和阈值的语句由拒绝变为追问，仍不生成结果。 |
| 选择波段前核对网格和层数 | 0.0.190 首批 | tests/test_unknown_pair_band.py 核实不读取像元、不调用单层定标、两张图的原始层数、互斥参数和命令说明。安装版对全图与分区各比对四组有无阈值、正常与错位网格的组合。未选层时不判定该波段的定标是否一致。 |
| 检查点残差数值完整显示 | 0.0.191 首批 | tests/desktop.mjs 用原微小残差样例检查 1366 × 768 窗口。按浏览器实际排版矩形检查两处科学计数及单位、控制点面积与三个点数。保留原始计算和外推距离检查。 |
| 逐行回读导出表的表头与编号 | 0.0.192 首批 | tests/test_archive_csv_header.py 对照归档 B 的 test_formats.py，覆盖动态列名、只能读取一次的记录、共用缓存及漏转义、多转义、替换、截断和缺少文件头标记。安装后以 25 种编号重开项目，逐行读取检查点残差表与分布表，核对 50 个单元格。 |
| 只重填写错的同名点投影编号 | 0.0.193 首批 | tests/test_survey_reentry.py 对照归档 B 的 test_survey_epsg.py。11 处孤立错误核对原句、已声明高程、无预选项、错误补答、再次开启项目和最终来源。复合编号和其他条件不能被局部替换。安装版以归档里 11 条原句补入同一份合成点表，重开后逐次核对参数轮次。 |
| 逐句核对补答前后的计算条件 | 0.0.194 首批 | tests/replay_questions.py 读取固定版本的 test_crs_prompt.py、test_survey_prompt.py 和 test_survey_epsg.py 的语句与预期字段。对照 11 组完整输入、34 组重开后补答和 46 组拒绝。安装后通过本机接口复查相同 91 组，其中 5 组核实全角标点、CSV 点表、面积单位和未覆盖面的要求。只核对当前对话与操作结果，不复用旧方案导入协议。 |
| 输入框跟着两期影像的追问提示 | 0.0.195 首批 | tests/desktop.mjs 覆盖两种续答路径。检查两项未填、还缺波段、还缺地块源坐标系、只核对过指定波段和已经得出结果时的输入提示。待填项不预设数字，计算后恢复修改阈值的提示。 |
| 直接询问两张图能否比较 | 0.0.196 首批 | tests/test_compare_question.py 复核六种提问、错位网格、定标冲突、重开续答和更换输入。安装版通过三种说法各查一组错位和一组对齐数据，重启后再填写阈值和波段，查明其来源并比对变化个数。 |
| 非方形像元的分区回放 | 0.0.197 首批 | tests/test_zonal_six_classes.py 沿用归档 B 的 test_zonal_contract.py 的网格、地块、分类和有效性标志。覆盖六种顺序、四种重叠、八种无效窗口与末列缺失后补算。由两份合成 GeoTIFF 重建六类像元，安装后重开复核四块地与地块外一行。旧版报告行改核对当前中文对话和 zonal_balance.csv。 |
| 微小像元的面积提示 | 0.0.198 首批 | tests/test_grid_rounding.py 和 tests/desktop.mjs 核对极小像元的分类面积。安装后用四种像元尺寸重开 NDVI 和两期影像各四组。面积列保持归档的六位小数口径，桌面区分极小面积和空类，计算记录提示复核方法。 |
| 极低像元占比 | 0.0.199 首批 | tests/test_grid_percentage.py 保留归档的四位小数。安装后核对四个项目的数量、有效性表和六类来源表。桌面以 224 万个像元中仅一个红光无效的情况复测上下界显示。 |
| 同一请求换个说法 | 0.0.200 首批 | tests/test_command_equivalence.py 的 23 组附件操作逐次检查命令序列、实参及返回值，包含归档文件。其余 5 组复用同一版，核对显式编号和当前版对应的完整结果。安装版经本机接口复核 84 次请求的回答、主要数据与项目内版本。相同说法的结果一致仅表明当前实现内部一致。 |
| 小范围影像的地图预览 | 0.0.201 首批 | tests/desktop.mjs 用 2 × 2 栅格和每像元 0.0001 米的分辨率检查地图。原比例尺折算只有 0.17 个屏幕像素宽。复测比例尺、地图画布可见面积和有效性表。安装截图见 fine-raster.png。首次安装桌面回归在 120 秒时超时。原安装包在同一时限下单独重跑全套桌面回归通过，安装包摘要不变。 |
| 相邻测点的地图预览 | 0.0.202 首批 | tests/desktop.mjs 输入经差 0.00001°、纬度 30° 的两点。复测三度带和反算后两点符号的实际横向距离及比例尺单位。安装截图见 neighbour-points.png。未改变坐标数值。 |
| 先看层号，再画植被指数图 | 0.0.203 首批 | tests/test_plain_image_requests.py 先核查层号和是否提前计算。安装版重开后继续 4 个只读问题和 5 个无标注的影像任务，核对版本和 4 像元的平均值。带空间限制、植被覆盖率和要求把无效值替换为零等输入不会直接执行。 |
| 问哪里变了时可以同时给参数 | 0.0.204 首批 | tests/test_plain_pair_inputs.py 用三种开头、四种参数顺序和全图、分区两种范围核对计算值与来源。安装后用前置阈值复核 12 组。限制范围、重复参数或额外筛选要求没有直接生成结果。 |
| 导入时检查原件是否读完整 | 0.0.205 首批 | tests/test_input_lengths.py 覆盖整件与分块读取、错误长度、分块交界及三份文件合用内存的边界。复测归档中的长度组合，旧固定上限和文件角色选择未计入一致。 |
| 厘米级缓冲区的预览 | 0.0.206 首批 | tests/desktop.mjs 核对 1 厘米半径查询的入选地块在地图和结果卡中均有可见面积。安装截图 fine-buffer.png。另测分离水源点、连线和相邻测点。 |
| 检查点偏差的问法和补答 | 0.0.207 首批 | tests/test_plain_survey.py 比对平面四参数拟合、逐点残差、回答与原始基准出处。项目重开后仍能补答，按达标结论、调整点位或删点提出的要求不会被当作一般误差检查。安装后 8 组口语化问答与正式问法逐项对比。 |
| 分区统计的分块检查 | 0.0.208 首批 | tests/test_window_order.py 以 561 个按行排列的窗口检查历史扫描次数，24 种排列分别尝试插入所有与已有区域重叠的矩形。另做 513 × 257 像元本机实验，分成 8,385 块，旧版和本版逐块汇总耗时各为 1.604 秒和 0.148 秒，完整结果摘要一致。仅为分块开销实验，非端到端耗时。 |
| 取消还在读取的附件 | 0.0.209 首批 | tests/desktop.mjs 分别延后原文件的成功和失败，核对新批次、排队中的附件、输入文字、发送状态和地图。原有跨对话接收和连续拖放用例保留。 |
| 补充复跑 27 项历史专业测试 | 0.0.210 首批 | tests/replay_professional.py 将 3 个原计算入口替换为命令注册表调用，使用归档示例的参数，保留原测试体和容差。27 项通过，包括 42,048 个变化像元及 4 个计算窗口。外部 Rasterio 和 Pyogrio 仅用于本机比对。未核实原计划编译流程。 |
| 按光谱用途和产品编号查找层号 | 0.0.211 首批 | tests/test_named_role_pair.py 补充 test_goal_roles.py 中按产品编号请求 NDVI 的场景。23 项检查自动匹配、重开后补答、错误用途及附加限制。安装后核对 12 组。与旧版录入方案处理不同，依 T02.06 在附件标注充分时自动识别实际位置。 |
| 区分多个候选投影和其他数字 | 0.0.212 首批 | tests/test_role_conflicts.py 按归档 test_goal_roles.py 复核 4 种编号角色、6 类连接语、3 项不明确的共同编号及 5 种非投影数值。比较首轮、已有参数和桌面服务回答。安装后 24 组冲突均未生成版本，未给出错误的替换选项。不导入原方案文件。 |
| 定位原数据和计算投影的范围问题 | 0.0.213 首批 | tests/test_vector_extent.py 按归档 test_goal_roles.py 的 4547、4548 声明复查两种方向和两个半径选项。原句仅核对方案，中央经线上的合成要素转入相邻投影带后仍须通过适用范围检查。另以 4547、4526 复查同带换算和三轮引文。16 组安装回放及 4 组原图层入口检查通过。 |
| 更正计算投影后沿用已选半径 | 0.0.214 首批 | tests/test_revise_buffer_extent.py 复查两种距离、三种改投影说法、三个无效补答，以及整句、重复更正和替换附件。安装后 7 组成功续算。仅适用于已分别声明源和计算投影的请求，不跳过任何空间检查。 |
| 定位跨出 Web 墨卡托边界的点或地块 | 0.0.215 首批 | tests/test_web_vector_extent.py 按归档 test_coordinate_extent.py 的解析界限复查正负方向、边界值、超界点、中心在范围内的超界地块、同时越界的两层和历史记录。以 3857 和 32650 分别检查计算和源投影角色，未用 32650 替代归档的 3395 做等价声明。安装后复核 9 组。 |
| 复核两种墨卡托投影下的缓冲区 | 0.0.216 首批 | tests/test_vector_mercator.py 按归档 test_coordinate_extent.py 补查 3857 转 3395 的正负边界、超界点面和日界线两侧的 3832。与本机 PROJ 比较转换坐标。安装后 8 组拒绝和 6 组续算或直接计算符合预期。仅适用于明确指定的矢量请求，未增加测量或栅格投影。另从安装版下载 4 份覆盖面和未覆盖面 GeoPackage，核对坐标系登记和要素数。 |
| 输入框提示待补的缓冲参数 | 0.0.217 首批 | tests/desktop.mjs 用水渠和地块复查源坐标、距离单位、投影超界、继续计算和新对话中的候选投影提示。安装版回归见 correct-buffer-grid.png。 |
| 加快短问题的首次结果检查 | 0.0.218 首批 | tests/desktop.mjs 在真实提交后模拟一次忙碌状态和一次读取失败，记录三次定时参数从 130、130、260 变为 32、130、260 毫秒，核实只提交一次，仍能读回首版。测的是调度间隔，不代表计算用时。 |
| 核对矢量文件的墨卡托编号 | 0.0.219 首批 | tests/test_mercator_inputs.py 复查两种计算投影、点表列声明、整表声明、SHP 投影文件和 GeoPackage 地块组合。复查冲突数据的行列号及跨层检查。两条命令行复算通过，安装版 6 组均保留原地块编号，缩小半径后续算为第二版。 |
| 核实缓冲区坐标系的依据 | 0.0.220 首批 | tests/test_buffer_role_evidence.py 对照归档 test_source_records.py 的同值不同依据要求，验证两处投影、共用投影、四位数距离、角色互换、编号被截断与已确认的单编号补答。已通过安装版复查两组声明和修改后的来源。当前保留用户原句和轮次，未还原旧版置信度标签。 |
| 复查平面测量投影的填写依据 | 0.0.221 首批 | tests/test_planar_code_evidence.py 核对高程年份、单位、编号前缀、完整原句与重开后的单编号补答。安装后再核对三组原句和全部版本记录。 |
| 核对分区统计中地块坐标系的原话 | 0.0.222 首批 | tests/test_parcel_code_evidence.py 覆盖同值误引、地块和影像角色、编号前缀及重开后修改。安装后整句与单独补答各复查两版。 |
| 重开项目时复查地块坐标 | 0.0.223 首批 | 按归档 test_coordinate_extent.py 的边界和无坐标系附件复查。tests/test_extent_recheck.py 在覆盖面及第二次计算中模拟规则变化，原版保留，复核恢复后压缩包内容相同。安装后重开核对四个包。旧系统缓存命中及下载行为未照搬。 |
| 用键盘核对地图图层 | 0.0.224 首批 | tests/desktop.mjs 在分屏和放大两种状态下核对键盘焦点、图层开关和图例，保留探索提示。 |
| 预检时核实两种投影 | 0.0.225 首批 | tests/test_vector_preflight_roles.py 复核归档边界、不同投影、无声明附件和跨日界线输入，三种说法均走 data.check。安装后核对两侧点和面的八组正反例。 |
| 一起核对点表和地块的投影 | 0.0.226 首批 | tests/test_preflight_sources.py 复核混合输入、原始行声明、图层编号、命令行及测量表误用。安装后以四组混合输入和一组重开接续核对检查结果。 |
| 并排查看两组坐标范围 | 0.0.227 首批 | tests/desktop.mjs 拖入经度 114、纬度 30 的单点，核对 EPSG:4490 和 EPSG:4547 两列及 720 像素窄窗。目标范围不符时不展示第二套范围。 |
| 复查单景影像的波段记录 | 0.0.228 首批 | tests/test_band_evidence.py 核对角色互换、只引半个编号、产品声明以及补答。安装后对三种原话重开并改名，再核对原始及新版本。 |
| 对照文件与输入的坐标系 | 0.0.229 首批 | tests/test_layer_reference_messages.py 核对 GeoJSON、GeoPackage 与点表的声明冲突，保留原始范围。安装后重试两个文件和单独的地块图层。 |
| 接着更正预检条件 | 0.0.230 首批 | tests/test_preflight_revision.py 核对两种角色、错误补答、重开后续查与新附件隔离。安装后分别重开两个对话修改编号。 |
| 在输入框提示继续预检 | 0.0.231 首批 | tests/desktop.mjs 先读经纬度点，再指定不合适的投影并更正，核对未产生地图版本，替换附件及取消时提示随之变化。 |
| 预检进行中连续补答 | 0.0.232 首批 | tests/test_preflight_steering.py 用锁固定任务交错顺序，核对检查类型、原文件、坐标范围和未创建版本。 |
| 同一图层有多处问题 | 0.0.233 首批 | tests/test_combined_inspection.py 核对一层三类问题，保留冲突位置且不回显原始编号。重开后更正投影并复核余下两项。 |
| 逐地块复核覆盖面积 | 0.0.234 首批 | tests/test_area_balance_request.py 对照 test_buffer_balance.py 的 GOAL 与两种等价请求，按 256 边形独立求并集面积，再核对重开、半径修改和撤销。 |
| 缓冲区明细对齐原地块 | 0.0.235 首批 | tests/replay_balance.py 复跑 test_buffer_balance.py 的七个原案例及一项改写的样例下载。原内环用例发现顺序不同。修正后八项通过。tests/test_buffer_input_order.py 核对两个版本、东西侧筛选和撤销。 |
| 在表里分清相接和有间隔的地块 | 0.0.236 首批 | tests/desktop.mjs 检查两块地按源顺序出现，最近距离分别显示 0.00390625 米和 0.00 米。 |
| 区分未覆盖面积和未覆盖面图层 | 0.0.237 首批 | tests/test_uncovered_requests.py 复核 test_uncovered.py 的三种问法、普通统计和 11 种不支持的要求，另测三组额外限制，重开后逐份核对压缩包和面积。 |
| 说明未覆盖面为空的原因 | 0.0.238 首批 | tests/replay_difference.py 按固定摘要保留 test_uncovered.py 的三个原函数，17 项通过。核对米制差集、覆盖与差集拼合、字段和格式拒绝。另测筛选为空，避免误报全部覆盖。 |
| 重导覆盖面时核对编号 | 0.0.239 首批 | tests/test_coverage_reimport.py 复核 test_identifier_delivery.py 的覆盖面重导场景。四组编号、两种距离顺序，比较 GeoPackage 原号、CSV 转义及重开后两次下载的明细。 |
| 按有效性分区统计两期影像 | 0.0.240 首批 | tests/test_global_validity_request.py 复现 test_zonal.py 的全图有效性请求，按三种说法和两种参数位置核对四类像元。改阈值后分类不变。另测六种多余条件。 |
| 直接查看两期有效性分布 | 0.0.241 首批 | tests/test_validity_summary.py 使用两种网格核实四类像元、变化面积和阈值来源。检查错误补答、重开、核对与连续修改。 |
| 核对缓冲区围绕哪一层计算 | 0.0.242 首批 | tests/test_buffer_site_labels.py 覆盖 test_revision_checkpoints.py 的医院请求及两种等价说法，核对医院等六种图层名冲突、无类型名称及来源。 |
| 用产品编号表达红光和近红外 | 0.0.243 首批 | tests/test_product_band_words.py 核对三种说法、四组标签和五类冲突。重开后补答，复核命名原话及层号来源。 |
| 只补一个波段 | 0.0.244 首批 | tests/test_partial_band_requests.py 复核 test_ndvi.py 的十一组缺波段语句，包含数字在角色之前、全角层号及单独列出未指定的用途。用各层常量独立核对均值。 |
| 核对影像层号的写法 | 0.0.245 首批 | tests/test_band_input_errors.py 检查五个命令的六个层号入口，覆盖负数、零、布尔值、小数和字符串。沿用 params 错误码，保留波段相关的具体原因。 |
| 用独立读出器核对单景指数 | 0.0.246 首批 | tests/replay_index.py 核实两份归档摘要并通过当前 rs.ndvi 执行原用例。保留 11 个完整测试函数的 22 项及另一个函数的 8 组数值核对。未复跑该函数依赖旧 Store 的部分，不能据此认定旧清单、缓存与报告等价。 |
| 核对重开项目后的指数均值 | 0.0.247 首批 | 以归档 B 的四组像元位置和两种波段顺序构造合成影像。核对当前项目中均值严格等于正负 1/96 对应的双精度数，两个越界像元保持原值。撤销重做后核实原版下载的 CSV 和栅格及压缩包字节。 |
| 填错波段后可继续补答 | 0.0.248 首批 | test_ndvi_refusal.py 以双波段影像核对归档 B 的 22 条不支持的请求，避免误算、建议距离或丢失附件。重开后明确填写两个层号才计算。另测四种错误补答，已确认的红光来源保留。层号按文件的实际层数核验。 |
| 在计算前检查波段定标 | 0.0.249 首批 | tests/test_ndvi_inspection.py 核对归档 B 的零缩放、单位不同、长单位仅末位不同三类合成影像。自动与手填层号都能在读取像元前发现问题。另测未选层号、独立偏移、投影缺失和空层。 |
| 查看影像里的定标参数 | 0.0.250 首批 | tests/desktop.mjs 覆盖明确单位与系数、按 B04 和 B08 查询时缺少声明、无标签影像三种输入。截图 band-calibration.png。未增加操作控件。 |
| 更严格地比较两个波段的单位 | 0.0.251 首批 | tests/test_ndvi_units.py 核对单位的空格、制表符、换行、不换行空格及大小写。对照 Rasterio 读取同一批合成 TIFF 的十组单位，修复原来全量 strip 合并不同单位的问题。已通过五种相同单位的统计包复核。 |
| 识别有问题的变化阈值 | 0.0.252 首批 | tests/test_threshold_input.py 核对两期比较和分区统计，包括原有阈值范围两端外的相邻数值、布尔值、无穷值、非数和遗漏。校验命令行整批拒绝时不会读取输入文件。 |
| 逐像元核对两期变化 | 0.0.253 首批 | 经固定摘要复跑 test_change_contract.py 全部 5 个函数的 12 项。11 项通过 rs.change 比较阈值相邻的浮点数、正负定标、顺序、无效像元和溢出。1 项直接核对负计数拒绝。另查有效数、分项长度不一致。 |
| 核对变化分类表最后一位小数 | 0.0.254 首批 | 归档 B 的 raster.class_rows 使用 NumPy 计数计算三项有效分类面积，无效计数为 Python 整数。实测 192 组边界及相邻浮点数，原先统一舍入会令 768 行中的 101 行偏离归档。修复后逐行一致。test_change_class_areas.py 另向 CSV 注入末位错误，回读拒绝。 |
| 在地图旁边核对地块编号和面积 | 0.0.255 首批 | 桌面验证 1366×768 窗口的地块表可同时显示五列短内容。300 行虚拟列表横向滚动时固定首列，滚到超长编号后允许整行滚动。见 parcel-columns.png、parcel-headings.png。 |
| 核实波段的实际顺序和依据 | 0.0.256 首批 | 固定摘要后，原 test_band_guide.py 的 7 个完整函数展开 29 项，2 个函数另取 12 组判读断言。核实归档生成的 Rasterio 影像在 rs.bands、rs.ndvi 的实际输出。未复跑旧存储和计划报告。 开发版首次退出测试停滞，原测试和安装验证分别重跑。 |
| 核实地块和全图的有效像元 | 0.0.257 首批 | 复跑归档 B 的 test_raster_validity.py 中 5 个函数。保留原始输入、有效性占比、变化面积与变化率断言，独立读取分类和差值栅格。另在局部地块验证地块统计不受全图总数替换。未复跑依赖旧存储与交付的两项。 |
| 复核逐个检查点的平面误差 | 0.0.258 首批 | test_survey_radial.py 核对复数标量模长、整列统计量及早期版本导出。对照归档 B 的 analyze_points，在 68 组控制网的 1068 个检查点中修正 409 个模长末位差异，最大差 8.89×10⁻¹⁶ 米以内。统计量不改，原始点位不动。 |
| 核对 68 组控制网 | 0.0.259 首批 | tests/replay_plane.py 核对固定摘要的 group_items、_coordinate_arrays、_distribution 和 analyze_points，在当前对话中执行四参数后由 survey.archive 导出。68 组的两组原点、拟合参数、凸包、误差、外推及导出数值均一致。最大组含 1008 个控制点与 504 个检查点。不比较旧版存储、投影预检及字节编码。 |
| 在读像元前核对两期影像和地块 | 0.0.260 首批 | test_zonal_inspection.py 检查 3 类地块的预检、原始附件摘要及拒绝原因。GeoPackage 有多列标识时通过 CLI 提供图层及编号字段。只核对指定波段的文件头与地块几何，不读取像元，不生成计算版本。 |
| 预检地块后继续算变化 | 0.0.261 首批 | test_zonal_preflight_chat.py 覆盖三种预检说法、补错后更正、撤销重做及更换影像。网格预检可在重开后补答波段和阈值。另核对按 PRJ 和 GeoPackage 解析的源投影及图层编号补答。 |
| 地块缺投影时接着答 | 0.0.262 首批 | test_inspection_source.py 覆盖原表缺声明、输入投影冲突、分开的数字及并列编号。即使多次更正也从原句取得波段来源，补答投影后只返回预检结果。另测换图和缺少地块，避免按全图计算。 |
| 在对话中完成联合预检和地图核对 | 0.0.263 首批 | tests/desktop.mjs 联合拖入两期 TIFF 和 3 块地，核对地块投影提示，预检时无版本，补阈值后联动右侧地图、图例和 3 行分区明细。截图 parcel-preflight、parcel-after-preflight。 |
| 复查地块源投影 | 0.0.264 首批 | test_parcel_reference_warning.py 查验原始地块无投影记录时的说明，核对文件记录冲突的两组编号，先提示地块投影，再提示缺少单位、波段描述不同。按用户声明计算与同一文件明确记录坐标系的统计结果一致。 |
| 用同一组影像核对两种流程 | 0.0.265 首批 | 核对归档 B 中两份算法文件和一份生成器的摘要，按原函数得到的结果检查预检及计算。46 组覆盖原点、波段、比例、偏移、单位、描述、地块、阈值相等。用实际新命令核对输入摘要和变化面积。描述只核对有无和一致性，未运行旧版计划、确认、存储及投影规划。 |
| 解释地块变化面积为何留空 | 0.0.266 首批 | test_zonal_observations.py 按归档 test_zonal.py 的覆盖情况检查 4 类原因和部分覆盖提示。只有一种原因时在对话中直接说明，多种原因在计算过程中按原因计数。变化面积、分母及全图统计不变。 |
| 核对地块统计与导出表 | 0.0.267 首批 | 复跑归档 B 的 test_zonal.py 中 10 个完整函数。保留分类、统计和几何覆盖断言。独立读取 6 个窗口拼接的分类栅格。另按 2000 个地块逐行核对分类影像切片和 2001 行总表，包括没有有效观测的 31 个地块。总表使用 zonal_balance.csv。本次不含旧版报表和工艺版本号。 |
| 识别点位缓冲的口头说法 | 0.0.268 首批 | test_site_buffer_lookup.py 复测 7 类点位各 3 句。对比参数、点位、覆盖面积、逐地块结果和回答。条件超出范围、附件对象不符、数字被空格分开或混合多个对象时不计算。 |
| 用对话逐项核实迁移入口 | 0.0.269 首批 | tests/test_inventory_dialogues.py 在生成合成输入并准备好已有项目后，逐句新建观察记录。23 组 69 轮分别核对命令成功和进入目标模块，包含 CSV、指定坐标列、修改半径。其余 4 条是测试、基准、样例及命令说明，另用 tools/check_inventory_calls.py 原有用例核对 47 条。此项不替代数值比较或外行试用。首次开发版桌面测试在保留记录场景后等待退出，已结束该测试的 Electron 进程。首次退出不计通过。在相同源码的隔离目录完整重跑通过，另在安装后验证通过。 |
| 点表数字原文与转码摘要 | 0.0.270 首批 | `tests/test_point_digests.py` 共 19 项。保留前导零、引号及科学记数法，按归档三列文本复核。重开时重算，旧版本仅按原有字段检查。 |
| 从地图对话查看点表摘要 | 0.0.271 首批 | `tests/desktop.mjs` 拖入带额外字段的学校点位和地块，选列后计算，复核 81、78 和 25 字节对应的三条摘要。额外列不展示内容。首次安装桌面回归在 120 秒时超时。原安装包在同一时限下单独重跑全套桌面回归通过，安装包摘要不变。 |
| 先提醒点表中超出范围的坐标 | 0.0.272 首批 | `tests/test_site_reader_limits.py` 25 项。普通点表来自归档 B site_columns.read_points。摘要、预检和缓冲入口均在缺坐标系时报告越界行列。边界仅通过点表解析，还须核实坐标系。 `tests/test_backend_shutdown.py` 在独立项目中启动真实服务，分别保持写端打开并发出结束通知、直接关闭父进程的管道。核对两种情况下服务的退出状态。另在独立测试目录做 6 轮保留设置、清理合成记录、关闭、重开和再关闭，12 次进程退出码均为 0。 |
| 用相同输入复核点表的列选择和错误提示 | 0.0.273 首批 | 用 `tests/replay_point_table.py` 在归档 B 比较三个已核对摘要的读表和编号模块。有效输入 4 种编码 × 3 种换行 × 24 种列序，核对点数、范围、额外列数和文本摘要。48 组错误表核对错误总量及前 8 行的行列位置。另附 `tests/test_point_replay.py` 检查源不符或参考值改变时可检测出差异。 |
| 登记信息缺失时仍可核对用户指定的投影 | 0.0.274 首批 | `tests/test_incomplete_registry.py` 覆盖机构、名称、编号、停用状态、适用区、空记录及查询无结果。`tests/test_projection_registry.py` 另核实 141 条有效投影带、重复登记和错配。 |
| 核对投影建议所用的范围 | 0.0.275 首批 | 归档 B 的 test_projection_guide.py 逐项检查源、范围、候选编号与标签、半径、分带、损坏登记、异常外接框与恢复。检查七个完整函数及第八个函数的分带部分，未复跑旧计划审批。 |
| 集中核对迁移结果 | 0.0.276 首批 | `tools/replay_migration.py` 在同一套隔离源码上核实 16 项带归档的工具、迁移清单入口和多说法对话。每组在独立进程和独立临时目录内运行，18 组均返回 0。`tests/test_migration_runner.py` 复测入口覆盖、非零返回、启动失败和进程隔离。只覆盖列出的复核范围。 |
| 核对失败时避免误报重叠 | 0.0.277 首批 | `tests/test_overlap_read_failure.py` 人为中断空间索引构建、候选查询及内部相交关系判断。三种输入共 9 项，另有查询顺序反转检查。用当前相交关系函数替代归档面积求交故障点。安装后的服务另核对两组重叠顺序。 |
| 复核 Windows 桌面重开和退出 | 0.0.278 首批 | `tests/desktop-exit.test.mjs` 复核等待退出和异常路径。`tests/desktop.mjs` 在五次退出完成后再写通过凭据，开发版和安装版均核对，保留原有界面检查。该记录帮助定位前一次停滞，未认定原因。 |
| 核对相邻地块的边界 | 0.0.279 首批 | 归档 B 的 test_vector_inspection.py 两组参数取出 7 个矩形，调用旧 parcel_geometry.check_overlap 和现 data.parcel_check 比较相同几何。共边、共点和 4 组重叠一致。原始输入 10−5e-10 在坐标偏移后交叠约 5.24e-9 平方米，旧版采用 vector.OVERLAP_TOLERANCE_M2 放行，当前版本要求核对。`tests/test_parcel_contact.py` 另查相邻浮点数、间隙、更正后首次出版本。TODO-EXPERT，旧版数值尚无业务依据。 |
| 定位缺少位置的要素 | 0.0.280 首批 | `tests/test_geojson_geometry_fields.py` 10 组对照，核实输入未改写且没有部分结果。安装后用四种损坏的地块附件核对第 2 个要素位置和提示隐私。 |
| 逐项复核地块几何与重叠判断 | 0.0.281 首批 | `tests/replay_vector_geometry.py` 取归档 B 七组参数及原面积判别函数，与地块预检和实际计算比对。第 3 组相交 5.238689482212067e-9 平方米，归档放行，当前拦截。另按原参数检查 14 种几何错误。汇总工具加 `--require-contact-parity` 后仅此组失败，见待确认事项 7。 |
| 选择编码后保留文字差异提示 | 0.0.282 首批 | `tests/test_csv_reading_notice.py` 16 项，覆盖预检、缓冲、四参数、签名冲突和跨进程重开前后的续改。安装后选中文点号再重开修改半径，两次核对实际编码和提示。 |
| 核对同名点表文字 | 0.0.283 首批 | `tests/test_pair_reading.py` 24 组编码、换行与拟合方法组合，4 项原版本记录受损和一次旧项目回读。安装后通过服务提交 GB18030 表，重开后改名和查看两版来源。 |
| 在桌面核对同名点表 | 0.0.284 首批 | `tests/desktop.mjs` 使用带签名的同名点表拟合四参数，查看来源，核对两项摘要、字节数及明细宽度。桌面证据 `pair-sources`。 |
| 复查点表的 100 种读取情况 | 0.0.285 首批 | `tests/replay_point_table.py` 新增 72 组转码及歧义提示、6 组 GBK 无法转码、6 组重复控制点和 16 组损坏输入。对照同名点表解算与预检。不复用旧版缓存。 |
| 让复核脚本独立运行 | 0.0.286 首批 | `tests/test_replay_isolation.py` 验证外部筛选、同级配置、优化标志、成功与失败状态和临时目录清理。`tools/replay_migration.py` 19 组实际重跑，点表 436 项。 |
| 说明点表为什么读不出来 | 0.0.287 首批 | `tests/test_csv_encoding_diagnosis.py` 在摘要、数据检查、四参数和对话中核实 17 类输入、拒绝后保留结果和重新导入副本。归档点表重跑 436 项。安装后用转换命令复核 17 组拒绝原因。 |
| 复核地理数据库图层目录 | 0.0.288 首批 | `tests/replay_geopackage.py` 对照 5 个原测试函数，参数展开后 16 项。含混合图层和 12 种登记错误。独立测试验证摘要异常及只读命令。旧 HTTP 服务未复跑。 |
| 核对选定图层与实际地块 | 0.0.289 首批 | `tests/replay_geopackage.py` 共 38 项。原版含引号字段、错误投影、主键顺序、大小端几何和超 10 万个顶点的同形矩形。密集边界与稀疏边界的面积分别按相同输入逐行和原分区算法比较。 |
| 地块图层损坏后可以直接换层 | 0.0.290 首批 | `tests/test_gpkg_layer_retry.py` 两层、三层地理数据库，含多次选择、重复字段、重开继续和输入指纹。安装后经服务先选错编号，再连续发现两层几何损坏，最后用用户指定图层计算第 1 版。 |
| 按当前缺项提示图层名或编号字段名 | 0.0.291 首批 | `tests/desktop.mjs` 测试损坏图层不生成部分结果，显示原行号，换层后用原半径和公顷显示。复核 `gpkg-layer-retry` 截图和导出编号。 |
| 核对测绘点对表读数 | 0.0.292 首批 | 使用 `tests/replay_survey_table.py` 对照原点对读取器，192 组逐行核对分组、编号与六个分量，96 组各 12 个错误，逐项核对总数和前八组行列。共用读取代码后复跑普通点表 436 项。显式声明 UTF-8 和 X 为东，旧窗口条数限制不带入。 |
| 核对测绘点对表的角色列 | 0.0.293 首批 | `tests/test_pair_role_fields.py` 用两种表头、倒序和正常列序核对摘要、检查和四参数解算。`tests/replay_survey_table.py` 新增 32 组六行错误，每行分别与归档 B 的字段和物理列序相符。用上一版另存 4 份项目，核对检查包的 SHA-256 全部未变。只有三份带空白的旧记录提示按原方式复核。 |
| 用原始控制网复核检查包 | 0.0.294 首批 | `tests/replay_plane.py` 从归档 B 核实四个源文件摘要，复跑解算及 `survey_review.verify`。按原选择顺序核对输入、控制范围及导出表。核实 68 组正常结果和 68 组末行变动。原控制点和检查点的展示上限仅用于临时对照，新版本保留完整行。 |
| 区分每项迁移复查的依据 | 0.0.295 首批 | `tools/replay_migration.py` 常规模式 21 组通过。`--require-contact-parity` 复跑 21 组，一组按预期返回 1。47 行中只有地块几何所列检查未通过。当前检查不证明数值等同，待决定事项 5、6、7 保留。 |
| 按每份附件实际读出的字节数核对 | 0.0.296 首批 | `tests/replay_inputs.py` 核对原读入器及测试文件的固定摘要。512 组三件套、262 种长度、8 种错误编码、3 种解码长度不符。旧限制只在独立复查中应用。文件角色和本机读入途径按当前命令判断。 |
| 地图对比显示实际的两个版本 | 0.0.297 首批 | `tests/desktop.mjs` 在窄窗口核对第 1、2 版，分支核对第 3、5 版，检查 0%、1%、50%、100% 对应的改前与改后显示比例。独立运行 130 张截图，5 次退出成功。 |
| 逐份核对四参数导出文件 | 0.0.298 首批 | `tests/replay_plane.py` 用固定归档中的 `_survey` 检查函数、编号转义和序列化规则核对三份文件。新表头的原始列名声明按合成输入补入期望记录。第二个残差点的编号单独加后缀，68 份对照输入均未通过原检查。 |
| 一并复查坐标、对话和点表样例 | 0.0.299 首批 | `tests/replay_pinned_samples.py` 对五个原始文件分别验证 SHA-256，使用临时目录重放。三份项目分别为 1、12、150 条对话。另测摘要错误、结果缺漏、类型计数错位、原文改变及清理。样例及结果留在本机。 |
| 核对相同数值的不同来源 | 0.0.300 首批 | `tests/replay_parameter_records.py` 逐项核对数值和类型。共享投影与分别指定的同一投影保留不同的原话。给出距离和委托选择的记录重开后再修改为 12.5 米，保留此前版本。旧模板直接采用 300 米的情形当前先追问。 |
| 核对五类方案打包的文件 | 0.0.301 首批 | `tests/replay_template_exports.py` 固定归档模板摘要。按参数用途映射输入，前后期顺序保持一致。五个检查包均能读回且没有空文件，另核对 `zonal_balance.csv`。不将原方案的预设值和限制写入产品。 |
| 压缩包逐段读回 | 0.0.302 首批 | test_bundle_readback.py 检查 2 MiB 加 1 字节的末尾、空包、空文件、读回失败和重复生成。仅改写读回过程，保留原 ZIP 次序和内容。两期变化有独立复核。 |
| 用归档检查复核五类任务导出 | 0.0.303 首批 | `tests/replay_export_review.py` 读取固定摘要的归档函数。用合成输入执行 5 个实际任务。对照每项长度和摘要，临时补齐旧检查所需方案、清单和说明。复核成功后逐项改变尾字节、截短、置空、移除，另检查每包多放一项，全部检出。 |
| 接着说“再撤销” | 0.0.304 首批 | test_undo_phrases.py 在两种初始单位下复开项目，逐步核对半径、单位、结果、原导出及版本来源。带附件提出六种撤销或重做要求都保留原版本和重做路径，复合或否定要求不执行。 |
| 按归档场景对照版本回退 | 0.0.305 首批 | `tests/replay_checkpoint_history.py` 直接检查归档表达式和当前解析。按归档用例复查两条独立记录、两组距离和单位修改、导出与回退，以及 12 个拒绝样例。已有面积单位重复要求一项仍待决定。47 条核对依据均可定位，不能由此推断全部旧行为一致。 |
| 试用记录核对截图来源 | 0.0.306 首批 | tests/desktop.mjs 记录实际截图摘要，重读后比对。tools/checkpoint.py 的 installed_page 要求清单精确匹配，逐图复核 PNG 标记和摘要。test_screenshot_receipts.py 覆盖缺项、旧图、重名和窗口记录缺失。 |
| 按版本留存本机试用记录 | 0.0.307 首批 | `tools/checkpoint.py` 的 preserve_review 核实安装包摘要和本轮截图。test_installed_review.py 连续保存两次并改动原截图，复查旧页面，另测安装包缺失和被替换等情况。 |
| 核实地块编号的选取 | 0.0.308 首批 | `tests/replay_parcel_identifiers.py` 核实固定归档内容后读取原编号规则，比较缓冲表和分区行的编号及无效输入拒绝。两类计算各 12 组。仅含“编号”或 name 的 4 组中，当前使用该字段，归档按顺序编号或拒绝。 |
| 单独查看未决的迁移差异 | 0.0.309 首批 | `tests/test_migration_decisions.py` 覆盖正常、执行失败、依据缺失和未决清单。独立复查返回码区分默认流程和无待决定事项的要求，不能据默认通过判定历史行为一致。 |
| 让安装版复跑归档对话 | 0.0.310 首批 | `test_installed_benchmark.py` 检查本机地址、隔离环境、拒绝无效输入和错误放行。用 0.0.298 本机安装目录试跑固定 150 组，完成 120，按预期拦截 30。命中标注参数 334 项，另核对引用 26 项。未把合成回放当成实测精度依据。 |
| 在试用记录中查看安装版对话评测 | 0.0.311 首批 | test_trial_scores.py 检查安装摘要、拦截和完成合计、参数和来源、异常行与不可写入页面的额外字段。评测数字只取当前记录，缺项不作为成功展示。 |
| 和前一次试用对照 | 0.0.312 首批 | test_review_comparison.py 检查同题同范围比较、版本次序、来源不符及精简记录的重开。拒绝旧安装包缺失或被替换、截图变化、题目不同及多余私有字段。首次复查过早载入下一版评测字段，原检查拒绝合并。改用本版工具和相同安装包，重新安装并运行桌面、对话、对照及启动检查通过。未改评测规则。 |
| 安装版试用耗时 | 0.0.313 首批 | test_trial_timing.py 用可核实的时刻检查每类任务的总耗时及早期记录兼容。拒绝未知类别、非法数值和多余字段。实跑归档组只用合成附件，不保存题目原文。 |
| 一页试用记录 | 0.0.314 首批 | test_trial_brief.py 检查说明、未决事项的顺序及不带评测时的页面。独立预览用本机验收截图和合成评测记录检查五张封面，Electron 的 A4 打印检查为一页，窄窗口无横向溢出。 |
| 重开时检查结果是否仍与保存记录一致 | 0.0.315 首批 | test_live_version.py 检查版本缺失、统计被改、批次错配、保留字段冲突、错误对比及回退。桌面用受控响应检查地图和提示，另在安装版用合成项目改写半径验证拦截、撤销及拒绝重做。 |
| 拦住损坏的项目记录 | 0.0.316 首批 | test_project_json.py 检查非有限数、指数溢出、孤立代理码和包含异常字段名的对象。用有效的扩展字符、最大有限浮点值和正非正规数复核正常项目。安装验证使用临时项目，不写入真实记录。 |
| 保存结果前再核对项目记录 | 0.0.317 首批 | 按归档 test_run_store.py 的漏写、错写及回滚场景编写 test_project_commit.py。12 种临时写入异常和 1 项对话失败提示，核实项目中已保存内容和重做队列原样保留，继续修改可成功保存。首次安装复查在第四个窗口关闭后未记录进程退出，120 秒超时。清理核实过路径和启动时间的隔离测试进程后，原安装包、原测试和原时限复测通过。另见桌面退出诊断，原因尚未确认。 |
| 读回本次保存的附件 | 0.0.318 首批 | test_input_commit.py 模拟漏写、记录缺失、类型错配、示例标记变化及末尾文字变化等 10 项故障。用三种数据库编码复查中文和扩展字符。原文件的来源判断独立进行。 |
| 保存前复核图层 | 0.0.319 首批 | test_commit_layers.py 用缓冲未覆盖面、植被指数、两期变化三种输出，分别检查截短、缺失、索引变化、空文件、末尾追加和错误的存储类型。18 项均核实拒绝、回退、重做及恢复写入。 |
| 同时核对版本和重做顺序 | 0.0.320 首批 | test_redo_commit.py 在临时项目中模拟 9 种漏写、漏删、增加或替换版本的情形。核对事务回退后项目记录不变、下一步重做顺序正确。 |
| 下载前检查对应版本 | 0.0.321 首批 | test_layer_delivery.py 检查三类结果的损坏 JSON、重复键、错误摘要、文件缺失、文本代替二进制及错误的文件引用。18 项均验证拒绝受损下载、保留其他对话并区分不存在的版本。 |
| 复核历史版本与写入异常 | 0.0.322 首批 | tests/replay_stored_versions.py 校验固定测试文件的摘要并读取参数，纳入 tests/replay_export_review.py。按现有项目结构核实 15 项版本、来源、内容错配和 4 种写入故障，验证受损记录不变及写入后回退。适用范围见 test-matrix.md。 |
| 下载前复查附件和命令 | 0.0.323 首批 | test_download_sources.py 在三类任务分别检查原件缺失、来源变动、来源缺失、无效结构、改名和命令错配。复跑 15 项错配和 4 项写入故障，来源损坏时也检查下载拒绝。另用安装版对照原批次、独立批次和不存在的版本。 |
| 对话保存失败 | 0.0.324 首批 | test_unsaved_chat.py 用临时项目模拟最后写入被忽略、重做顺序被改和写入被中止，检查回执、提示、另一窗口和重试。安装版额外核对两种失败与一次恢复。 |
| 找回尚未保存的输入 | 0.0.325 首批 | test_unsaved_correction.py 在回滚后恢复写入，再发带原回执的修改，核对旧版不变，手动重试可以保存。桌面测试用延迟响应模拟回滚，核对草稿切换、附件和重试后的地图。 |
| 投影适用范围 | 0.0.326 首批 | tests/replay_registered.py 读取原投影反算和矢量范围检查，加入 replay_projection_guide.py，合计 223 项。187 个范围内、187 个范围外及 10 个边界或日界线对照点判断一致。另 2 个 EPSG:3832 异常东坐标处理不同，保留当前检查，见第 8 项。 |
| 墨卡托图层预检 | 0.0.327 首批 | test_pacific_extent.py 核对点和面的提示、目标投影不适用、改传及撤销。保持原有判定，另由安装版分别核对两侧越界东坐标及正负 179° 的正常点。 |
| 迁移待复核 | 0.0.328 首批 | 试用说明、复核表和任务状态一并更新。五组对话十二张截图由安装测试复查，试用页单列 EPSG:3832 处理差异。已核对的功能范围见 evidence.md。状态为 review，未标记为完成。 |
| 窗口与主进程退出 | 0.0.329 首批 | tests/desktop-exit.mjs 在原有进程退出判断之外，记录 Electron 的退出阶段。连接重置不代表进程已退出。仅测试监听，未改变正式程序的关闭路径。 |
| 安装版退出复查 | 0.0.330 首批 | tests/backend-exit.mjs 使用系统进程句柄识别启动器、实际桌面程序和本机服务，要求两者正常退出。tests/test_installed_backend.py 复核顺序、数量和类型。保留原安装验证 120 秒时限。该检查只覆盖 Windows 安装复查。 |
| 重开与撤销复查 | 0.0.331 首批 | tests/reopen-windows.mjs 连续启动同一安装版，依次运行示例、改半径、撤销及重做。tools/reopen_check.py 对照示例原件摘要，复核版本、上一版地块数、现有地块数、服务退出及画面摘要。 |
| 逐层检查投影范围 | 0.0.332 首批 | tests/test_crs_scope.py 核对设置次数、第二层越界、嵌套调用及下一次执行。两层位置检查、缓冲区、两期变化、分区、植被指数各 35 次的独立对照中，命令返回摘要与 0.0.331 一致。 |
| 多波段影像处理 | 0.0.333 首批 | tests/test_raster_channels.py 核对 7 层影像两种排布、图块与条带、边缘、掩膜、未选波段损坏及 PNG。8 波段两期变化在两轮本机试验中每轮各 35 次，改动前中位 10.70、11.25 毫秒，改动后 9.38、9.42 毫秒，输入及结果摘要一致。 |
| 地块与影像用时复测 | 0.0.334 首批 | tests/time_commands.py 对照七组输入及完整返回内容，拒绝执行失败、结果改变或缺题。两版各五轮合成对话，明细见 [试验报告](../tasks/T29-report.md)。 |
| 无数据值声明检查 | 0.0.335 首批 | tests/test_raster_nodata.py 在合成四像元影像中复现坏标记排除零值，覆盖整数、浮点、超出范围、重复声明、识别和变化分析。合法的零值声明仍参与缺失处理，未改原件。 |
| 重复定位信息 | 0.0.336 首批 | tests/test_raster_duplicates.py 覆盖重复的像元大小、定位点、坐标系和方向。两期检查指出具体时段，保留独立波段信息。单份标记核对零值的变化与 100 平方米面积。 |
| 修正影像后继续比较 | 0.0.337 首批 | tests/test_raster_replacement.py 和桌面复测核对拒绝提示、换图和合法零值。安装版复查在两次重开后对照版本、撤销重做及每版下载。 |
| 核对历史影像 | 0.0.338 首批 | tests/test_historical_rasters.py 与 test_historical_review.py 覆盖分支、定位与无数据值。独立读取 0.0.334 创建的四份对话，三份按错误所在位置标记，一份无需处理。 |
| 历史影像复核提示 | 0.0.339 首批 | tests/test_raster_audit_chat.py 对照有问题的早期版本、修正后的新版、重开、撤销重做与无异常的对话。 |
| 复查以前的影像 | 0.0.340 首批 | tests/test_raster_history_files.py 对照原始下载和再计算的文件，复核时按批次读影像头。桌面检查更正前后两次提示，独立回放由 0.0.334 生成的临时项目。 |
| 继续修改地图 | 0.0.341 首批 | tests/test_revision_hints.py 在查看来源后修改参数并核对引用消息，tests/desktop.mjs 检查四类地图的输入提示。 |
| 更换附件的提示 | 0.0.342 首批 | tests/test_fresh_image_hints.py 用单波段和双波段资料替换待确认的两期影像，桌面测试核对新附件提示和移除后的输入框。 |
| 跟随投影状态提示 | 0.0.343 首批 | tests/test_followup_prefix.py 核对两类分带、前后带号、原件、重开与撤销重做。桌面复查六度带切换前后的建议。 |
| 整数精度 | 0.0.344 首批 | tests/test_integer_raster.py 以整数差和单格面积为依据，复查变化、分区、检查、无数据值和导出的差值。核对限于整数像元读入。 |
| 影像期次和有效值 | 0.0.345 首批 | tests/test_integer_periods.py 核对反向添加顺序、分区、两种存储顺序和独立遮罩，逐像元检查植被指数。 |
| 大整数影像重交 | 0.0.346 首批 | tests/test_integer_resubmit.py 与 tests/desktop.mjs 核对期次、失败后换图、导出差值、重开和第一版保留。独立输入的已知变化为一格。 |
| 按选层核实整数影像 | 0.0.347 首批 | tests/test_integer_sources.py 核实指定波段、遮罩、期次顺序、异常、非整数输入及中断。普通标签复核不读像元。 |
| 核对版本所用波段 | 0.0.348 首批 | tests/test_integer_audit.py 验证历史项目、同批次换层、改名复用、独立版本、摘要、下载和撤销重做。 |
| 旧项目换层复查 | 0.0.349 首批 | tests/test_integer_archive.py 和 tests/desktop.mjs 检查旧版影像、切换波段、撤销重做与两个版本的下载。另核实 0.0.343 生成的合成项目。 |
| 核对摘要 | 0.0.350 首批 | tests/test_review_answers.py 验证旧影像标签、整数精度、普通核对及展开明细，保留项目核对结果。 |
| 保留版本 | 0.0.351 首批 | tests/test_retained_result.py 覆盖无数据值、重复定位标签、大整数、重开、原版下载、重交和撤销。 |
| 重交影像 | 0.0.352 首批 | tests/test_replacement_followup.py 与 tests/desktop.mjs 核实保留提示、核对明细、重交、重开及新旧地图。 |
| 完整的新影像 | 0.0.353 首批 | tests/test_current_raster_view.py 直接读取两版 PNG，复核唯一差异位置与撤销重做。tests/desktop.mjs 核对滑杆起点及键盘切换。 |
| 改前改后参数 | 0.0.354 首批 | tests/test_comparison_parameters.py 验证非连续版本、分支和重开。tests/desktop.mjs 核对只看改前、只看改后及两版同时可见的图头。 |
| 影像对比与回退 | 0.0.355 首批 | tests/test_comparison_history.py 和 tests/desktop.mjs 检查换层、标题、重做、切换滑杆及按原摘要下载。 |
| 整数影像的差值 | 0.0.356 首批 | tests/test_integer_difference.py 以分数和原始整数作对照，核对正负方向、空值、负比例、全图与分区。 |
| 对应到原图的位置 | 0.0.357 首批 | tests/test_difference_positions.py 按原始整数核实不同符号和边界处的相减，核对整图位置、保留版本、下载和重做。 |
| 差值复查后的地图 | 0.0.358 首批 | tests/test_difference_recovery.py 和 tests/desktop.mjs 核实首次拦截不生成结果、补交后得到第 1 版，以及旧图保留。 |
| 旧影像的差值复核 | 0.0.359 首批 | tests/test_prior_differences.py 核对时段交换、只读标签、分块原始行列、逐期解码次数、无数据和取消。 |
| 未完成的影像复核 | 0.0.360 首批 | tests/test_difference_audit.py 逐版复核、对照存储快照和下载摘要，模拟分配、读取与相减过程内存不足。 |
| 复查后切换和下载地图 | 0.0.361 首批 | tests/test_prior_difference_download.py、tests/desktop.mjs 与跨版本合成记录分别核对旧下载、新图和重做顺序。 |
| 影像四角 | 0.0.362 首批 | tests/test_raster_edges.py 复核四角预览和导出。tests/desktop.mjs 测量实际画布首尾像元行和遮挡边界。 |
| 紧凑窗口的影像对比 | 0.0.363 首批 | tests/test_raster_title_edges.py 核对长标题和原图，tests/desktop.mjs 实测图例、滑杆和比例尺边界。首次安装复查在第二个窗口关闭后已记录 quit，但桌面与后台进程仍在运行，120 秒超时。清理核实过路径和启动时间的隔离测试进程后，原安装包、原测试和原时限复测通过。清理桌面进程时后台服务自行正常退出，超时原因待定位。 |
| 复查局部影像 | 0.0.364 首批 | tests/test_raster_corner_history.py、tests/desktop.mjs 检查改参数后全图范围、旧下载和手动放大后切换外观。 |
| 两版分类位置对照 | 0.0.365 首批 | tests/test_revision_classes.py 和 tests/desktop.mjs 对照变化类别、空值与面积，核实短时轮廓在原图上独立显示。 |
| 手动比较与减少动态效果 | 0.0.366 首批 | tests/test_revision_exceptions.py 区分有效范围变化。tests/desktop.mjs 检查描边、临时提示和交互。 |
| 影像对照的例外 | 0.0.367 首批 | tests/test_revision_history.py 复核导出分类，tests/desktop.mjs 检查实际描边所在行列、无数据和抽样例外。 |
| 加快命令行帮助 | 0.0.368 首批 | tests/test_cli_startup.py 记录各级帮助启动时加载的模块，tests/test_cli_project_read.py 核对项目只读快照。 |
| 命令查询与试跑 | 0.0.369 首批 | tests/test_cli_queries.py 在新进程检查列表、描述、未知命令和试跑，用 tests/test_cli_catalog.py 对照实际运行。导出失败检查随按需加载改为在写出模块注入原有异常，并验证确实进入写出步骤，撤销与重做断言保持不变。 |
| 命令行耗时对照 | 0.0.370 首批 | tests/time_cli.py 比较完整输出和退出状态，tests/test_cli_timings.py 检查输入或结果变化时拒绝比较。 |
| 核对所选波段的原始标定 | 0.0.371 首批 | tests/test_pair_coefficients.py 复核正反顺序、网格与所选层、分区统计及数值相同的不同写法。 |
| 标定数字格式 | 0.0.372 首批 | tests/test_coefficient_format.py 核对所选层、植被指数与两期影像的数字边界，不给标定参数增加经验阈值。 |
| 标定异常与恢复 | 0.0.373 首批 | tests/test_coefficient_recovery.py 和 tests/desktop.mjs 核对波段提示、保留旧图、换图和改阈值。只问能否比较时保留原有问题明细和改选波段的机会，见 tests/test_compare_question.py。 |
| 复查旧版影像的标定 | 0.0.374 首批 | tests/test_coefficient_history.py 检查原件与数值、选层顺序、手动指定的两期与单景区别，保留原网格和整数检查。 |
| 逐版核对影像标定和图层切换 | 0.0.375 首批 | tests/test_coefficient_audit.py 核对历史选层、复用检查、项目快照和重做顺序。首次桌面复查在重新显示图层后，未能选中地块 2。复现了绘制下一帧前鼠标移动仍按旧图层判断的问题。修复后连续 8 轮显隐检查通过，tests/desktop.mjs 同时保留原悬停断言并补查首个事件。首次运行 5330 项，复测时本机还运行了下一步的下载复查用例，下载用例随下一步提交。 |
| 历史标定复查与下载 | 0.0.376 首批 | tests/test_coefficient_downloads.py 和 tests/desktop.mjs 核对旧版地图、影像下载与重做顺序。首次安装测试第二个窗口发生连接重置，关闭后桌面和服务仍在运行，120 秒超时。隔离重现套接字收尾报错后后台无法退出的情况。改用本机套接字事件循环，tests/test_windows_disconnect.py 保留原 8 秒退出检查。未认定所有历史超时都源于此。 |
| 拖入后继续搜索 | 0.0.377 首批 | tests/desktop.mjs 通过延迟读取，核对搜索文字、设置焦点和原附件，普通拖放仍能直接输入。 |
| 恢复草稿时继续输入 | 0.0.378 首批 | tests/desktop.mjs 在延迟的提交失败后继续输入，检查草稿附件和原文均未被搜索内容更改。 |
| 快速切换时继续搜索 | 0.0.379 首批 | tests/desktop.mjs 暂停新会话请求，核对搜索焦点、完整查询、前一份草稿和后退操作。 |
| 搜索时看见当前选项 | 0.0.380 首批 | tests/desktop.mjs 通过合成对话列表核对选中行上下边缘均在可见区域。 |
| 搜索框和选中标记 | 0.0.381 首批 | tests/desktop.mjs 在浅色和深色下读取实际样式，检查选中项标记及转移键盘焦点后的显示。 |
| 退出设置后继续输入 | 0.0.382 首批 | tests/desktop.mjs 复查设置、搜索、草稿和窄窗侧栏的键盘往返。 |
| 本机连接重置 | 0.0.383 首批 | tests/test_windows_disconnect.py 在套接字收尾模拟连接重置，双路径复查 0.0.376 的退出修复。原 8 秒限制不变，不据此推断所有历史超时。 |
| 提前结束本机读取 | 0.0.384 首批 | tests/test_windows_disconnect.py 对合成文件提前结束读取，对比中断前后的对话列表并检查后台退出码。 |
| 安装版中断读取 | 0.0.385 首批 | tests/reopen-windows.mjs 取得响应头后取消本机对话读取，复查历史和地图。tests/test_interrupted_reopen.py 拒绝过期截图和异常记录。 |
| 比例换算与变化阈值 | 0.0.386 首批 | tests/test_scale_threshold.py 用有理数核对正负比例、两期顺序和阈值边界。详见 docs/tasks/T47.md。 |
| 比例换算的边界复查 | 0.0.387 首批 | tests/test_scale_positions.py 检查负比例、混合整数、无效区与精确有理数结果。 |
| 比例核对和恢复 | 0.0.388 首批 | tests/test_scale_recovery.py 和 tests/desktop.mjs 复查行列提示、原图、下载、修改和恢复。 |
| 旧影像分类分界 | 0.0.389 首批 | tests/test_threshold_history.py 校验正负比例、混合整数、跨块像元、无效区和内存不足。 |
| 不同版本的阈值 | 0.0.390 首批 | tests/test_threshold_audit.py 核对同一数据、层和阈值的复查复用范围与项目快照。 |
| 旧图分类复查 | 0.0.391 首批 | tests/test_threshold_downloads.py 比对两个版本的分类图和下载。tests/desktop.mjs 核对提示和重做。 |
| 地块坐标系原话 | 0.0.392 首批 | tests/test_parcel_phrasing.py 核对五种明确说法、全角原话与角色冲突。 tests/test_threshold_precision.py 对照临界值和重开后的修改。 |
| 多份输入的源编号 | 0.0.393 首批 | tests/test_parcel_clarification.py 覆盖错号后续答、原文件冲突和换新数据。 |
| 地块追问和地图 | 0.0.394 首批 | tests/test_parcel_worksheet.py 和 tests/desktop.mjs 核对两条路径，含 parcel-question、parcel-answer、parcel-reference。 |
| 搜索以前的消息 | 0.0.395 首批 | tests/test_conversation_search.py 对照短标题、全角补答、同名项目外数据和不可读记录。 |
| 侧栏搜索原话 | 0.0.396 首批 | ui/app/chatSearch.ts 和 tests/test_conversation_search.py 复查片段与项目隔离。 |
| 同名对话的地图续接 | 0.0.397 首批 | tests/test_search_resume.py、tests/desktop.mjs 和安装回放检查同名对话、原始地图和修改结果。 |
| 从搜索定位到原话 | 0.0.398 首批 | tests/desktop.mjs 检查正文的实际位置、编辑焦点和第八版地图。 |
| 标出消息里的匹配文字 | 0.0.399 首批 | tests/test_search_offsets.py 和 tests/desktop.mjs 核对原文范围与跨段数字。 |
| 搜索后的改图与撤销 | 0.0.400 首批 | tests/test_search_history.py、tests/desktop.mjs 和安装回放核对旧消息与最新结果互不干扰。 |
| 调整宽度后立即搜索 | 0.0.401 首批 | tests/desktop.mjs 在同一轮调整窗口和打开搜索，复查焦点和文字。 |
| 调整窗口后的侧栏操作 | 0.0.402 首批 | tests/desktop.mjs 在同一轮窗口调整中检查搜索、侧栏和设置。 |
| 窗口切换后的地图与附件 | 0.0.403 首批 | tests/desktop.mjs 核对 resize-map-search 和 resize-map-draft 两幅画面及实际编辑内容。 |
| 历史阈值与原话 | 0.0.404 首批 | tests/test_recorded_threshold.py 核对历史提示、项目重开和原下载内容。 |
| 接着修改旧版影像 | 0.0.405 首批 | tests/test_threshold_reentry.py 验证重开、补充条件、改名和撤销。 |
| 旧项目阈值复查结果 | 0.0.406 首批 | tests/test_input_review_downloads.py 和 tests/desktop.mjs 检查原始下载、更正、撤销和重做。 |
| 两期变化的十进制阈值 | 0.0.407 首批 | tests/test_command_threshold.py 对照注册表与对话的十进制输入。 |
| 命令行批量阈值 | 0.0.408 首批 | tests/test_cli_threshold.py 检查试算、批量和实际运行的入参。 |
| 临界数值的地图对照 | 0.0.409 首批 | tests/test_cli_threshold_replay.py 和 tests/desktop.mjs 核对两次计算与对话的地图和结果。 |
| 地块查询的实际距离 | 0.0.410 首批 | tests/test_radius_precision.py 对照米、公里、全角数字、候选回复和修改导出。 |
| 命令行的距离参数 | 0.0.411 首批 | tests/test_radius_command.py 核对试算、实算和批量校验。 |
| 相切地块的距离复算 | 0.0.412 首批 | tests/test_radius_boundary_replay.py 和 tests/desktop.mjs 核对地图、回答和原文件。 |
| 旧版计算距离与原话 | 0.0.413 首批 | tests/test_radius_history.py 对照历史地块、影像、等值单位和混合对话。 |
| 地块旧版的修改和导出 | 0.0.414 首批 | tests/test_radius_confirmation.py 核对历史改名、重新输入相同数值、导出和追问。 |
| 历史距离与地图复查 | 0.0.415 首批 | tests/test_radius_branches.py 与 tests/desktop.mjs 核对原版和两种修订。 |
| 查看点数与点号 | 0.0.416 首批 | tests/test_project_points.py 及 tests/test_command_phrases.py 核对点号、版本和三种点数问法。 |
| 图上查点 | 0.0.417 首批 | tests/desktop.mjs 检查匹配、未找到、前导零、旧版和下一次坐标修改。 |
| 点图查找复测 | 0.0.418 首批 | tests/test_point_reopen.py 和 tests/desktop.mjs 核对副本、窗口变化、追问和撤销重做。 |
| 查看最新答复 | 0.0.419 首批 | tests/desktop.mjs 检查滚动差、答复边界、草稿和主动上翻，见 follow-draft.png 和 point-id-narrow.png。 |
| 长消息查找 | 0.0.420 首批 | tests/desktop.mjs 检查窄窗查找与上翻，见 search-resized.png 和 search-resized-reading.png。 |
| 对话位置复测 | 0.0.421 首批 | tests/desktop.mjs 核对计算中和连续修改的窗口变化，见 reading-while-busy.png 和 follow-next-result.png。 |
| 查找检查点 | 0.0.422 首批 | tests/test_peak_lookup.py 包含指定版本、并列、全零、正负高程差和三维地心长度。 |
| 用对话核对检查点 | 0.0.423 首批 | tests/test_peak_questions.py 核对独立检查点、正负号、并列、旧版、误解和后续追问。 |
| 保留检查点查询所属的图 | 0.0.424 首批 | tests/test_peak_reopen.py 和桌面复测对照两版、并列、重做和控制点。 |
| 分清不同点号 | 0.0.425 首批 | tests/desktop.mjs 核对两个只差一个空格的测点、地图标记与搜索高亮。 |
| 对照地图和表格 | 0.0.426 首批 | tests/desktop.mjs 复测按编号定位到 640 行残差表中并保持折叠状态。 |
| 核对当前选中的行 | 0.0.427 首批 | tests/test_point_identifiers.py 和桌面复测对照点号、版本、残差并列与复制重开。 |
| 按编号查找地块 | 0.0.428 首批 | tests/test_parcel_lookup.py 和 tests/test_command_phrases.py 检查原编号、历史版本和三种问法。 |
| 按编号对照地图和表格 | 0.0.429 首批 | tests/desktop.mjs 复测原编号、已选、未选、零覆盖和撤去定位边线。 |
| 复查按编号定位的地块 | 0.0.430 首批 | tests/test_parcel_reopen.py 和桌面复测核对版本、重开、比较图、图层和等待中的追问。 |
| 在状态更新时唤醒首次读取 | 0.0.431 首批 | tests/test_wait_for_turn.py 覆盖完成、停止、替换和普通读取。 |
| 更早显示新结果 | 0.0.432 首批 | tests/desktop.mjs 核对首次读取、重试、草稿和切换对话。 |
| 连续修改用时复测 | 0.0.433 首批 | tests/test_progress_save.py 验证未保存时的回执与重新提交。 |
| 查一块地的影像变化 | 0.0.434 首批 | tests/test_zonal_lookup.py 对照七个地块的五种观测状态和变化面积。tests/test_parcel_units.py 核对歧义与重做。 |
| 查看地块的影像内边界 | 0.0.435 首批 | tests/desktop.mjs 对照地块 5、0、2 和 4 的观测状态、轮廓与面积。 |
| 跨版本核对地块的变化面积 | 0.0.436 首批 | tests/test_zone_reopen.py 复查重开与部分覆盖。tests/desktop.mjs 复查两版轮廓。 |
| 新会话和地图的桌面验收 | 0.0.437 首批 | tests/desktop-content.test.mjs 核实等待和退出，桌面测试保留真实操作与可见性检查。 |
| 逐一核对桌面验收画面 | 0.0.438 首批 | tests/desktop-captures.test.mjs 核对大小写重名、缺失和替换。 |
| 试用记录中的截图数量 | 0.0.439 首批 | tests/test_capture_summary.py 验证核对数量、选图和旧版记录。 |
| 直接对照地块编号和变化面积 | 0.0.440 首批 | tests/desktop.mjs 对照表头、固定编号列、面积或观测状态的实际位置。 |
| 回到问过的地块 | 0.0.441 首批 | tests/desktop.mjs 检查展开行在会话和表格内同时可见，输入的草稿仍在。 |
| 缩放窗口时保留地块位置 | 0.0.442 首批 | tests/desktop.mjs 复测编号、面积和表头在窄窗与宽窗内的位置。 |
| 查一块地的距离或面积 | 0.0.443 首批 | tests/test_parcel_measures.py 核对命令行数值、地物和不适用的统计类型。 |
| 直接问地块面积和距离 | 0.0.444 首批 | tests/test_parcel_questions.py 核对编号、参照对象、版本和单位。 |
| 核对不同版本的地块明细 | 0.0.445 首批 | tests/test_measure_reopen.py 和 tests/desktop.mjs 核对历史查询、地图选中与撤销重做。 |
| 核对查询对象 | 0.0.446 首批 | tests/test_near_subject.py 对照七种名称和两种附件顺序。 |
| 核对周边查询的参照文件 | 0.0.447 首批 | tests/test_near_reference.py 和 tests/test_area_display.py 复测文件名提示与旧有面积规则。 |
| 按地物查询周边地块 | 0.0.448 首批 | tests/test_subject_history.py 和 tests/desktop.mjs 核对地物、原话与同一版本的图例。 |
| 核对距离的两端 | 0.0.449 首批 | tests/test_parcel_segment.py 核对几何位置、并列和记录不符的情况。 tests/test_lookup_receipt.py 覆盖已保存定位的改动及旧项目兼容。 |
| 在地图上查看最近距离 | 0.0.450 首批 | tests/desktop.mjs 对照 700 米连线、图层开关及版本比较。 |
| 核对相交和并列的最近位置 | 0.0.451 首批 | tests/test_segment_reopen.py 复测跨版本位置、撤销重做和缓冲半径变化。 |
| 核对测距所用的文件 | 0.0.452 首批 | tests/test_reference_file.py 核对真实角色、交换顺序、目录名称及历史记录。 |
| 从距离查回当时的文件 | 0.0.453 首批 | tests/test_reference_history.py 复查更改图名、更换文件、项目副本与旧版查询。 |
| 在图层列表中查看参照文件 | 0.0.454 首批 | tests/desktop.mjs 复测原有图层列表、深色窄窗和长文件名。 |
| 核对两份面数据的分工 | 0.0.455 首批 | tests/test_polygon_roles.py 复查不同文件顺序、三条命令和撤销位置。 |
| 计算地块到学校等面地物的距离 | 0.0.456 首批 | tests/test_named_polygons.py 复测面边界、输入顺序、共同投影和角色冲突。 |
| 复核两份面文件及其历史版本 | 0.0.457 首批 | tests/test_polygon_history.py 和桌面对话复查冲突提示、版本和边界距离。 |
| 辨认实际测距的地物 | 0.0.458 首批 | tests/test_reference_feature.py 核对并列次序、文件顺序、相交和已改动的记录。 |
| 看清地块和参照面的边界 | 0.0.459 首批 | tests/desktop.mjs 检查实际地图画布的面边界与选中轮廓。 |
| 复查多处学校并列和跨版选取 | 0.0.460 首批 | tests/test_reference_versions.py 及桌面复测多个地物、历史文件顺序和窄窗显示。 |
| 换算单块地的面积 | 0.0.461 首批 | tests/test_parcel_area_units.py 复测四种单位、部分覆盖、零值、缺失和命令行输出。 |
| 按所问的单位回答面积 | 0.0.462 首批 | tests/test_parcel_units_chat.py 核对整块、覆盖、未覆盖、零值、引号内编号及混合指令。 |
| 复查不同半径下的单项面积 | 0.0.463 首批 | tests/test_parcel_area_reopen.py 及桌面复测旧版范围、零值与项目重开。 |
| 保留小面积的换算精度 | 0.0.464 首批 | tests/test_buffer_small_area.py 复查小面积和未覆盖的零值。 |
| 区分小面积和零 | 0.0.465 首批 | tests/test_balance_small_positive.py 复查五项数值、完整覆盖及未覆盖的微小矩形。 |
| 核对两次缓冲后的面积 | 0.0.466 首批 | tests/test_small_area_reopen.py 及桌面复测面积换算、改半径、打包和版本历史。 |
| 核对覆盖包中的零和百分之百 | 0.0.467 首批 | tests/test_archive_area_loss.py 复查面积和覆盖率、真实零值、完整覆盖及重复计数。 |
| 回答中提示实际覆盖情况 | 0.0.468 首批 | tests/test_archive_rounding_reply.py 核对四类舍入、普通数据、旧版与改半径导出。 |
| 核对重新下载时的舍入提醒 | 0.0.469 首批 | tests/test_rounding_reopen.py 及桌面复查历史下载、撤销重做与文件校验。 |
| 核对单个地块的覆盖率 | 0.0.470 首批 | tests/test_parcel_rate.py 复查命令行、半径变更、极小未覆盖面积以及矛盾记录。 |
| 询问一个地块的覆盖率 | 0.0.471 首批 | tests/test_rate_questions.py 复查原始编号、百分数显示、含糊问法和不同分析范围。 |
| 复查打包前后的单块覆盖率 | 0.0.472 首批 | tests/test_rate_reopen.py 及桌面复查原始比例、覆盖包、当前地图与版本切换。 |
| 查看所问的地块明细 | 0.0.473 首批 | tests/desktop.mjs 复查剩余面积、距离和地块编号。 |
| 调整窗口后仍见所问的那一列 | 0.0.474 首批 | tests/desktop.mjs 复查 720、1060、1260 和 1366 像素宽的窗口。 |
| 在长对话中核对地块明细 | 0.0.475 首批 | tests/desktop.mjs 复查明细位置、列名、输入草稿与当前版本。 |
| 用口语询问地块面积 | 0.0.476 首批 | tests/test_parcel_size_words.py 复核口语面积问法、未入选和拒绝复合操作。 |
| 按前置编号查地块 | 0.0.477 首批 | tests/test_numbered_parcel.py 复查前导零、引号、版次、拒绝序号推断和含糊的长度。 |
| 核对相近的地块编号 | 0.0.478 首批 | tests/test_numbered_parcel_reopen.py 及桌面复核相近编号、原版量算和距离定位。 |
| 核对地块编号来源 | 0.0.479 首批 | tests/test_identifier_source.py 复核五种来源、原顺序与未入选地块。 |
| 询问地块编号从哪来 | 0.0.480 首批 | tests/test_identifier_words.py 覆盖前后置编号、历史版和带距离的歧义输入。 |
| 复查同名地块 | 0.0.481 首批 | tests/test_identifier_reopen.py 及桌面复核两个原文件和相同编号的不同来源。 |
| 核对地块库的编号列 | 0.0.482 首批 | tests/test_gpkg_identifier.py 复核主键顺序、字段名和首尾空白处理。 |
| 询问编号取自哪一列 | 0.0.483 首批 | tests/test_identifier_columns.py 复查图层和字段选择、临时编号及拒绝修改。 |
| 复查历史图层选择 | 0.0.484 首批 | tests/test_gpkg_id_reopen.py 及桌面复核原地块库、两个图层和两次选择。 |
| 复查原来的参照点表 | 0.0.485 首批 | tests/test_table_reference.py 复查点表编码、列选择、顺序和 CLI 查询。 |
| 复查成组参照文件 | 0.0.486 首批 | tests/test_shape_reference.py 复查成组附件、逆序、旧版记录和冲突拒绝。 |
| 核对原版参照图层 | 0.0.487 首批 | tests/test_grouped_reopen.py 及桌面复核历史点表、成组水源和地图上的距离。 |
| 复查分区编号来源 | 0.0.488 首批 | tests/test_zone_identifier.py 复核三种地块来源、矢量附件次序和分区表排序。 |
| 核对图外分区编号 | 0.0.489 首批 | tests/test_zone_identifier_extent.py 复查影像范围外、未观测和仅有表格的原编号。 |
| 复核分区编号和地图 | 0.0.490 首批 | tests/test_zone_identifier_reopen.py 及桌面复核历史版、图外地块和当前地图。 |
| 搜索时保留选中的对话 | 0.0.491 首批 | tests/desktop.mjs 复查延迟刷新前后的对话、方向键与辅助功能标记。 |
| 避免打开后选的其他对话 | 0.0.492 首批 | tests/desktop.mjs 复查已选对话被移除时的等待、回车和重新选择。 |
| 从搜索返回原来的地图 | 0.0.493 首批 | tests/desktop.mjs 核对真实项目的两条正文命中、键盘选择与原地图草稿。 |
| 区分半径内外的距离 | 0.0.494 首批 | tests/desktop.mjs 复查半径以内、相等和以外三行的实际显示。 |
| 对照所问地块的距离 | 0.0.495 首批 | tests/desktop.mjs 复查半径调整后指定地块的选中行、标注和答复。 |
| 复查边界地块和原版距离 | 0.0.496 首批 | tests/test_radius_display_boundary.py 及桌面核对半径两侧的入选、原版距离和地图。 |
| 区分整块和局部面积 | 0.0.497 首批 | tests/desktop.mjs 同行核对 256、255.9990234375 和 0.0009765625 平方米。 |
| 核对总面积和局部面积 | 0.0.498 首批 | tests/desktop.mjs 对照半径 10 米和 20 米时的部分和完全覆盖。 |
| 逐列核对单块地的原面积 | 0.0.499 首批 | tests/test_area_readings.py 和桌面复查覆盖、剩余、整块面积和旧版。 |
| 按明确编号核对地块 | 0.0.500 首批 | tests/test_declared_parcel.py 复核前导零、单位、编号字段、定位和修改歧义。 |
| 中文编号跟随地块问题 | 0.0.501 首批 | tests/test_parcel_chinese_names.py 复查中文编号和易混的范围、并列、距离与修改。 |
| 复查原版编号和地图 | 0.0.502 首批 | tests/test_declared_history.py 和桌面核对不同版次的入选、地图、编号来源及撤销重做。 |
| 核对检查点所在行和列 | 0.0.503 首批 | tests/desktop.mjs 用 P6、J1 和 J2 检查三列与点号是否同时可见。 |
| 复查所选残差原值 | 0.0.504 首批 | tests/desktop.mjs 对照地心残差长度和高程残差的符号。 |
| 重新打开测量逐点表 | 0.0.505 首批 | tests/desktop.mjs 核对逐点表重新展开、已选列、草稿和地图。 |
| 区分启动和输入焦点 | 0.0.506 首批 | tests/desktop-content.test.mjs 检查启动错误保留、监听清理和敏感内容隔离。 |
| 首页与地图分开加载 | 0.0.507 首批 | tests/desktop.mjs 在首屏和首次地图分别检查实际资源请求。 |
| 复核首次地图和再次打开 | 0.0.508 首批 | tests/desktop.mjs 检查首页、首图、撤销、重做和五次窗口启动。 |
| 查看转换后的测点行 | 0.0.509 首批 | tests/desktop.mjs 核对全角点号、输入草稿和可视范围。 |
| 核对所选行和答复 | 0.0.510 首批 | tests/desktop.mjs 对照两个点的全角点号与原始东、北坐标。 |
| 区分小坐标和零 | 0.0.511 首批 | tests/test_coordinate_sides.py 和桌面复查零度线两侧的坐标及项目重开。 |
| 按点号查询一项坐标 | 0.0.512 首批 | tests/test_coordinate_axis.py 复查命令行、前导零、单位冲突和公共点源位置。 |
| 从对话复查东坐标、北坐标、经度或纬度 | 0.0.513 首批 | tests/test_axis_questions.py 复查版本、单位、额外动作、原始点号和项目重开。 |
| 从坐标明细复查所问数值 | 0.0.514 首批 | tests/desktop.mjs 对照 point-easting 和 point-latitude，重开后复查地图、输入与坐标行列。 |
| 搜索片段保留完整点号 | 0.0.515 首批 | tests/test_search_excerpt.py 核对长编号、组合字符、全角字、空格、首尾省略号及项目重开。 |
| 在搜索片段里看清所查内容 | 0.0.516 首批 | tests/desktop.mjs 复查 search-mark-dark 与 point-search-spaces 的标色和打开后的原文。 |
| 核对长点号末尾 | 0.0.517 首批 | tests/desktop.mjs 在两组同标题测点对话间复查 search-long-id 和 search-long-point。 |
| 在下一次进度读取时及时返回 | 0.0.518 首批 | tests/test_progress_followup.py 检查原有时间上限、普通请求、停止、插话和保存。 |
| 正在保存时接续一次进度读取 | 0.0.519 首批 | tests/test_progress_offer.py 和 tests/desktop.mjs 检查请求顺序、单次提交和错误退避。 |
| 切换对话后保护新草稿 | 0.0.520 首批 | tests/test_late_progress.py 核对未保存提示和重开。tests/desktop.mjs 复查 followup-new-chat。 |
| 在点图上看清完整点号 | 0.0.521 首批 | tests/desktop.mjs 核对 search-long-point 与检索后所选点号。 |
| 窄窗口里的地图点号 | 0.0.522 首批 | tests/desktop.mjs 核对 point-label-compact 和恢复原窗口时的点号与草稿。 |
| 拖动地图核对长点号 | 0.0.523 首批 | tests/desktop.mjs 核对 point-label-right 和移出后返回地图的点号。 |
| 点图换色后留在原处 | 0.0.524 首批 | tests/desktop.mjs 对照 point-label-right 与 point-label-theme，复查点圈位置和后续拖动。 |
| 地块图换色时保持缩放 | 0.0.525 首批 | tests/desktop.mjs 对照 parcel-zoom-dark 与 parcel-zoom-light 的比例尺和原有画布。 |
| 地图对照时同步换色 | 0.0.526 首批 | tests/desktop.mjs 核对 parcel-theme-compare 中两版配色、分隔位置、图层开关和后续修改。 |
| 靠近上边缘时保留完整点号 | 0.0.527 首批 | tests/desktop.mjs 核对 point-label-upper 和回到下半幅后的点号。 |
| 拖到左上角也能读到完整点号 | 0.0.528 首批 | tests/desktop.mjs 在窄窗和深浅色下检查长点号，拖动对照 point-title-clear。 |
| 底部的图例与点号分开显示 | 0.0.529 首批 | tests/desktop.mjs 检查左下和右下位置、返回后的点号与草稿，见 point-legend-clear。 |
| 换投影前检查跨经线的边 | 0.0.530 首批 | tests/test_pacific_seams.py 检查百米方形地块和相互独立的线、面、点。 |
| 找出需要复核的历史版本 | 0.0.531 首批 | tests/test_pacific_review.py 核对改名、撤销、重开、重做以及多种历史问题并存。 |
| 重开后可以接着指定计算投影 | 0.0.532 首批 | tests/test_pacific_correction.py 和 tests/desktop.mjs 核对 10000 平方米、距离零、撤销与重做。 |
| 查询地块时复查早期投影 | 0.0.533 首批 | tests/test_pacific_lookup.py 覆盖早期错误读数、按版查询和改用原投影重算。 |
| 早期缓冲区图层下载前核查 | 0.0.534 首批 | tests/test_pacific_download.py 检查两类早期图层、正常版本文件摘要和按版本打包。 |
| 打开早期版本后先看投影提示 | 0.0.535 首批 | tests/test_pacific_preview.py 读取合成的早期项目，桌面独立复查提示，见 pacific-history-warning。 |
| 复查早期残差表的列 | 0.0.536 首批 | tests/test_survey_legacy_columns.py 复查没有回执的历史点表、单行缺失和整列未引入的情况。 |
| 分开核对平面和三维位置 | 0.0.537 首批 | tests/test_survey_position_counts.py 覆盖平面与三维外推不同、不能围成体和早期简表。 |
| 按同一列顺序复查测量结果 | 0.0.538 首批 | tests/test_survey_legacy_undo.py 复查撤销并保留旧版，tests/desktop.mjs 逐行核对三组表格。 |
| 按点号查一项残差 | 0.0.539 首批 | tests/test_point_residual.py 复查旧版与当前版、控制点与检查点、原值和互斥参数。 |
| 对话中核对公共点残差 | 0.0.540 首批 | tests/test_residual_questions.py 复查带引号的名称、原值、早期版本与回执不完整的情况。 |
| 逐点表突出所问的残差 | 0.0.541 首批 | tests/desktop.mjs 复查东、北残差和重开。安装后用平面和三维项目核对前导零、两种点的身份、重开和历史版本。 |
| 拦截错误点号和缺失读数 | 0.0.542 首批 | tests/test_survey_legacy_values.py 对照重复点位、异常数值、文字宽度与内部空格。 安装复测曾两次超过 120 秒。验收时在启动首窗的同时生成输入，同一画面并行核对控件和截图，保留全部场景与原时限。 |
| 复查外推和残差最大值 | 0.0.543 首批 | tests/test_survey_legacy_peaks.py 复查平面外推、地心残差长度和缺少可选汇总时的逐点查询。 |
| 恢复正常点表并复核原值 | 0.0.544 首批 | tests/test_survey_reading_recovery.py 和安装后复查验证旧表、撤销、重做和读数。 |
| 接续改进任务编号 | 0.0.545 首批 | tests/test_task_draft_ids.py 核对任务、步骤、依赖和文档引用，验证旧编号和异常编号。 |
| 将回放中的问题分类整理 | 0.0.546 首批 | tests/test_nlu_drafts.py 核对分类、编号、草稿结构及未覆盖请求和无效计数。 |
| 回放时按需输出草稿 | 0.0.547 首批 | tests/test_nlu_draft_output.py 复查标准输入、外部文件、未覆盖和输入无效时的返回码。 |
| 对照结果卡和地块明细 | 0.0.548 首批 | tests/test_buffer_card_counts.py 核对相切、方向筛选和撤销，桌面以 164 块中 73 块有覆盖的案例复查。 |
| 核对地块导出表的列 | 0.0.549 首批 | tests/test_parcel_summary_fields.py 和 tests/desktop.mjs 对照历史与当前地块表的字段、单位和筛选条件。 |
| 按方向与版本复查导出 | 0.0.550 首批 | tests/desktop.mjs 复查 164 块与东侧 84 块的逐行输出、标题及两次撤销。 |
| 复查点表的单位和读数 | 0.0.551 首批 | tests/test_projection_legacy_values.py 核对错误单位、缺行、重复点号和早期三度带结果。 安装验证两次超时后，在首窗创建时跟踪本机服务，并在首帧前后检查有限动画，不改 120 秒时限。 |
| 对照点表的投影定义 | 0.0.552 首批 | tests/test_projection_legacy_crs.py 对照六类投影记录与参数或定义不符的旧表。 |
| 点表单位冲突时恢复正常版本 | 0.0.553 首批 | tests/test_projection_unit_recovery.py 和安装后回放核对旧式三度带与错误版本、坐标读数和原记录。 |
| 地图标题变化时唤醒验收 | 0.0.554 首批 | tests/desktop-content.test.mjs 复查旧版与新版标题、图层、超时清理和隐藏内容。 |
| 收到本轮答复时核对消息 | 0.0.555 首批 | tests/desktop-content.test.mjs 覆盖旧答复、换行、正则和末条匹配。 |
| 比较桌面等待并记录逐窗用时 | 0.0.556 首批 | docs/tasks/T103-report.md 和 tests/desktop-content.test.mjs 核对等待与逐窗用时，四轮各回读 310 张图。 |
| 重开缓冲区表时核对面积 | 0.0.557 首批 | tests/test_legacy_buffer_areas.py 对照 1 平方米矩形的覆盖与余量，含仅相切及微小分割。 |
| 复查图表入选标记 | 0.0.558 首批 | tests/test_legacy_parcel_marks.py 核对方向、行数、计数、相切、空结果与重复编号。 |
| 隔离无效地块版本并恢复查询 | 0.0.559 首批 | tests/test_legacy_buffer_restore.py 和安装后回放复核异常版本、两次下载、撤销重做与原文件。 |
| 复查两期变化图的像元与面积 | 0.0.560 首批 | tests/test_legacy_change_counts.py 覆盖 8 个像元的小图、零变化、无效分类及 90000 个稳定像元的矛盾。 |
| 在旧变化图中复查分母及显示单位 | 0.0.561 首批 | tests/test_legacy_change_metrics.py 复测 6 个像元、3 个有效像元、1 个变化像元及四类占比。 |
| 恢复有效变化图后再下载 | 0.0.562 首批 | tests/test_legacy_change_restore.py 和安装后回放核对两版的变化率、压缩包及重开结果。 |
| 重开植被指数图时复核统计 | 0.0.563 首批 | tests/test_legacy_index_range.py 复查矛盾统计和四种常数影像，保留真实超区间值及末位舍入。 |
| 复查指数图六类像元和统计表 | 0.0.564 首批 | tests/test_legacy_index_table.py 复核六类各占一格、有效两格以及报表缺行、改名或面积错误的记录。 |
| 重开后下载有效指数图 | 0.0.565 首批 | tests/test_legacy_index_restore.py 回读四个浮点值，安装后另查重开和下载结果。 |
| 核对逐块变化面积与观测状态 | 0.0.566 首批 | tests/test_legacy_zone_rows.py 用一格 100 平方米的变化及五种地块状态复测。 |
| 复查地块内外的像元合计 | 0.0.567 首批 | tests/test_legacy_zone_totals.py 复测旧表、图形重复、分类错位及地块内外不平衡。 |
| 按原始状态区分未观测和零变化 | 0.0.568 首批 | tests/test_legacy_zone_lookup.py 和安装后回放验证旧表、地图和查询，保留原压缩包与历史记录。 |
| 区分两项地块像元比例的分母 | 0.0.569 首批 | tests/test_zone_metric.py 核对命令行、早期明细、空分母和混用参数。 |
| 在对话中核对地块像元比例 | 0.0.570 首批 | tests/test_zone_questions.py 核对编号、版本、部分覆盖、缺测和重开。 |
| 对齐当前地块和所问的比例 | 0.0.571 首批 | tests/desktop.mjs 核对两项比例的位置与缺测展示，安装后复查指定版本。 |
| 按地块记录读取两项像元数 | 0.0.572 首批 | tests/test_zone_count.py 复查早期表、命令行、历史版本、冲突参数和原编号。 |
| 直接问一块地有几个变化像元 | 0.0.573 首批 | tests/test_zone_count_questions.py 复查历史版本、重开、无绘图表和含距离单位的编号。 |
| 按列对照一块地的有效与变化像元数 | 0.0.574 首批 | tests/desktop.mjs 核对选中的格子和地图，安装后用两期影像复查计数及修改阈值前的观测。 |
| 在地图旁看清计数和相邻面积 | 0.0.575 首批 | tests/desktop.mjs 在查询像元数后读取面积文字实际边界，核实完整可见。 |
| 避免分区表边缘出现半截数字 | 0.0.576 首批 | tests/desktop.mjs 逐列对照可见边界和表头，恢复完整列后读到原值。 |
| 缩放后仍能查看完整面积 | 0.0.577 首批 | tests/desktop.mjs 与 docs/tasks/T110-report.md 复查列的实际宽度、手动切换和缩放。 |
| 滚动时保护逐点表的负号 | 0.0.578 首批 | tests/desktop.mjs 复查手动遮住负号及滚回后的原值。 |
| 长编号不遮挡地块读数 | 0.0.579 首批 | tests/desktop.mjs 从最末记录返回表首，复查地块编号和两侧数字。 |
| 小窗口也能核对地图上的测点 | 0.0.580 首批 | tests/desktop.mjs、docs/tasks/T111-report.md 检查负号、宽编号和缩放时的可见范围。 |
| 在窗口标题看完首条问题 | 0.0.581 首批 | tests/desktop.mjs 比对完整第一问、标题与侧栏提示。 |
| 区分同名对话中的不同阈值 | 0.0.582 首批 | tests/desktop.mjs 使用两份阈值不同的真实分区对话，核对标题后文和实际地图。 |
| 搜索后仍能看到选中的对话 | 0.0.583 首批 | tests/desktop.mjs 和 docs/tasks/T112-report.md 核对搜索列表变高后的选中项。 |
| 按地块和版本读取分类计数 | 0.0.584 首批 | tests/test_zone_classes.py 核对共边、未观测、阈值等号及指定版本。 |
| 询问某块地有几个减少像元 | 0.0.585 首批 | tests/test_zone_class_questions.py 核对原句、版本、计数和重开。 |
| 地图旁核对本版分类计数 | 0.0.586 首批 | tests/desktop.mjs 和安装后回放复查分类、历史版本、观测状态和地块。 |
| 复查试用截图的完整尺寸 | 0.0.587 首批 | tests/desktop-captures.test.mjs 检查有效但尺寸不符的 PNG。 |
| 对照不同 Windows 缩放比例 | 0.0.588 首批 | tests/desktop-captures.test.mjs 覆盖缩放、错误尺寸与会话释放。 |
| 逐张核对试用画面的 PNG 数据 | 0.0.589 首批 | tests/desktop-captures.test.mjs 与 docs/tasks/T114-report.md 复查尺寸、数据块和采集耗时。 |
| 按分区计数无效像元 | 0.0.590 首批 | tests/test_zone_invalid.py 以原始像元位置和旧版表格核对四项读数，覆盖 CLI。 |
| 按版本回答地块内无效像元问题 | 0.0.591 首批 | tests/test_zone_invalid_questions.py 复查两期都无效时只计一次，保留确切编号和历史版本。 |
| 按地块核对不同期次的缺测数量 | 0.0.592 首批 | tests/desktop.mjs 和安装后回放核对全无效地块，另查旧版不移动当前地图。 |
| 核对桌面项目的连接与读回 | 0.0.593 首批 | tests/test_project_session.py 核对第二条连接可以截断已提交日志，异常退出也可释放文件。 |
| 减少连续提问时反复打开项目日志的开销 | 0.0.594 首批 | tests/test_desktop_project.py 验证显式关闭、父进程结束输入和异地副本的两次打开。 |
| 复查连续提问、重开和清理记录 | 0.0.595 首批 | tests/test_desktop_session_records.py 验证两份本机服务，tests/benchmark_desktop_session.py 核对结果与重开记录。 |
| 看清同前缀地块编号的末字 | 0.0.596 首批 | tests/desktop.mjs 对照长编号行、固定表头和计数列。 |
| 地图标签优先保留长编号的末尾 | 0.0.597 首批 | tests/desktop.mjs 用实际字形范围和鼠标位置核对末字。 |
| 复查长编号的重开与历史版本 | 0.0.598 首批 | tests/test_zone_long_names.py 及桌面实际查询对照相同前缀、不同末字的两块地。 |
| 用同版投影图形复核旧表距离 | 0.0.599 首批 | tests/test_legacy_map_distance.py 按地块编号检查距离、缺失的轮廓和参照图层。 |
| 用原地块轮廓复查整块面积与入选方向 | 0.0.600 首批 | tests/test_legacy_map_selection.py 核对整块面积、中心线归属、未入选和并列。桌面亮暗主题下同时检查改动边界和入选色。 |
| 旧图表存在冲突时保留完好版本 | 0.0.601 首批 | tests/test_legacy_map_versions.py 与安装后回放复测异常版隔离和正确版下载。 |
| 按原始单位复核早期面积显示 | 0.0.602 首批 | tests/test_legacy_area_display.py 复测换算错误、合法旧格式和整块与部分覆盖的区别。 |
| 按分析用途核对旧项目中的亩数 | 0.0.603 首批 | tests/test_legacy_mu.py 对照原始平方米、真实零值和小面积有效数字。 |
| 保留换算完好的早期成果包 | 0.0.604 首批 | tests/test_legacy_area_download.py 和安装后回放核对两个版本的原始记录与成果包。 |
| 检查早期地图的原始范围 | 0.0.605 首批 | tests/test_legacy_zone_outline.py 保留合法多部件范围并拒绝错误面积和类型。 |
| 恢复曲线切分后的旧版图层 | 0.0.606 首批 | tests/test_legacy_difference.py 检查两种历史余量和未导出时的严格相减规则。 |
| 保留旧版未覆盖面和原始读数 | 0.0.607 首批 | tests/test_legacy_difference_reopen.py 和安装后回放复查旧项目原文件及面积追问。 |
| 复查覆盖区域的形状和位置 | 0.0.608 首批 | tests/test_legacy_coverage_shape.py 检查原始范围、覆盖面与明细。 |
| 按地块核对覆盖和未覆盖导出数量 | 0.0.609 首批 | tests/test_legacy_gpkg_counts.py 复查数量、用途、空图层和多部件地块。 |
| 保留图形与数量相符的旧版覆盖面 | 0.0.610 首批 | tests/test_legacy_coverage_download.py 和安装后回放核对覆盖图层、数量和追问。 |
| 按提示直接读出无效像元总数 | 0.0.611 首批 | tests/test_zone_category_totals.py 复查分类总数、歧义和组合请求。 |
| 查询按中心位置分给地块的像元 | 0.0.612 首批 | tests/test_zone_pixel_totals.py 复查对话和命令行，核对旧表、共边和未观测地块。 |
| 对照地块和像元总数列 | 0.0.613 首批 | tests/desktop.mjs 的 zone-assigned-count 画面和安装后回放对照地图与版本。 |
| 区分无效像元、未变区域和图外空白 | 0.0.614 首批 | tests/desktop.mjs 在 command-threshold-boundary 画面复测三个缺测位置。 |
| 在两版地图和植被指数预览里说明无效像元 | 0.0.615 首批 | tests/desktop.mjs 复查指数、抽样预览、两版影像和窗口布局。 |
| 按实际图幅对齐缩略图的无效纹理 | 0.0.616 首批 | tests/desktop.mjs 对照变化图、植被指数、缩略图、比较视图和窄窗口。 |
| 回车立即搜索尚未命中的正文 | 0.0.617 首批 | tests/desktop.mjs 对照输入与回车的请求数，保留已有键盘测试。 |
| 更快查找整句关键词 | 0.0.618 首批 | tests/desktop.mjs 检查粘贴、替换、一次输入多字和清空时发出的真实请求。 |
| 中文选词完成后查找对话 | 0.0.619 首批 | tests/desktop.mjs 和 docs/tasks/T124-report.md 核对输入法与不同输入方式下发出检索的时间。 |
| 小窗口也能看清地图下方的回答 | 0.0.620 首批 | ui/app/desktop.css 在 720 × 620 核对两行文字和卡片的可见边界。 |
| 小窗口保留导出提示和完整标题 | 0.0.621 首批 | tests/desktop.mjs 检查特殊点号说明和两版影像的按钮范围。 |
| 核对小窗口的地图和回答 | 0.0.622 首批 | tests/desktop.mjs 对照小窗口回答和变化量。 |
| 核对早期分区绘图层 | 0.0.623 首批 | tests/test_zone_drawing.py 对照空面、损坏环、越界和贴边地块。 |
| 旧分区图按原始地块核对位置 | 0.0.624 首批 | tests/test_zone_drawing_source.py 覆盖轮廓互换、平移、同面反向和重排。 |
| 分区旧图复核完成 | 0.0.625 首批 | tests/test_zone_drawing_restore.py 复查历史操作、文件和原输入字节。 |
| 按编号回读两张分区表 | 0.0.626 首批 | tests/test_saved_zone_tables.py 验证互换、损坏和多余的行。 |
| 重开时按原分区表核对读数 | 0.0.627 首批 | tests/test_saved_zone_readings.py 检查缺失、截断和地块互换，不读取影像成员。 |
| 分区表核对兼顾旧版写法 | 0.0.628 首批 | tests/test_first_zone_table.py 核对单双表差异和早期编号。 |
| 区分增加和减少数量的错配 | 0.0.629 首批 | tests/test_saved_change_classes.py 复查分类计数、总量及半数舍入。 |
| 区分前期和后期无效读数 | 0.0.630 首批 | tests/test_saved_change_validity.py 逐行核对两种列数、类别、面积和占比。 |
| 旧全图变化图复核完成 | 0.0.631 首批 | tests/test_first_change_grid.py、tests/test_legacy_change_restore.py 检查三列文件和版本操作。 |
| 过长消息不再丢失最后一句 | 0.0.632 首批 | ui/app/App.vue、ui/app/zh.ts 核对超限提示、保留正文和发送条件。 |
| 返回草稿时接着原来的位置改 | 0.0.633 首批 | ui/app/App.vue 复查草稿选区和缩短后发送。 |
| 保留完整输入并核对发送边界 | 0.0.634 首批 | tests/desktop.mjs 核对超长时不提交，2000 字符可用，选词不跳转。 |
| 搜索词太长时提醒缩短 | 0.0.635 首批 | tests/desktop.mjs 检查补充字符、保留末尾、请求次数和回车焦点。 |
| 搜索词可直接改短重查 | 0.0.636 首批 | tests/desktop.mjs 核对折叠、重新聚焦、提示引用和两条标题恢复。 |
| 长搜索词修正后可直接继续 | 0.0.637 首批 | docs/tasks/T130-report.md、tests/desktop.mjs 核对实际请求、晚到的正文和原对话。 |
| 按块读取已保存的浮点影像 | 0.0.638 首批 | tests/test_saved_index_pixels.py 核对边缘块、缺测、截断、常数、极值与均值。 |
| 早期均值也能对照原图 | 0.0.639 首批 | tests/test_legacy_index_pixels.py 复核合理范围内的错误结果、只读影像和新版快速路径。 |
| 旧版植被指数下载前复核 | 0.0.640 首批 | docs/tasks/T131-report.md 和 tests/test_legacy_index_mix.py 复查旧版均值冲突、文件字节与重做。 |
| 核对早期地图的实际落点 | 0.0.641 首批 | tests/test_saved_index_grid.py 核对平移、宽高不同的像元和没有统计表的旧图。 |
| 还原每版图实际使用的波段 | 0.0.642 首批 | tests/test_saved_index_bands.py 核对早期文件、手动复核、非默认校准和标签次序。 |
| 错位的旧地图不再用于下载 | 0.0.643 首批 | docs/tasks/T132-report.md 和 tests/test_legacy_index_restore.py 回放投影、位置、校准与原始文件取回。 |
| 早期地图改名后可再取回 | 0.0.644 首批 | tests/test_early_index_title.py 对照旧写入格式、默认值类型和后续项目格式。 |
| 先确认旧地图只改了标题 | 0.0.645 首批 | tests/test_early_title_view.py 检查布尔值、来源、意外字段和原始版本的可用性。 |
| 旧图改名后可以继续编辑 | 0.0.646 首批 | docs/tasks/T133-report.md 与 tests/test_early_title_history.py 复查旧文件、标题修改和继续编辑。 |
| 对比度主题下也能看到地图图例 | 0.0.647 首批 | tests/desktop.mjs 检查深色下图例配色和恢复普通主题后的边线。 |
| 对比度主题下也能辨认无效像元 | 0.0.648 首批 | tests/desktop.mjs 核对影像、卡片与图例三处纹理以及指数色带。 |
| 切换对比度主题后仍能读图 | 0.0.649 首批 | docs/tasks/T134-report.md 与 tests/desktop.mjs 复查图例和深浅主题切换。 |
| 其他模块 | 待迁或待核 | 五份独立样例已转入项目。旧测试中动态生成的 SHP、影像、测量和投影等案例仍需逐项对比。迁移清单覆盖入口不代表新旧数值已全部对齐。 |

## T02.06 对账细节

- 沿用归档 B 的 M0-02，对声明为 Sentinel-2A 的文件按 [Copernicus 波段表](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S2L2A.html#available-bands-and-data) 的对应值做精确匹配。B04 为 664.6 nm，B08 为 832.8 nm，内嵌 eo:bands 的单位为微米。未对其他平台套用该映射。
- 按原版 test_band_guide.py 的合成方法用 Rasterio 生成 15 份 GeoTIFF，均不提交。3 种 B04 层序 1、3、4 对应 B08 层序 2、2、1。中文、英文、标签字段和内嵌元数据 4 组均识别为红光 2、近红外 1。7 组歧义或冲突不自动选层。掩膜与空值样例第一层有效 256 个，最小 4，最大 259，均值 131.5，第二层无有效像元。首次 13 组通过，修复双重转义及掩膜页后 15 组通过。结果见本机 out/band-legacy.json。
- 沿用归档 geotiff 的 64 MiB 分块内存限制，本次还对展开后的布尔掩膜使用同一内存上限。当前仅读一幅多样本二维影像及可选的一幅同尺寸掩膜，支持未压缩、Deflate 和符合上述条件的 LZW 测试文件。输入原件整体保存在项目中，未满足大文件分块要求。
- 桌面用例见 tests/desktop.mjs 和本机 out/installed/bands.png、band-stats.png。统计按原始像元值计算，查询编号只返回编号位置，未将未知传感器的波段编号推定为光谱用途。

## 单景植被指数对账

- 归档 B 的 geotiff、band_guide 与 ndvi 提供网格上限、定标和分母误差判断。归档上限为 32 个波段、单边 16384、像元总数 16777216，0.0.124 改为内存预估和分块计算。像元面积范围为 1e-10 至 1e10 平方米。仅接收支持的米制投影、无旋转且北向上的 PixelIsArea 网格。
- 先合并原始 NoData、非有限值与文件掩膜，再逐层缩放和偏移。以 256 × 256 窗口求 (NIR − Red) / (NIR + Red)。分母绝对值须大于 4 倍 Float64 机器精度乘以两个已定标信号及偏移的最大绝对值。单独记录无效类别和零分母，按所有有效值求和。浮点输出以 NaN 标记无效位置。预览色带对 −1 至 1 之外的值显示端点色。
- 用 Rasterio 重读 6 组输入及导出文件并独立复算，检查网格、坐标系、空值、逐像元结果。最大绝对差均为 0。3 组归档层序的均值分别为 1/3、−0.2、−0.6。其余为 160 × 112 的合成测区、掩膜及分波段定标。证据为本机 out/ndvi-compare.json。未验证真实产品定标与大影像。
- 本地安装包仅含已登记的 TIFF 读写库。交叉检查调用另一环境的 Rasterio 读取合成文件，不在产品内引入该依赖。

## 平面四参数对账

- 归档 B 的 survey_points 限定至多 10000 行，控制点与独立检查点各至少 3 个。源与参考平面分别对两组点检查分布，沿用归档 survey 的最大奇异值、最小与最大奇异值之比下限 1e-6，尺度下限 1e-10。数值退化判定与外业精度标准无关。
- 按归档合成点对重建 4 个控制点、5 个检查点。以独立矩阵最小二乘法核对平移、尺度、转角、线性系数及高程平移，相对差最大约 1.04e-11，逐检查点的平面分量差最大约 1.14e-13 米，详见本机 out/survey-compare.json。检查点平面均方根误差约 0.0300533 米。未作实测精度结论。
- M0 的 degrees_as_metres 和 reference_swapped 已通过八列点表入口检查。分别定位到源点疑似经纬度及参考点东、北方向疑似颠倒。桌面试验以一组独立的 8 点表验证外推点位置和距离，证据为本机 out/installed/survey-fit.png 和 survey-residuals.png。

## 矢量面积口径

普通查询按最短距离选取整块地，包含相切。缓冲区分析使用每象限 64 段的合并缓冲区，以正面积交集计入，面积平衡沿用归档算法的数值误差检查。只提供探索结果。
