# T01 依赖登记
实际版本及哈希见 uv.lock、package-lock.json。运行时再输出 SBOM。发布前需复核所有二进制及附带许可。

- Python (PSF)、FastAPI、Pydantic、PyYAML、jsonschema、pyproj、MCP SDK (MIT)、uvicorn、httpx、Shapely、pyshp (BSD 或 MIT)，GEOS 仅动态链接 (LGPL-2.1，源码 https://libgeos.org/ )。Windows 凭据通过系统 API。
- Vue 3、Electron (MIT)、OpenLayers (BSD-2)、@openai/codex 0.180.0 (Apache-2.0，另需 NOTICE)。引擎仅选用 Windows x64 主程序。
- 开发环境独用 uv (MIT / Apache-2.0)、pytest、ruff、mypy、import-linter、vue-tsc、Vite、@vitejs/plugin-vue、@types/node (MIT)、TypeScript、Playwright (Apache-2.0)、types-PyYAML (Apache-2.0)、PyInstaller (仅构建，带打包例外)、NSIS (zlib)。
- GIS 类型定义 @types/geojson (MIT)，仅供前端检查。
