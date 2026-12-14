@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 11))"
if errorlevel 1 goto failed
if exist ".venv\installed-requirements.txt" (
    fc /b requirements.txt ".venv\installed-requirements.txt" >nul
    if not errorlevel 1 goto run
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt ".venv\installed-requirements.txt" >nul
:run
if "%~1"=="" (
    ".venv\Scripts\python.exe" -B -X utf8 -m capsule launch
    if errorlevel 1 goto failed
    exit /b 0
)
".venv\Scripts\python.exe" -B -X utf8 -m capsule %*
exit /b %errorlevel%
:failed
echo Startup failed. Check the error above and use Python 3.11 or later.
pause
exit /b 1
