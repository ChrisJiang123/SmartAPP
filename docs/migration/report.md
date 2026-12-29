# 后端迁移对账

截至 2026-12-29，按 [清单](inventory.md) 分批核实。用本机合成输入，不上传原始数据或运行目录。

| 能力 | 当前结果 | 证据与范围 |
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
