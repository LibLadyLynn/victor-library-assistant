@echo off
cd /d "%~dp0"
python ask.py %*
set "victor_status=%errorlevel%"
pause
exit /b %victor_status%
