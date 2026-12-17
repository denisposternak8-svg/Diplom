param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$base=$PSScriptRoot
$addr='http://127.0.0.1:8098/'
function Test-ModuleReady {
    try {return (Invoke-RestMethod ($addr+'api/health') -TimeoutSec 2).version -eq 'v08'} catch {return $false}
}
if(-not (Test-ModuleReady)){
 $python=Join-Path (Split-Path $base -Parent) 'служебное/rag_20261204/Scripts/python.exe'
 if(-not (Test-Path $python)){$python=(Get-Command python).Source}
 $task=Start-Process -FilePath $python -ArgumentList ('-B -X utf8 "'+(Join-Path $base 'app.py')+'"') -WorkingDirectory $base -WindowStyle Hidden -RedirectStandardOutput (Join-Path $base 'app.stdout.log') -RedirectStandardError (Join-Path $base 'app.stderr.log') -PassThru
 $task.Id | Set-Content (Join-Path $base 'app.pid')
 foreach($n in 1..45){
   if(Test-ModuleReady){break}
   if($task.HasExited){break}
   Start-Sleep -Milliseconds 500
 }
 if(-not (Test-ModuleReady)){throw 'Module v08 did not start. Check app.stderr.log and port 8098.'}
}
if(-not $NoBrowser){Start-Process $addr}
