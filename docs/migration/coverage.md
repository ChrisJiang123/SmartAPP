# 迁移清单逐项核对

[盘点清单](inventory.md) 中需要迁移或改造的 47 项各列一条可运行的核对路径。源模块可能由多个文件共同承担，表中列出主要实现及一项代表测试。同一能力共用命令。数值比对进度与已知差异见[迁移报告](report.md)，本表只核对实现与测试的对应关系。

在 Python 3.12 开发环境运行 `python tools/check_inventory_calls.py`。工具会运行下表的代表测试。每项至少有一条通过的用例同时进入所列模块的函数并获得相应命令的成功返回，才计为核实。方案模板一行核对命令说明及其编号，其余行核对命令返回状态。若一个用例只涉及模块，另一个用例只调用命令，两者不能合并为一次核实。命令报错或仍在追问时不计入完成记录。数值和拒绝原因由具体用例另行检查。

| 归档条目 | 当前实现 | 核对入口 | 代表测试 | 适用范围与不足 |
|---|---|---|---|---|
| tests/ | tests/test_command_phrases.py | gis.buffer | tests/test_command_phrases.py | 复测调用入口，旧后端测试仍按能力迁移 |
| bench/ | tests/replay_coordinates.py | crs.project | tests/test_replay_coordinates.py | 坐标正反例另存新项目，语言样例见回放文档 |
| examples/ | tests/replay_points.py | gis.buffer | tests/test_replay_points.py | 只迁移点表和地块，合同与工艺样板不当作项目 |
| core/sg_agent/area_units.py | core/sa_agent/area_units.py | gis.buffer | tests/test_area_display.py | 显示换算不改变原始面积 |
| core/sg_agent/checkpoints.py | core/sa_tools/project.py | project.lineage | tests/test_lineage.py | 用项目版本与分支取代旧检查点 |
| core/sg_agent/distance.py | core/sa_spec/distance.py | gis.buffer | tests/test_radius_request.py | 距离按米核对并保留原话 |
| core/sg_agent/revision.py | core/sa_agent/revision.py | gis.buffer | tests/test_gis_origins.py | 半径和显示单位修改后按轮次区分来源 |
| core/sg_crs/projected.py | core/sa_crs/plane.py | crs.project | tests/test_projection_preflight.py | 受支持坐标系内核对轴角色与登记范围 |
| core/sg_crs/zones.py | core/sa_crs/zones.py | crs.suggest | tests/test_six_advice.py | 三度带和六度带取分带与登记范围的交集 |
| core/sg_data/formats.py | core/sa_data/formats.py | data.check | tests/test_formats.py | 核对输入类型和标识符，输出文件另做回读 |
| core/sg_spec/parameter_sources.py | core/sa_spec/provenance.py | project.lineage | tests/test_origins.py | 仅对照已保存版本，旧项目不做原位升级 |
| core/sg_spec/plan_contract.py | core/sa_spec/models.py | gis.buffer | tests/test_cli_catalog.py | 按当前命令核对输入输出，未复现旧方案导入 |
| smartgis/area_units.py | core/sa_agent/area_units.py | gis.buffer | tests/test_area_display.py | 原始交付仍用平方米 |
| smartgis/band_guide.py | core/sa_data/bands.py | rs.bands | tests/test_bands.py | 核对元数据与有效像元统计 |
| smartgis/band_labels.py | core/sa_data/band_labels.py | rs.bands | tests/test_bands.py | 核对标签与冲突，不套用未知传感器定标 |
| smartgis/buffer_geometry.py | core/sa_data/buffer_geometry.py | gis.buffer | tests/test_partition.py | 按地块核对覆盖及剩余面积 |
| smartgis/change_table.py | core/sa_data/pixel_table.py | rs.change | tests/test_pixel_table.py | 有效与缺测像元全图对账 |
| smartgis/crs_roles.py | core/sa_crs/roles.py | gis.buffer | tests/test_crs_roles.py | 区分输入和计算投影，阻止角色冲突 |
| smartgis/csv_reading.py | core/sa_data/csv_points.py | data.check | tests/test_csv_points.py | 按原始字节核对列名与编码 |
| smartgis/delivery.py | core/sa_data/result_archive.py | survey.archive | tests/test_survey_bundle.py | 复算及回读仅用于探索核对，正式交付合同待办 |
| smartgis/distance.py | core/sa_spec/distance.py | gis.buffer | tests/test_radius_alternatives.py | 核对可用候选，说明越界值 |
| smartgis/engine.py | core/sa_agent/work.py | project.audit | tests/test_portable_history.py | 通过本机命令执行并保留撤销分支，旧交互不带入 |
| smartgis/formats.py | core/sa_data/sample.py | gis.near | tests/test_gis.py | 用合成地块和点检查距离边界 |
| smartgis/geopackage.py | core/sa_data/geopackage.py | data.gpkg_catalog | tests/test_geopackage.py | 核对只读图层目录，面几何另行检查 |
| smartgis/geotiff.py | core/sa_data/bands.py | rs.bands | tests/test_bands.py | 仅限支持的单景组织和压缩方式 |
| smartgis/input_files.py | core/sa_data/archive.py | data.unpack | tests/test_archive_choices.py | 只读解包，明确指定文件角色 |
| smartgis/ndvi.py | core/sa_data/ndvi.py | rs.ndvi | tests/test_ndvi.py | 单景指数及无效像元处理 |
| smartgis/ndvi_table.py | core/sa_data/result_archive.py | rs.ndvi_archive | tests/test_ndvi_archive.py | 单景统计文件与保存的栅格对照 |
| smartgis/pair_grid.py | core/sa_data/change.py | rs.check_pair | tests/test_pair_inspection.py | 先比对网格与定标，未执行自动配准 |
| smartgis/parameter_sources.py | core/sa_agent/raster_origins.py | rs.change | tests/test_origins.py | 核对对话与补答，旧模板参数不直接导入 |
| smartgis/parcel_geometry.py | core/sa_data/parcel_geometry.py | data.parcel_check | tests/test_parcel_check.py | 重叠、无效环及坐标检查 |
| smartgis/parcel_ids.py | core/sa_data/parcel_ids.py | data.parcel_check | tests/test_parcel_check.py | 编号要求依赖任务，分区须有原始编号 |
| smartgis/plan_contract.py | core/sa_tools/registry.py | gis.buffer | tests/test_cli_catalog.py | 中文请求和命令行共用模型，旧方案兼容入口不带入 |
| smartgis/plan_templates.py | core/sa_tools/description.py | gis.buffer | tests/test_command_descriptions.py | 输入角色、单位及默认值说明，缺少参数先追问 |
| smartgis/projected_crs.py | core/sa_crs/points.py | crs.project | tests/test_projection_preflight.py | 检查输入量级和转换目标 |
| smartgis/projection_guide.py | core/sa_crs/guide.py | gis.buffer_projection | tests/test_buffer_guide.py | 按共同范围和半径推荐，未默认采用 |
| smartgis/radius_request.py | core/sa_agent/radius_request.py | gis.buffer | tests/test_radius_alternatives.py | 区分缺失单位和多个候选 |
| smartgis/raster.py | core/sa_data/change.py | rs.change | tests/test_change.py | 定标差值、分类和原始阈值 |
| smartgis/run_store.py | core/sa_tools/project.py | project.audit | tests/test_project_audit.py | 核对保存的版本、原件和文件，未复用旧作业库 |
| smartgis/site_columns.py | core/sa_data/csv_points.py | gis.buffer | tests/test_site_columns.py | 按角色选取编号、东坐标和北坐标 |
| smartgis/survey.py | core/sa_data/survey.py | survey.fit | tests/test_survey.py | 四参数拟合与独立检核，未作达标判断 |
| smartgis/survey_basis.py | core/sa_agent/survey_basis.py | survey.fit | tests/test_survey_requests.py | 核对公共投影和高程基准 |
| smartgis/survey_points.py | core/sa_data/survey.py | survey.fit | tests/test_survey_check.py | 八列点表与点组校验 |
| smartgis/survey_review.py | core/sa_data/survey_review.py | survey.archive | tests/test_survey_bundle.py | 复核分布、外推和残差 |
| smartgis/vector.py | core/sa_data/parcels.py | gis.buffer_archive | tests/test_buffer_archive.py | 核对面积表及覆盖面和未覆盖面 |
| smartgis/zonal.py | core/sa_data/zonal.py | rs.zonal | tests/test_zonal_oracle.py | 核对像元中心归属、共享边界和编号顺序 |
| smartgis/zonal_table.py | core/sa_data/zonal.py | rs.zonal | tests/test_zonal_coverage.py | 核对地块内外像元及面积 |
