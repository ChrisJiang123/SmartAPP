# 按归档条目复查迁移结果

与[迁移入口](coverage.md)按原始路径逐项对应。使用 `python tools/replay_migration.py --archive "<只读仓库目录>"`。环境与复查方法见[测试对照清单](test-matrix.md)。每行至少核对当前的命令和代表测试。除三项测试资产和方案说明外，每行还检查三种说法。表中另列一组相关复查，列为 inventory 时只依赖当前入口的代表用例和适用的说法检查。

“原算法”指用相同输入执行归档函数，比较列出的结果。“原测试”指复跑归档断言或按新接口改写的指定断言。“原样例”指使用归档参数、场景或生成器核对当前结果。“当前检查”只证明所列范围的行为，尚未直接对照原算法。“清单”核实文件与测试函数的对应关系。每行只列一种依据，均不能代表全部历史行为一致。

汇总中的 `checksPassed` 仅表示本行各项检查进程均正常完成。无论检查是否通过，`questions` 中的[待决定事项](../questions.md)均单独保留。已知差异、材料范围及其他对比结果见[对账报告](report.md)。

| 归档条目 | 方式 | 复查组 | 待决定 | 已核范围与限制 |
|---|---|---|---|---|
| tests/ | 清单 | tools/check_backend_tests.py | — | 两个归档的文件、测试函数和变更，不据此推断函数通过。 |
| bench/ | 原样例 | tests/replay_pinned_samples.py | — | 按归档样本核对 12 组坐标和 150 句指令，重开当前项目，未载入旧评测运行器。 |
| examples/ | 原样例 | tests/replay_pinned_samples.py | — | 转换两份归档点表和地块，未导入旧项目和合同。 |
| core/sg_agent/area_units.py | 原测试 | tools/replay_migrated.py | 5 | 原单位解析和修改断言。重复指定单位时的版本行为待决定。 |
| core/sg_agent/checkpoints.py | 原样例 | tests/replay_checkpoint_history.py | 5 | 连续修改、撤销、拒绝与独立前序版本。另测原撤销表达式。未复用旧版令牌和项目库。 |
| core/sg_agent/distance.py | 原测试 | tools/replay_migrated.py | — | 原单位和修订测试中的距离换算。 |
| core/sg_agent/revision.py | 原测试 | tools/replay_migrated.py | 5 | 复跑原修订解析，重复单位的保存方式单列。 |
| core/sg_crs/projected.py | 原测试 | tools/replay_migrated.py | — | 原投影检查断言。投影精度另按 PROJ 核对。 |
| core/sg_crs/zones.py | 原测试 | tools/replay_migrated.py | — | 原三度带和六度带的分带断言。 |
| core/sg_data/formats.py | 原算法 | tests/replay_point_table.py | — | 原编号校验及点表规范化，另复跑原格式断言。 |
| core/sg_spec/parameter_sources.py | 原算法 | tests/replay_parameter_records.py | — | 归档参数校验器及指定来源测试。当前版本另存原句和轮次。 |
| core/sg_spec/plan_contract.py | 原算法 | tests/replay_plane.py | — | 按原序列化规则读取四参数结果，未导入旧方案。 |
| smartgis/area_units.py | 原样例 | tools/replay_parameters.py | 5 | 首次请求的单位和拒绝条件，重复修改另核。 |
| smartgis/band_guide.py | 原测试 | tests/replay_band_guide.py | — | 原影像和标签，波长及标签冲突。 |
| smartgis/band_labels.py | 原测试 | tools/replay_migrated.py | — | 复跑原标签检查断言。 |
| smartgis/buffer_geometry.py | 原测试 | tools/replay_migrated.py | — | 原几何合同及边界断言。 |
| smartgis/change_table.py | 原测试 | tests/replay_change.py | — | 原变化表断言，独立回读面积和像元数。 |
| smartgis/crs_roles.py | 原测试 | tools/replay_migrated.py | — | 复跑坐标系角色声明。 |
| smartgis/csv_reading.py | 原算法 | tests/replay_point_table.py | — | 原编码解析器的文本摘要、转码、歧义及拒绝。 |
| smartgis/delivery.py | 原算法 | tests/replay_plane.py | — | 原核对函数逐一读取当前四参数检查包中的三份文件。正式交付合同另做。 |
| smartgis/distance.py | 原样例 | tools/replay_parameters.py | — | 原距离参数、拒绝和追问。 |
| smartgis/engine.py | 原算法 | tests/replay_export_review.py | — | 按五类任务核对导出成员的长度与摘要，未搬旧对话循环。 |
| smartgis/formats.py | 原样例 | tests/replay_professional.py | — | 采用原数据生成器和指定的独立读回断言。 |
| smartgis/geopackage.py | 原测试 | tests/replay_geopackage.py | — | 目录和选层、编号字段及文件错误。 |
| smartgis/geotiff.py | 原样例 | tests/replay_pair.py | — | 两期网格与定标元数据，不含其他栅格组织。 |
| smartgis/input_files.py | 原算法 | tests/replay_inputs.py | — | 对照归档解码后的原件长度、内容和错误拒绝，另检查附件角色。 |
| smartgis/ndvi.py | 原测试 | tests/replay_index.py | — | 原单景有效性和指数断言与窗口统计。 |
| smartgis/ndvi_table.py | 原测试 | tools/replay_migrated.py | — | 复跑原指数表格测试。 |
| smartgis/pair_grid.py | 原样例 | tests/replay_pair.py | — | 原两期输入的网格和定标冲突。 |
| smartgis/parameter_sources.py | 原算法 | tests/replay_parameter_records.py | — | 半径委托和修改、共用与独立投影、高程基准。没有明确距离时当前追问。 |
| smartgis/parcel_geometry.py | 原算法 | tests/replay_vector_geometry.py | 7 | 原面积判别和七组相交判断，其中一组不同。 |
| smartgis/parcel_ids.py | 原算法 | tests/replay_parcel_identifiers.py | 6 | 比对两种计算的 24 组 GeoJSON 编号取值与拒绝，另见地理数据库检查。编号和 name 有 4 项差异。 |
| smartgis/plan_contract.py | 原测试 | tools/replay_migrated.py | — | 复跑旧字段校验，不含旧方案格式。 |
| smartgis/plan_templates.py | 原样例 | tests/replay_template_exports.py | — | 按五个模板检查输入角色、参数键及导出文件。未载入旧方案，预设值不直接带入。 |
| smartgis/projected_crs.py | 原算法 | tests/replay_projection_guide.py | 8 | 187 种投影的范围内外点和墨卡托边界。太平洋投影有两项超界东坐标的处理不同。 |
| smartgis/projection_guide.py | 原测试 | tests/replay_projection_guide.py | — | 原候选分带、半径和超出范围的拒绝断言。 |
| smartgis/radius_request.py | 原样例 | tools/replay_parameters.py | — | 单位、多个候选及冲突提示。 |
| smartgis/raster.py | 原测试 | tests/replay_raster_validity.py | — | 原掩膜、有效性和分区断言。 |
| smartgis/run_store.py | 原算法 | tests/replay_export_review.py | — | 核对压缩包内容及 73 种损坏情形，临时补齐旧检查所需元数据。另用原测试的 15 项错配和 4 项写入故障复核现有项目，未复用旧项目库。 |
| smartgis/site_columns.py | 原算法 | tests/replay_point_table.py | — | 原点表选列、摘要、行列错误及取值。 |
| smartgis/survey.py | 原算法 | tests/replay_plane.py | — | 68 组平面解算、逐点残差和统计。 |
| smartgis/survey_basis.py | 原测试 | tools/replay_migrated.py | — | 复跑测绘基准识别断言。 |
| smartgis/survey_points.py | 原算法 | tests/replay_survey_table.py | — | 原点组、编号、角色和六个分量，另核对错误行列。 |
| smartgis/survey_review.py | 原算法 | tests/replay_plane.py | — | 用原判断核对导出检查点和控制范围，含末行变动。 |
| smartgis/vector.py | 原测试 | tests/replay_balance.py | 6 | 覆盖面积对账。缺原始编号的选择单列。 |
| smartgis/zonal.py | 原测试 | tests/replay_zonal.py | — | 原像元归属、边界和跨窗口统计。 |
| smartgis/zonal_table.py | 原测试 | tests/replay_zonal.py | — | 原分区明细的逐行读回，不含旧服务端交付过程。 |
