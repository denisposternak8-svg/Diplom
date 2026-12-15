@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch.ps1" report
if errorlevel 1 echo ERROR - check output above.
pause
