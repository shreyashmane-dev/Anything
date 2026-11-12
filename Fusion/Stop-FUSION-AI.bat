@echo off
setlocal
cd /d "%~dp0"
title FUSION-AI Shutdown

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_fusion.ps1" %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] FUSION-AI shutdown encountered an issue.
    pause
)
endlocal
