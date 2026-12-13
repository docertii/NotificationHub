@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run install.cmd first. Python 3.10 or newer is required.
  pause
  exit /b 1
)
.venv\Scripts\python.exe launch.py
pause
