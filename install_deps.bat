@echo off
python --version
if errorlevel 1 (
  echo Install Python and make sure it is on your PATH.
  pause
  exit /b 1
)
echo Catalog search does not require additional Python packages.
pause
