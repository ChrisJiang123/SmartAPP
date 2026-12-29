# SmartApp 依赖登记
实际版本及哈希见 uv.lock、package-lock.json。运行时再输出 SBOM。发布前需复核所有二进制及附带许可。

- Python (PSF)、FastAPI、Pydantic、PyYAML、jsonschema、pyproj、MCP SDK (MIT)、uvicorn、httpx、Shapely、pyshp (BSD 或 MIT)，GEOS 仅动态链接 (LGPL-2.1，源码 https://libgeos.org/ )。Windows 凭据通过系统 API。
- Vue 3、Electron (MIT)、OpenLayers (BSD-2)、@openai/codex 0.180.0 (Apache-2.0，另需 NOTICE)。引擎仅选用 Windows x64 主程序。
- 开发环境独用 uv (MIT / Apache-2.0)、pytest、ruff、mypy、import-linter、vue-tsc、Vite、@vitejs/plugin-vue、@types/node (MIT)、TypeScript、Playwright (Apache-2.0)、types-PyYAML (Apache-2.0)、PyInstaller (仅构建，带打包例外)、NSIS (zlib)。
- TIFF 读取采用 tifffile 2026.12.12（BSD-3-Clause，发行包内 LICENSE），使用已登记的 NumPy 2.5.5。离线读取内嵌像素，不启用外部编解码器或网络资源。
- GIS 类型定义 @types/geojson (MIT)，仅供前端检查。
- 可选的本机归档对账独立使用 Rasterio 1.5.2（BSD-3-Clause）和 Pyogrio 0.13.0（MIT），仅供 tests/replay_professional.py 和原测试外部读写。两项及相应 GDAL 组件不加入项目依赖或安装包。
