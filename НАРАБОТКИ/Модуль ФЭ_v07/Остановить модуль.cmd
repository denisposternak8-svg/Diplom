@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if(Test-Path 'app.pid'){ $taskId=[int](Get-Content 'app.pid'); $p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$taskId); if($p -and $p.Name -eq 'python.exe' -and $p.CommandLine.Contains((Join-Path (Get-Location) 'app.py'))){if((Invoke-RestMethod 'http://127.0.0.1:8097/api/health').active){throw 'Stop queue and wait for completion first.'}; Stop-Process -Id $taskId}}"
if errorlevel 1 pause
