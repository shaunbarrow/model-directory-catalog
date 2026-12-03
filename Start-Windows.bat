@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -B catalog.py %*
  pause
  exit /b
)
where python >nul 2>nul
if not errorlevel 1 (
  python -B catalog.py %*
  pause
  exit /b
)
echo Install Python 3.9 or later from https://www.python.org/downloads/ and try again.
pause
