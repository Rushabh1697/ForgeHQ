@echo off
setlocal
pushd "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo ForgeHQ's virtual environment is missing. See README.md for setup.
    popd
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m forgehq.api --open
set "FORGEHQ_EXIT=%ERRORLEVEL%"
popd
if not "%FORGEHQ_EXIT%"=="0" pause
exit /b %FORGEHQ_EXIT%
