# 23 开源组件与许可证

> 核对日期：2026-12-27。方法：读取 GitHub 仓库许可证文件和 PyPI 元数据。
> 这是工程筛查，不是法律意见。发布前由法务复核（HC-10）。版本升级后要重新核对。

## 1. 规则

| 类别 | 规则 |
|---|---|
| MIT、BSD、Apache-2.0、公共领域、CeCILL-B | 可以随包分发，附声明 |
| LGPL | 动态链接或独立 Python 包形式可用；用户能替换；附声明和获取源码的方法 |
| MPL、EUPL | 逐个评估，默认不用 |
| GPL、AGPL | **不进安装包，不作必需依赖，不在进程内链接**；只能用于测试环境对照 |
| 非商用、仅研究 | 禁止随产品分发；禁止用于训练随产品发布的模型 |
| 专用模型许可证 | 用户确认条款后才能用 |

CI 每次构建都生成 SBOM，出现未登记或禁用许可证即失败。

## 2. 已核对可用

| 组件 | 版本（PyPI） | 许可证 | 用途 |
|---|---|---|---|
| **openai/codex 引擎** | 0.180.0（npm） | Apache-2.0，附 NOTICE（含 Ratatui，MIT） | 对话引擎；2026-12-28 核对。随包附许可证与 NOTICE；不使用 Codex、OpenAI 的名称和标志；Windows 包内的附带程序逐个登记 |
| GDAL / rasterio / pyproj / Shapely / pyogrio | 3.13.4 / 1.5.2 / 3.8.0 / 2.2.0 / 0.13.0 | MIT / BSD-3 / MIT / BSD-3 / MIT | 数据、几何、坐标 |
| GEOS | — | LGPL-2.1 | 几何核心，动态链接 |
| DuckDB / duckdb-spatial | 2.0.1 / — | MIT | 大规模矢量 |
| PDAL / laspy / Open3D | 3.5.5 / 2.7.0 / 0.20.0 | BSD / BSD-2 / MIT | 点云 |
| ezdxf | 1.4.5 | MIT | DXF |
| xarray / dask / zarr | 2026.12.0 / 2026.11.0 / 3.5.0 | Apache-2.0 / BSD-3 / MIT | 分块计算 |
| PySAL 系列 | 26.7 | BSD-3 | 空间统计 |
| PyKrige | 1.7.3 | BSD-3 | 克里金 |
| WhiteboxTools | 2.3.6 | MIT | 地形水文 |
| pyflwdir / Landlab | 0.6.0 / 2.12.0 | MIT | 流域 |
| LoopStructural | 1.13.0 | MIT | 三维地质 |
| SimPEG / Harmonica | 0.26.0 / 0.7.0 | MIT / BSD-3 | 地球物理 |
| COLMAP（**需裁剪构建**） | pycolmap 4.2.1 | BSD-3，依赖另计 | 空三 |
| gsplat | 1.5.3 | Apache-2.0 | 三维高斯 |
| ALIKED / LightGlue | — | BSD-3 / Apache-2.0 | 特征匹配 |
| mvs-texturing | — | BSD-3 | 纹理 |
| MicMac | — | CeCILL-B | 摄影测量备选 |
| Ceres / OR-Tools | — | BSD-3 / Apache-2.0 | 优化 |
| ISCE2 / ISCE3 | — | Apache-2.0（ISCE2 有出口管制声明） | InSAR |
| dolphin / spurt | — | BSD-3 或 Apache-2.0 | InSAR 时序、解缠 |
| SWMM（OWA 分支）/ PySWMM | — / 2.2.0 | MIT + 公共领域 / BSD-2 | 管网 |
| ANUGA | 4.2.0 | Apache-2.0 | 二维水动力参考 |
| MODFLOW 6 / FloPy | — | 公共领域 | 地下水 |
| OTB | — | Apache-2.0 | 遥感 |
| TorchGeo / TerraTorch | 0.10.1 / — | MIT / Apache-2.0 | 遥感模型 |
| PaddleOCR | — | Apache-2.0 | 文字识别 |
| ONNX Runtime | 1.32.0 | MIT | 推理 |
| llama.cpp / vLLM | — / 0.36.0 | MIT / Apache-2.0 | 本地大模型 |
| Qwen3.8 / GLM-5（仓库） | — | Apache-2.0 | 大模型；权重以模型卡为准 |
| Electron | — | MIT | 桌面外壳 |
| OpenLayers / CesiumJS / deck.gl / MapLibre / Potree | — | BSD-2 / Apache-2.0 / MIT / BSD-3 / BSD-2 | 前端 |
| GeoLibre / RustGIS | 3.15.0 / 0.12.0 | MIT / Apache-2.0（PyPI 标注） | 待评估 |
| python-docx / openpyxl | 1.2.0 / 3.1.5 | MIT | 报告 |

## 3. 有坑，必须按说明处理

| 组件 | 问题 | 处理 |
|---|---|---|
| **SiftGPU（随 COLMAP 源码）** | 许可只覆盖教育、科研、非营利用途 | 自行裁剪构建 COLMAP，去掉 SiftGPU；改用 CPU SIFT 或 ALIKED；CI 检查二进制中不含其符号。PyPI 上的现成 `pycolmap` 包先查清构建选项再决定 |
| **CGAL（COLMAP 默认开启）** | 部分模块为 GPL | 构建时设 `CGAL_ENABLED=OFF` |
| **snaphu / snaphu-py** | 含“仅限非商用”条款 | 不分发；用 spurt、ISCE3 自带或自研解缠 |
| **RTKLIB** | BSD-2 加两条附加条款 | 使用前逐条确认 |
| **SAM 3、DINOv3** | 专用许可证 | 用户确认条款后使用 |
| **VGGT** | 专用许可证 | 默认不用；可评估 MapAnything（代码 Apache-2.0）、Depth Anything 3（代码 Apache-2.0），权重许可证另查 |
| **s2cloudless** | CC BY-SA 4.0 | 不打包 |
| **docxtpl** | LGPL-2.1 | 动态依赖，或不用 |
| **GSTools / IfcOpenShell / triangle** | LGPL-3.0 | 动态依赖，附声明 |
| **OpenSceneGraph** | OSGPL（类 LGPL，含例外） | 仅用于读写 OSGB，动态链接 |
| **ERA5、GACOS 等数据** | 各有条款 | 登记后使用 |

## 4. 禁止进安装包

| 组件 | 许可证 | 替代 |
|---|---|---|
| QGIS、GRASS、SAGA | GPL | 自研 + GDAL / GEOS / Whitebox |
| LibreDWG | GPL-3.0 | 商业 DWG SDK（HC-03） |
| CloudCompare | GPL | PDAL + 自研 |
| OpenMVS、OpenDroneMap | AGPL-3.0 | 自研稠密重建，或购买授权（HC-12） |
| MintPy、StaMPS、GMTSAR | GPL-3.0 | 自研时序反演 + ISCE / dolphin |
| SFINCS | GPL-3.0 | 自研求解器 |
| Gmsh | AGPL-3.0 | 自研网格 |
| Ultralytics YOLO | AGPL-3.0 | 其他宽松许可的检测模型 |
| City3D、roofer | GPL-3.0 | 自研单体化 |
| GemPy | EUPL-1.2 | LoopStructural |
| GeoServer | GPL-2.0 | 自研 OGC 服务 |
| INRIA 3DGS 原版 | 仅限非商用 | gsplat |

## 5. 商业组件（需要花钱，用户决定）

| 组件 | 用途 | 公开价格（2026-12-27 查阅） | 建议 |
|---|---|---|---|
| ODA Drawings SDK | DWG 读写 | Commercial：首年 3,000 美元，之后 2,250 美元 / 年，**限 100 个分发席位**；Sustaining：首年 7,500 美元，之后 4,500 美元 / 年，不限分发，可用于 Web 和 SaaS | 开发试用期用 Commercial，正式销售前升 Sustaining。先核实中国公司能否签约 |
| 国产 CAD SDK（中望、浩辰等） | DWG 读写、信创 | 需询价 | 信创项目备选；注意是否必须依附宿主 CAD |
| 重建引擎授权 | 稠密重建 | 需询价 | HC-12 |
| 代码签名证书（OV） | 安装包签名 | 见 12 月 17 日的调研 | 1.0 发布前办理 |

ODA 价格来源：https://www.opendesign.com/pricing.md 与 https://www.opendesign.com/agreements/2026/en/ODA%20Membership%20&%20Extension%20pricing.pdf
