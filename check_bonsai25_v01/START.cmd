@echo off
setlocal
cd /d "%~dp0"
for %%v in (3.12 3.11 3.13) do (
    py -%%v -c "import sys;sys.exit(sys.maxsize<2**32)" >nul 2>&1
    if not errorlevel 1 (
        py -%%v -X utf8 check.py
        goto done
    )
)
python -X utf8 check.py
:done
pause
