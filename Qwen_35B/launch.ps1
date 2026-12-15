$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$py=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if(-not (Test-Path -LiteralPath $py)){
    $paths=@()
    if(Get-Command py.exe -ErrorAction SilentlyContinue){
        foreach($ver in '3.12','3.13','3.11'){
            try{$candidate=& py.exe "-$ver" -c "import sys;print(sys.executable)" 2>$null
            if($LASTEXITCODE -eq 0){$paths+=$candidate}}catch{}
        }
    }
    foreach($ver in '312','313','311'){$paths+=(Join-Path $env:LOCALAPPDATA "Programs/Python/Python$ver/python.exe")}
    $paths+=@(Get-Command python.exe -All -ErrorAction SilentlyContinue | Where-Object {$_.Source -notmatch 'WindowsApps'} | Select-Object -ExpandProperty Source)
    foreach($path in $paths){
        if(Test-Path -LiteralPath $path){
            & $path -c "import sys;sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,13) else 1)"
            if($LASTEXITCODE -eq 0){& $path -m venv .venv;break}
        }
    }
    if(-not (Test-Path -LiteralPath $py)){
        if(-not (Get-Command winget -ErrorAction SilentlyContinue)){throw 'Install Python 3.12 and restart.'}
        & winget install --id Python.Python.3.12 --exact --scope user --accept-source-agreements --accept-package-agreements
        if($LASTEXITCODE -ne 0){throw 'Install Python 3.12 and restart'}
        & (Join-Path $env:LOCALAPPDATA 'Programs/Python/Python312/python.exe') -m venv .venv
    }
}
& $py -B -c "import importlib.util,sys;sys.exit(0 if all(importlib.util.find_spec(m) for m in ('pymorphy3','pymorphy3_dicts_ru')) else 1)"
if($LASTEXITCODE -ne 0){
    & $py -m pip install pymorphy3==2.0.6 pymorphy3-dicts-ru==2.4.417150.4580142
    if($LASTEXITCODE -ne 0){throw 'Dependency installation failed'}
}
& $py -B server.py $args[0]
exit $LASTEXITCODE
