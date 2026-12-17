param([switch]$WithModel,[switch]$NoBrowser)
$ErrorActionPreference='Stop'
$base=$PSScriptRoot
$workspace=Split-Path (Split-Path $base -Parent) -Parent
if($WithModel){& (Join-Path $workspace 'НАРАБОТКИ/Локальный ИИ/start_model.ps1') -Model 9B -NoBrowser}
try {Invoke-RestMethod 'http://127.0.0.1:8096/api/health' -TimeoutSec 2 | Out-Null} catch {
 $python=Join-Path $workspace 'НАРАБОТКИ/служебное/rag_20261204/Scripts/python.exe'
 if(-not (Test-Path $python)){$python=(Get-Command python).Source}
 $process=Start-Process -FilePath $python -ArgumentList ('"'+(Join-Path $base 'server.py')+'"') -WorkingDirectory $base -WindowStyle Hidden -RedirectStandardOutput (Join-Path $base 'server.stdout.log') -RedirectStandardError (Join-Path $base 'server.stderr.log') -PassThru
 $process.Id | Set-Content (Join-Path $base 'demo.pid')
}
$ready=$false
foreach($attempt in 1..45){
 try {Invoke-RestMethod 'http://127.0.0.1:8096/api/v22/latest' -TimeoutSec 2 | Out-Null; $ready=$true;break}
 catch {Start-Sleep -Milliseconds 500}
}
if(-not $ready){throw 'Module v06 did not start. Check server.stderr.log and port 8096.'}
if(-not $NoBrowser){Start-Process 'http://127.0.0.1:8096'}
