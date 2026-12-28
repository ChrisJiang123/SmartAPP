# K18-01 迁移盘点

- archive-before-smartapp · 7dae3cae791b6ab480a9dd71bd37248ef4a01c1e
- archive/wip · e502060a96dbda1836e3df7ef52e7b789ce6cdc7

首批取距离单位、原始闭合环校验、米制缓冲并集、面积换算。仅做整块距离查询。距离以最近边界为准，显示整块平面面积，另列预览缓冲区。旧版切分面积口径留到 T02。

版本 A 为归档标签，B 为暂存分支。同路径优先检查 B，测试为同名或相关测试文件线索，未代表测试已通过。只查界面目录名，不读取其内容。

|模块|版本|用途|去向|理由|测试线索|直接依赖|目标|
|---|---|---|---|---|---|---|---|
|smartgis/web/|AB|旧界面及 showcase|不搬|独立重建|待筛选|不引入|—|
|ui/|B|界面|不搬|独立重建|待筛选|不引入|—|
|apps/|B|应用入口|不搬|独立重建|待筛选|不引入|—|
|workers/|B|旧执行环境|不搬|独立重建|待筛选|不引入|—|
|tools/|AB|旧构建、检查和发布|不搬|独立重建|待筛选|不引入|—|
|tests/|AB|后端算法测试及旧界面测试|改后搬|仅保留后端用例，排除界面及启动脚本|待筛选|不引入|tests / bench|
|bench/|B|坐标与对话样例|改后搬|仅保留后端用例，排除界面及启动脚本|待筛选|不引入|tests / bench|
|examples/|AB|点表、地块|改后搬|仅保留后端用例，排除界面及启动脚本|待筛选|不引入|tests / bench|
|core/__init__.py|B|旧包入口|不搬|独立重建|待筛选|不引入|—|
|core/sg_agent/__init__.py|B|工单和规划层|不搬|旧协议或交互层|无直接同名测试|无|—|
|core/sg_agent/area_units.py|B|缓冲工艺的面积显示单位|搬|纯计算或词表，适配类型|test_area_units|re, typing|sa_agent|
|core/sg_agent/checkpoints.py|B|当前对话内的缓冲参数修改|改后搬|分离契约与执行，复核阈值|test_revision_checkpoints|area_units, collections, collections.abc, core.sg_spec.parameter_sources, core.sg_spec.plan_contract, re, revision, secrets, threading, typing|sa_agent|
|core/sg_agent/distance.py|B|缓冲半径的十进制换算|搬|纯计算或词表，适配类型|test_distance|decimal, re|sa_agent|
|core/sg_agent/revision.py|B|在调用方核对当前工艺后，识别单项半径或面积显示单位修改|改后搬|分离契约与执行，复核阈值|test_core_revision, test_plan_revision, test_revision_checkpoints|area_units, distance, re, typing|sa_agent|
|core/sg_crs/__init__.py|B|产品线坐标、投影与基准核对|不搬|旧协议或交互层|无直接同名测试|无|—|
|core/sg_crs/projected.py|B|投影适用范围和东坐标带号核对|改后搬|分离契约与执行，复核阈值|test_projected_crs|dataclasses, math|sa_crs|
|core/sg_crs/zones.py|B|候选分带与 EPSG 登记外接框的交集|搬|纯计算或词表，适配类型|test_core_zones, test_grid_zones|collections.abc, projected, typing|sa_crs|
|core/sg_data/__init__.py|B|产品线数据读写、目录与预检|不搬|旧协议或交互层|无直接同名测试|无|—|
|core/sg_data/formats.py|B|通用 CSV 写出、标识符和 GeoJSON 文件解码|改后搬|分离契约与执行，复核阈值|test_core_formats, test_formats|collections.abc, core.sg_spec.plan_contract, csv, io, json, typing|sa_data|
|core/sg_llm/__init__.py|B|模型网关|不搬|旧协议或交互层|无直接同名测试|无|—|
|core/sg_spec/__init__.py|B|产品线共用数据模型与校验契约|不搬|旧协议或交互层|无直接同名测试|无|—|
|core/sg_spec/parameter_sources.py|B|可复用方案与本次文件的参数来源结构|改后搬|分离契约与执行，复核阈值|test_pair_parameters, test_parameter_sources|pydantic, typing|sa_agent|
|core/sg_spec/plan_contract.py|B|离线规划和方案导入共用的请求、问题、结果结构及规范编码|改后搬|分离契约与执行，复核阈值|test_plan_constraints, test_plan_revision, test_plan_templates|collections.abc, hashlib, json, parameter_sources, pydantic, typing|sa_tools / sa_engine|
|smartgis/__init__.py|AB|SmartGIS 独立单机工作室|不搬|旧协议或交互层|无直接同名测试|无|—|
|smartgis/agent_document.py|B|校验 agent.json 并与本机结果比较，不调用规划器或执行器|不搬|旧协议或交互层|test_agent_document, test_agent_export, test_agent_history|agent_record, base64, parameter_sources, plan_contract, pydantic, typing, zh_cn|—|
|smartgis/agent_import.py|AB|预检成果中的 agent.json|不搬|旧协议或交互层|test_agent_document, test_agent_export, test_agent_history|VERSION, agent_document, plan_contract, planner|—|
|smartgis/agent_record.py|B|本机模板与导入文件共用的 Agent 记录|不搬|旧协议或交互层|test_agent_document, test_agent_export, test_agent_history|VERSION, json, parameter_sources, plan_contract, pydantic, typing, zh_cn|—|
|smartgis/area_units.py|AB|缓冲覆盖面积的显示单位|搬|纯计算或词表，适配类型|test_area_units|collections.abc, core.sg_agent.area_units, typing|sa_agent|
|smartgis/band_guide.py|AB|单景 NDVI 层目录、定标和候选波段|改后搬|分离契约与执行，复核阈值|test_band_binding, test_band_guide, test_band_labels|band_labels, geotiff, math, numpy, plan_contract, rasterio.io, rasterio.windows, typing, zh_cn|sa_data|
|smartgis/band_labels.py|B|从当前影像的完整标签寻找唯一波段，不读取像元、猜测文件名或自动更改层序|搬|纯计算或词表，适配类型|test_band_binding, test_band_guide, test_band_labels|collections.abc, dataclasses, decimal, json, re, unicodedata, zh_cn|sa_data|
|smartgis/buffer_geometry.py|B|对已核对的米制图层做一次缓冲并集与逐块切分|改后搬|分离契约与执行，复核阈值|test_buffer_balance, test_buffer_contract, test_buffer_delivery|collections.abc, math, plan_contract, shapely, shapely.geometry, shapely.geometry.base, typing, zh_cn|sa_data|
|smartgis/change_table.py|B|双时相全图有效性分区|改后搬|分离契约与执行，复核阈值|test_change_contract, test_change_delivery|collections.abc, plan_contract, typing, zh_cn|sa_qc / sa_report|
|smartgis/clarify.py|AB|离线规划前的可解释拒绝规则|不搬|旧协议或交互层|test_clarify|collections.abc, distance, re, typing, zh_cn|—|
|smartgis/crs_roles.py|B|从已规范化的中文需求定位 EPSG 声明，不推断角色或验证投影可用性|改后搬|分离契约与执行，复核阈值|test_crs_declarations, test_crs_prompt, test_crs_roles|re, typing|sa_crs|
|smartgis/csv_reading.py|AB|CSV 点表的单次读取选项|改后搬|分离契约与执行，复核阈值|test_csv_contract, test_csv_reading, test_csv_report|codecs, collections.abc, copy, plan_contract, typing, zh_cn|sa_data|
|smartgis/delivery.py|AB|写入作业前用已确认的方案核对计算成果|改后搬|分离契约与执行，复核阈值|test_buffer_delivery, test_change_delivery, test_delivery|area_units, band_guide, buffer_geometry, change_table, collections, collections.abc, csv, formats, geopackage, geotiff, io, itertools, math, ndvi, ndvi_table, numpy, numpy.typing, plan_contract, planner, projection_guide, raster, rasterio.io, survey_points, survey_review, typing, vector, zh_cn, zonal, zonal_table|sa_qc / sa_report|
|smartgis/distance.py|AB|工作室与连续对话共用距离规则，保留旧接口和错误文字|搬|纯计算或词表，适配类型|test_distance|core.sg_agent, core.sg_agent.distance|sa_agent|
|smartgis/engine.py|AB|限定执行器和本地存储|改后搬|分离契约与执行，复核阈值|无直接同名测试|area_units, band_guide, band_labels, change_table, codecs, collections.abc, csv_reading, datetime, delivery, formats, functools, geopackage, geotiff, input_files, io, ndvi, pair_grid, parameter_sources, plan_contract, planner, pydantic, raster, run_store, site_columns, survey, threading, types, typing, vector, zh_cn, zipfile, zonal|sa_tools / sa_engine|
|smartgis/formats.py|AB|工作室文件接口、内置样例和预览结果|改后搬|分离契约与执行，复核阈值|test_core_formats, test_formats|collections.abc, core.sg_data, core.sg_data.formats, plan_contract, typing, zh_cn|sa_data|
|smartgis/geopackage.py|AB|内存只读 GeoPackage|改后搬|分离契约与执行，复核阈值|test_geopackage|collections.abc, contextlib, math, parcel_geometry, plan_contract, pydantic, pyproj, pyproj.exceptions, re, shapely, shapely.geometry, sqlite3, typing, zh_cn|sa_data|
|smartgis/geotiff.py|AB|单文件 GeoTIFF 的本地解码、投影检查和分窗读取|改后搬|分离契约与执行，复核阈值|无直接同名测试|collections.abc, contextlib, math, numpy, numpy.typing, plan_contract, projected_crs, rasterio, rasterio.crs, rasterio.io, rasterio.transform, rasterio.windows, typing, zh_cn|sa_data|
|smartgis/input_files.py|B|作业输入的角色与传输检查|改后搬|分离契约与执行，复核阈值|test_delivery_inputs, test_input_contract, test_input_roles|base64, binascii, collections.abc, plan_contract, zh_cn|sa_data|
|smartgis/ndvi.py|AB|单景多波段影像的 NDVI 计算|改后搬|分离契约与执行，复核阈值|test_ndvi, test_ndvi_contract, test_ndvi_delivery|band_guide, collections.abc, formats, geotiff, itertools, math, ndvi_table, numpy, numpy.typing, planner, rasterio.io, rasterio.transform, rasterio.windows, typing, zh_cn|sa_data|
|smartgis/ndvi_table.py|B|NDVI 全图像元分区|改后搬|分离契约与执行，复核阈值|test_ndvi, test_ndvi_contract, test_ndvi_delivery|collections.abc, plan_contract, typing, zh_cn|sa_qc / sa_report|
|smartgis/pair_grid.py|B|双时相影像的网格、定标和波段描述|改后搬|分离契约与执行，复核阈值|test_pair_contract, test_pair_inspection, test_pair_parameters|collections.abc, geotiff, plan_contract, rasterio.io, typing, zh_cn|sa_data|
|smartgis/parameter_sources.py|AB|把可复用方案的取值依据与本次文件提供的证据分开记录|改后搬|分离契约与执行，复核阈值|test_pair_parameters, test_parameter_sources|collections.abc, core.sg_spec.parameter_sources, typing, zh_cn|sa_agent|
|smartgis/parcel_geometry.py|AB|地块面输入检查|改后搬|分离契约与执行，复核阈值|test_parcel_contract, test_parcel_integrity, test_parcel_selection|math, numpy, plan_contract, shapely, shapely.geometry, shapely.geometry.base, zh_cn|sa_data|
|smartgis/parcel_ids.py|AB|地块编号校验|搬|纯计算或词表，适配类型|test_parcel_contract, test_parcel_integrity, test_parcel_selection|formats, plan_contract, typing, zh_cn|sa_data|
|smartgis/plan_contract.py|B|旧工作室的方案兼容入口，与产品线内核共用类型及异常|改后搬|分离契约与执行，复核阈值|test_plan_constraints, test_plan_revision, test_plan_templates|core.sg_spec.parameter_sources, core.sg_spec.plan_contract|sa_tools / sa_engine|
|smartgis/plan_templates.py|B|离线方案的模板、输入角色和交付文件|改后搬|分离契约与执行，复核阈值|test_plan_constraints, test_plan_revision, test_plan_templates|area_units, collections.abc, copy, math, parameter_sources, plan_contract, typing, zh_cn|sa_tools / sa_engine|
|smartgis/planner.py|AB|中文任务编译器|不搬|旧协议或交互层|无直接同名测试|VERSION, area_units, clarify, collections.abc, crs_roles, distance, parameter_sources, plan_contract, plan_templates, projected_crs, pyproj, pyproj.exceptions, radius_request, re, survey_basis, typing, unicodedata, zh_cn|—|
|smartgis/projected_crs.py|B|投影基础检查，依赖本机 EPSG 登记库，不读取栅格或调用规划器|改后搬|分离契约与执行，复核阈值|test_projected_crs|core.sg_crs, plan_contract, pyproj, pyproj.exceptions, zh_cn|sa_crs|
|smartgis/projection_guide.py|AB|本地 EPSG 投影带候选|改后搬|分离契约与执行，复核阈值|test_core_projection, test_projection_contract, test_projection_guide|collections.abc, core.sg_crs.zones, functools, math, planner, pyproj.database, pyproj.enums, pyproj.exceptions, re, typing, zh_cn|sa_crs|
|smartgis/radius_request.py|B|缓冲半径的原句复核与候选改写|改后搬|分离契约与执行，复核阈值|test_radius_declarations, test_radius_request|clarify, distance, plan_contract, re, unicodedata, zh_cn|sa_agent|
|smartgis/raster.py|AB|双时相像元差值|改后搬|分离契约与执行，复核阈值|test_raster_validity|change_table, collections.abc, formats, geotiff, numpy, numpy.typing, pair_grid, plan_templates, planner, rasterio.io, rasterio.transform, rasterio.windows, typing, zh_cn, zonal, zonal_table|sa_data|
|smartgis/run_store.py|B|本机作业库|改后搬|分离契约与执行，复核阈值|test_run_store|agent_record, collections.abc, contextlib, hashlib, io, json, pathlib, plan_contract, sqlite3, typing, zh_cn, zipfile, zlib|sa_tools / sa_engine|
|smartgis/server.py|AB|仅在本机回环运行|不搬|旧协议或交互层|无直接同名测试|VERSION, agent_document, agent_import, argparse, clarify, collections.abc, core.sg_agent.checkpoints, csv_reading, datetime, engine, fastapi, fastapi.exceptions, fastapi.responses, fastapi.routing, geopackage, hashlib, hmac, json, os, pair_grid, pathlib, plan_contract, plan_templates, planner, pydantic, re, run_store, secrets, socket, starlette.middleware.base, sys, threading, typing, uvicorn, webbrowser, zh_cn|—|
|smartgis/site_columns.py|AB|只为本次缓冲分析选择点表列|改后搬|分离契约与执行，复核阈值|test_site_columns, test_site_csv|collections.abc, csv, csv_reading, formats, io, math, plan_contract, pydantic, re, typing, zh_cn|sa_data|
|smartgis/survey.py|AB|控制点仅供拟合，误差指标仅由独立检查点产生|改后搬|分离契约与执行，复核阈值|test_survey_basis, test_survey_contract, test_survey_csv|collections.abc, csv_reading, formats, numpy, numpy.typing, parameter_sources, plan_contract, planner, pyproj.exceptions, shapely, shapely.geometry, survey_points, typing, zh_cn|packs/survey|
|smartgis/survey_basis.py|B|八列测绘点表的基准声明|改后搬|分离契约与执行，复核阈值|test_survey_basis, test_survey_contract, test_survey_csv|clarify, crs_roles, plan_contract, re, typing, unicodedata, zh_cn|packs/survey|
|smartgis/survey_points.py|B|八列测绘点表|改后搬|分离契约与执行，复核阈值|test_survey_basis, test_survey_contract, test_survey_csv|csv, csv_reading, formats, io, math, plan_contract, typing, zh_cn|packs/survey|
|smartgis/survey_review.py|B|交付前依据读入的源点组复核凸包、逐点分布和预览，不调用测绘分析器|改后搬|分离契约与执行，复核阈值|test_survey_basis, test_survey_contract, test_survey_csv|collections.abc, numpy, plan_contract, shapely, shapely.errors, shapely.geometry, survey_points|packs/survey|
|smartgis/vector.py|AB|对米制投影内的缓冲区求并集，以唯一地块为单位计量|改后搬|分离契约与执行，复核阈值|test_vector_declarations, test_vector_inspection|area_units, buffer_geometry, collections.abc, csv_reading, formats, geopackage, io, itertools, numpy, parcel_geometry, parcel_ids, planner, projection_guide, pyogrio, pyproj, shapely, shapely.geometry, shapely.geometry.base, shapely.ops, site_columns, typing, zh_cn|sa_data|
|smartgis/zh_cn.py|B|SmartGIS 中文界面和成果说明|不搬|旧协议或交互层|无直接同名测试|typing|—|
|smartgis/zonal.py|AB|地块像元统计|改后搬|分离契约与执行，复核阈值|test_zonal, test_zonal_contract, test_zonal_delivery|collections, dataclasses, formats, math, numpy, numpy.typing, planner, projection_guide, rasterio.io, rasterio.windows, shapely, shapely.geometry, shapely.geometry.base, vector, zh_cn, zonal_table|sa_data|
|smartgis/zonal_table.py|B|地块统计的结果结构与交付字段|改后搬|分离契约与执行，复核阈值|test_zonal, test_zonal_contract, test_zonal_delivery|collections.abc, formats, typing, zh_cn|sa_qc / sa_report|
