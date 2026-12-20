@echo off
cd /d "%~dp0"
setlocal
echo POONAM LONKAR - URBAN SMOG EARLY WARNING
where py >nul 2>nul
if errorlevel 1 (set "PYTHON=python") else (set "PYTHON=py -3")
if not exist ".venv\Scripts\python.exe" (
  %PYTHON% -m venv .venv
  if errorlevel 1 goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements_quick.txt
if errorlevel 1 goto failed
"%PY%" quick_run.py --max-train-rows 80000
if errorlevel 1 goto failed
"%PY%" scripts/finalize.py
if errorlevel 1 goto failed
start "" "dashboard\ICCC_Monitor.html"
echo.
echo SUCCESS - Open dashboard and reports folder for generated results.
echo Review acceptance checklist before submitting.
pause
exit /b 0
:failed
echo.
echo Execution stopped. Read the error above and reports\run_log.txt if present.
pause
exit /b 1
