@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
if "%~1"=="bonsai" (set "PROFILE=Bonsai_27B") else if "%~1"=="qwen" (set "PROFILE=Qwen_35B") else (echo Use: run24.cmd bonsai or run24.cmd qwen & exit /b 1)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "..\%PROFILE%\launch.ps1" check
if errorlevel 1 exit /b 1
"..\%PROFILE%\.venv\Scripts\python.exe" -B run24.py %1 %2 %3
exit /b %errorlevel%
