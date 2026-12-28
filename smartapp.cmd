@echo off
setlocal
set "PYTHONPATH=%~dp0core"
set "PYTHONUTF8=1"
"%~dp0.venv\Scripts\python.exe" -m sa_tools.cli %*
exit /b %errorlevel%
