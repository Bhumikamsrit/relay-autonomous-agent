@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -m pip install playwright
  if errorlevel 1 exit /b 1
  py -m playwright install chromium
) else (
  python -m pip install playwright
  if errorlevel 1 exit /b 1
  python -m playwright install chromium
)
pause
