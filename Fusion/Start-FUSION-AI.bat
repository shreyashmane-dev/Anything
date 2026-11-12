@echo off
setlocal
cd /d "%~dp0"
title FUSION-AI Launcher

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_fusion.ps1" %*
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] FUSION-AI startup encountered an issue. Review logs in data\logs\.
    pause
)
endlocal
