@echo off
setlocal

REM %~dp0 
set "PYTHON_SCRIPT=%~dp0main.py"

where uv >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo Error: 'uv' is not installed.
    echo Please install it: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
    exit /b 1
)

uv run "%PYTHON_SCRIPT%" %*
