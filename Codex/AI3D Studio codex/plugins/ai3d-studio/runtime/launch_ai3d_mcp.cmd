@echo off
setlocal DisableDelayedExpansion
rem Codex-only launcher for the AI3D Studio native plugin. It never loads DSH Cordis files.
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "AI3D_AGENT_PROFILE=codex"
if not defined CODEX_HOME if defined USERPROFILE set "CODEX_HOME=%USERPROFILE%\.codex"
if not defined AI3D_RUNTIME_HOME set "AI3D_RUNTIME_HOME=%CODEX_HOME%\ai3d-studio\runtime"
if not defined AI3D_MVP_OUTPUT_ROOT set "AI3D_MVP_OUTPUT_ROOT=%CODEX_HOME%\ai3d-studio\outputs"
"%~dp0python\python.exe" "%~dp0ai3d_toolkit\studio_platform\runtime\mcp_server\ai3d_studio_mcp_launch.py" --profile codex --home "%AI3D_RUNTIME_HOME%"
exit /b %ERRORLEVEL%
