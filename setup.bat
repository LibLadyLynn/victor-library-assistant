@echo off
cd /d "%~dp0"
python ingest.py
if errorlevel 1 (
  echo Setup did not finish. Check the error above.
  pause
  exit /b 1
)
echo Victor is ready. Open run_victor.bat to search the catalog.
pause
