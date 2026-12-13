@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
if not exist config.local.json copy config.example.json config.local.json >nul
echo Installation complete. Run start.cmd.
pause
exit /b 0
:failed
echo Installation failed. Check Python 3.10+ and Internet connection.
pause
exit /b 1
