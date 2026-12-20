@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0COMPLETE_REMAINING.ps1" -Tune
if errorlevel 1 echo Some steps failed; check the console above.
pause
