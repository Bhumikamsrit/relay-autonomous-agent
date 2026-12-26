@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py demo_model.py
) else (
  python demo_model.py
)
pause
