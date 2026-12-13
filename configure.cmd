@echo off
cd /d "%~dp0"
if not exist config.local.json copy config.example.json config.local.json >nul
start "" notepad.exe "%~dp0config.local.json"
